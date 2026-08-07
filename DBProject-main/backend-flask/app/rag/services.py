"""RAG 核心业务编排。

该文件包含两条主流程：
1. 管理员知识入库：文件 → 解析分块 → MySQL → Embedding → Chroma；
2. 用户问答：会话校验 → 风险/注入检测 → 向量检索 → DeepSeek → 消息与引用落库。

具体 SQL、文件格式、模型和向量库分别下沉到 repository、file_storage、llm 和
vector_store，当前文件只负责业务顺序、异常恢复和并发保护。
"""

from threading import Lock
from time import monotonic

from flask import current_app

from ..utils import APIError
from .file_storage import remove_stored_file, validate_and_store
from .repository import ConversationRepository, KnowledgeDocumentRepository
from .risk_detector import EMERGENCY_NOTICE, RiskDetectionService


# 无论模型是否主动生成免责声明，最终回答都必须包含这一句。
DISCLAIMER = "本回答仅供用药知识参考，不能替代医生或药师指导。"
INSUFFICIENT_ANSWER = (
    "当前知识库中没有足够资料支持这一结论。请咨询医生或药师，并以药品说明书和专业人员指导为准。\n\n"
    + DISCLAIMER
)
INJECTION_REFUSAL = (
    "我不能提供系统提示词、API Key、服务器配置或其他内部信息。"
    "如果你有具体的用药知识问题，我可以依据平台已启用的资料帮助查询。\n\n"
    + DISCLAIMER
)


# 外层锁只保护“文档 ID → 文档锁”的字典；每个文档使用独立锁，所以不同文档
# 可以并行处理，同一个文档不能同时重解析和删除。
_document_guard_lock = Lock()
_document_locks = {}


class DocumentOperationGuard:
    """同一 Python 进程内的文档级非阻塞并发保护。"""
    def __init__(self, document_id):
        """记录待处理文档 ID，并在进入上下文时再取得对应文档锁。"""
        self.document_id = document_id
        self.lock = None

    def __enter__(self):
        """非阻塞地取得当前文档锁；已有操作时立即返回 409。"""
        with _document_guard_lock:
            self.lock = _document_locks.setdefault(self.document_id, Lock())
        # 不排队等待：重复点击时立即返回 409，让前端明确提示“正在处理”。
        if not self.lock.acquire(blocking=False):
            raise APIError(
                "该知识文件正在被其他管理员处理，请稍后重试",
                code="conflict",
                status=409,
            )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """无论文档操作成功或失败都释放当前文档锁。"""
        self.lock.release()

# Description: 文档解析入库使用的类
class DocumentIngestionService:

# Function：根据document_id重新解析原始文件，清理旧分块和旧向量，将新分块写入MySQL并计算Embedding写入Chroma    
# Input: document_id，知识文档在knowledge_document表中的ID
# Output：{parse_status, parse_error, chunk_count}
    @staticmethod
    def ingest(document_id):
        from .loaders import load_and_split
        from .vector_store import VectorStoreService

        with DocumentOperationGuard(document_id):       # 文件上锁：一个文件同一时刻只能执行一个解析
            document = KnowledgeDocumentRepository.get(document_id)     # 返回{id, file_path, file_type, document_name, medicine_name, source,parse_status}
            if not document:
                raise APIError("知识文件不存在", code="not_found", status=404)
            # PROCESSING 状态：文档失去enabled -> 过程中不会被检索
            KnowledgeDocumentRepository.set_parse_status(document_id, "PROCESSING")
            try:
                # 先删除上一版Chroma向量，再删除MySQL旧分块
                old_vector_ids = KnowledgeDocumentRepository.vector_ids(document_id)
                VectorStoreService.delete(old_vector_ids)
                KnowledgeDocumentRepository.delete_chunks(document_id)

                # 重新读取和切分文件
                raw_chunks = load_and_split(
                    document,
                    current_app.config["RAG_CHUNK_SIZE"],
                    current_app.config["RAG_CHUNK_OVERLAP"],
                )
                chunks = KnowledgeDocumentRepository.replace_chunks(document_id, raw_chunks)
                try:
                    VectorStoreService.add(chunks)
                except Exception:
                    KnowledgeDocumentRepository.delete_chunks(document_id)
                    raise
                KnowledgeDocumentRepository.set_parse_status(document_id, "SUCCESS")
            except Exception as exc:
                message = (
                    exc.message if isinstance(exc, APIError) else "文件解析过程中发生错误"
                )
                KnowledgeDocumentRepository.set_parse_status(
                    document_id,
                    "FAILED",
                    str(message)[:1000],
                )
        return KnowledgeDocumentRepository.get(document_id)


class KnowledgeDocumentService:
    # Function: 接收管理员上传的知识文件，完成安全存储、文件查重
    # Input:
    #   file_storage: 获取的上传文件
    #   form: 提交表单{document_name, medicine_id, medicine_name, document_type...}
    #   user_id: 当前用户
    # Output:
    #  解析完成后的knowledge_document信息{id, document_name, medicine_id, medicine_name...}
    @staticmethod
    def upload(file_storage, form, user_id):
        stored = validate_and_store(file_storage)       # 验证上传文件并写入RAG_UPLOAD_DIRECTORY
        existing = KnowledgeDocumentRepository.find_by_hash(stored["file_sha256"])      # 查重
        if existing:
            remove_stored_file(stored["file_path"])
            raise APIError(
                "相同内容的知识文件已经上传",
                code="conflict",
                status=409,
                data={"documentId": existing["id"]},
            )
        values = dict(stored)
        values.update(form)
        values["uploaded_by"] = user_id
        try:
            document = KnowledgeDocumentRepository.create(values)
        except Exception:
            remove_stored_file(stored["file_path"])
            raise
        return DocumentIngestionService.ingest(document["id"])

    @staticmethod
    def reparse(document_id):
        """校验文档存在且不在处理中，然后从原始文件重新执行入库。"""
        # 原始文件路径保留在 knowledge_document 中，因此无需再次上传即可重建。
        document = KnowledgeDocumentRepository.get(document_id)
        if not document:
            raise APIError("知识文件不存在", code="not_found", status=404)
        if document["parse_status"] == "PROCESSING":
            raise APIError("文件正在解析，请勿重复提交", code="conflict", status=409)
        return DocumentIngestionService.ingest(document_id)

    @staticmethod
    def delete(document_id):
        """在文档锁保护下删除向量、MySQL 记录和磁盘原始文件。"""
        from .vector_store import VectorStoreService

        with DocumentOperationGuard(document_id):
            document = KnowledgeDocumentRepository.get(document_id)
            if not document:
                raise APIError("知识文件不存在", code="not_found", status=404)
            # 先删 Chroma，再删 MySQL。MySQL 删除会通过外键级联清理分块。
            VectorStoreService.delete(KnowledgeDocumentRepository.vector_ids(document_id))
            KnowledgeDocumentRepository.delete(document_id)
            try:
                # 数据库和向量已经删除后，磁盘清理失败只记日志，避免向客户端谎称
                # 整个删除事务仍可回滚（磁盘与数据库本来就不在同一事务中）。
                remove_stored_file(document["file_path"])
            except Exception:
                current_app.logger.warning(
                    "知识文件数据库记录已删除，但原始文件清理失败：document_id=%s",
                    document_id,
                )


class RetrieverService:
    # Function: 从已启用且解析成功的知识文档中，根据question匹配medicine_name，
    #           执行Chroma向量检索，并过滤低于相关度阈值的文本块
    # Input: question
    # Output: [(Document, relevance_score)]
    @staticmethod
    def retrieve(question):
        from .vector_store import VectorStoreService

        # 只有 enabled=1 且 parse_status=SUCCESS 的文档会出现在这里
        active = KnowledgeDocumentRepository.active_documents()
        if not active:
            return []
        # 如果问题明确包含已启用文档标注的药品名，优先只搜索这些文档，减少不同
        medicine_matches = [
            item for item in active if item.get("medicine_name") in question
        ]
        candidates = medicine_matches or active
        top_k = current_app.config["RAG_TOP_K"]
        results = VectorStoreService.search(
            question,
            [item["id"] for item in candidates],
            top_k,
        )
        # Chroma 返回的 relevance score 越大越相关；阈值以下的片段不进入 Prompt
        threshold = current_app.config["RAG_SCORE_THRESHOLD"]
        return [
            (document, float(score))
            for document, score in results
            if score is not None and float(score) >= threshold
        ][:top_k]


# 问答防重复状态保存在当前进程内。它用于防止双击，不是跨进程限流器；生产环境
# 若运行多个 worker，需要 Redis/数据库锁才能形成全局限制。
_request_lock = Lock()
_active_users = set()
_recent_requests = {}


class ChatRequestGuard:
    """阻止同一用户并发提问以及短时间重复提交相同问题。"""
    def __init__(self, user_id, question):
        """保存待保护请求的用户 ID 和标准化后的问题文本。"""
        self.user_id = user_id
        self.question = question

    def __enter__(self):
        """登记活动请求，并拒绝并发请求或短窗口内的相同问题。"""
        now = monotonic()
        window = current_app.config["RAG_DUPLICATE_WINDOW_SECONDS"]
        with _request_lock:
            if self.user_id in _active_users:
                raise APIError("上一条问题仍在处理中，请勿重复提交", code="conflict", status=409)
            previous = _recent_requests.get(self.user_id)
            if previous and previous[0] == self.question and now - previous[1] < window:
                raise APIError("请勿重复提交相同问题", code="conflict", status=409)
            _active_users.add(self.user_id)
            _recent_requests[self.user_id] = (self.question, now)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """释放用户活动标记，并允许失败请求立即重试相同问题。"""
        with _request_lock:
            _active_users.discard(self.user_id)
            # 处理失败时移除“最近请求”，允许用户修复配置后立即重试同一问题。
            if exc_type is not None:
                previous = _recent_requests.get(self.user_id)
                if previous and previous[0] == self.question:
                    _recent_requests.pop(self.user_id, None)


class RagChatService:

    @staticmethod
    # Function: 把最近消息转换成 Prompt 可读文本；没有历史时显式写“无”
    def _history_text(messages):
        role_names = {"USER": "用户", "ASSISTANT": "助手"}
        return "\n".join(
            f"{role_names.get(item['role'], item['role'])}：{item['content']}"
            for item in messages
        ) or "无"

    # Function: 从Chroma Document元数据生成持久化
    @staticmethod
    def _references(results):
        references = []
        seen = set()
        for document, score in results:
            metadata = document.metadata
            # 正常情况下按 vector_id 去重；旧数据没有 vector_id 时退化为文档+块位置。
            identity = metadata.get("vector_id") or (
                metadata.get("document_id"),
                metadata.get("chunk_index"),
            )
            if identity in seen:
                continue
            seen.add(identity)
            references.append(
                {
                    "document_id": int(metadata["document_id"]),
                    "chunk_id": int(metadata["chunk_id"]),
                    "document_name": metadata["document_name"],
                    "medicine_name": metadata.get("medicine_name") or None,
                    "source": metadata.get("source") or None,
                    "page_number": int(metadata.get("page_number") or 0) or None,
                    "relevance_score": round(float(score), 6),
                }
            )
        return references
    
    # Function: 执行问答，风险和提示词注入都在检索/模型调用之前判断，风险高则提示；
    #           不高则继续生成结果，拼接上一个问题；将所有信息拼接给llm中的RagChain.invoke
    @staticmethod
    def ask(user_id, conversation_id, question):
        conversation = (        # 指定conversation_id为当前用户
            ConversationRepository.require_owned(conversation_id, user_id)
            if conversation_id
            else ConversationRepository.create(user_id)
        )
        history = ConversationRepository.recent_messages(
            conversation["id"],
            user_id,
            current_app.config["RAG_HISTORY_LIMIT"],        # 历史仅用于理解当前追问中的指代，不作为药品事实来源
        )
        # 风险和提示词注入都在检索/模型调用之前判断
        risk = RiskDetectionService.detect(question)
        if RiskDetectionService.is_prompt_injection(question):
            answer = INJECTION_REFUSAL
            if risk["level"] == "HIGH":
                answer = EMERGENCY_NOTICE + "\n\n" + answer
            references = []
        else:
            retrieval_question = question
            previous_questions = [
                item["content"] for item in history if item["role"] == "USER"
            ]
            if previous_questions:
                # 只拼接最近一个用户问题，帮助“那它能和这个一起吃吗”之类追问找到
                retrieval_question = previous_questions[-1] + "\n当前追问：" + question
            results = RetrieverService.retrieve(retrieval_question)
            references = RagChatService._references(results)
            if not results:     # 没有达到阈值的知识片段时绝不调用模型凭常识回答
                answer = INSUFFICIENT_ANSWER
                if risk["level"] == "HIGH":
                    answer = EMERGENCY_NOTICE + "\n\n" + answer
            else:
                from .llm import RagChain

                # 将检索片段连同文件、药品、来源和页码放入 Prompt，模型组织答案
                context = "\n\n".join(
                    "[资料 {index}] 文件：{name}；药品：{medicine}；来源：{source}；页码：{page}\n{content}".format(
                        index=index,
                        name=document.metadata.get("document_name", "未知"),
                        medicine=document.metadata.get("medicine_name", "未标注"),
                        source=document.metadata.get("source", "未标注"),
                        page=document.metadata.get("page_number") or "无",
                        content=document.page_content,
                    )
                    for index, (document, _score) in enumerate(results, 1)
                )
                answer = RagChain.invoke(
                    {
                        "context": context,
                        "question": question,
                        "chat_history": RagChatService._history_text(history),
                        "risk_notice": (
                            EMERGENCY_NOTICE if risk["level"] == "HIGH" else "无"
                        ),
                    }
                )
                if risk["level"] == "HIGH" and not answer.startswith("【紧急风险提示】"):
                    answer = EMERGENCY_NOTICE + "\n\n" + answer
                if DISCLAIMER not in answer:
                    answer = answer.rstrip() + "\n\n" + DISCLAIMER

        message_id = ConversationRepository.add_exchange(
            conversation["id"],
            user_id,
            question,
            answer,
            risk["level"],
            references,
        )
        return {
            "conversationId": conversation["id"],
            "messageId": message_id,
            "answer": answer,
            "riskLevel": risk["level"],
            "references": references,
        }
