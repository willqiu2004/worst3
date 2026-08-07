"""RAG 的 MySQL 持久化层。

Repository 只负责 SQL 和所有权约束，不负责文件解析、向量计算或调用大模型。MySQL
保存可审计的原文分块、对话、消息和引用；Chroma 中的向量由 vector_id 与分块关联。
"""

import json

from pymysql.err import IntegrityError

from ..db import db_cursor, execute, query_all, query_one
from ..utils import APIError

# Description: 封装RAG知识文档和文本分块在MySQL中的创建、查询、更新与删除操作，包括文档建档、状态更新、启停、分页查询、分块替换、向量ID查询和文档删除
class KnowledgeDocumentRepository:

    # Function: 创建一条文档记录（未启用：包括刚切片好的文档）
    # Input: values{document_name, original_file_name, stored_file_name, file_path...}
    # Output: None
    @staticmethod
    def create(values):
        try:
            with db_cursor(commit=True) as cursor:
                cursor.execute(     # 数据库中插入数据
                    """
                    INSERT INTO knowledge_document(
                        document_name,original_file_name,stored_file_name,file_path,
                        file_type,file_size,file_sha256,medicine_id,medicine_name,
                        document_type,source,version,remark,parse_status,enabled,
                        uploaded_by,created_at,updated_at
                    )
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                           'PENDING',0,%s,NOW(),NOW())
                    """,
                    (
                        values["document_name"],
                        values["original_file_name"],
                        values["stored_file_name"],
                        values["file_path"],
                        values["file_type"],
                        values["file_size"],
                        values["file_sha256"],
                        values.get("medicine_id"),
                        values["medicine_name"],
                        values["document_type"],
                        values["source"],
                        values.get("version"),
                        values.get("remark"),
                        values["uploaded_by"],
                    ),
                )
                document_id = cursor.lastrowid
        except IntegrityError as exc:       # 违反数据库完整性约束（UNIQUE KEY）
            raise APIError(
                "相同内容的知识文件已经上传",
                code="conflict",
                status=409,
            ) from exc
        return KnowledgeDocumentRepository.get(document_id)

    # Function: 根据document_id获取文档信息
    # Input: document_id(knowledge_document表中的主键ID)
    # Output: document的分片情况{id, document_name, original_file_name, stored_file_name, file_path,
    #          file_type, file_size, file_sha256, medicine_id, medicine_name,
    #          document_type, source, version, remark, parse_status, parse_error,
    #          enabled, uploaded_by, uploaded_by_name, created_at, updated_at,
    #          chunk_count}，未找到则返回None
    # Annotation: 返回chunk_index是文档在document中的index，document_id + chunk_index能确定唯一分块()
    @staticmethod
    def get(document_id):
        return query_one(
            """
            SELECT d.id,d.document_name,d.original_file_name,d.stored_file_name,
                   d.file_path,d.file_type,d.file_size,d.file_sha256,d.medicine_id,
                   d.medicine_name,d.document_type,d.source,d.version,d.remark,
                   d.parse_status,d.parse_error,d.enabled,d.uploaded_by,
                   u.name AS uploaded_by_name,d.created_at,d.updated_at,
                   (SELECT COUNT(*) FROM knowledge_chunk c
                    WHERE c.document_id=d.id) AS chunk_count
            FROM knowledge_document d
            LEFT JOIN `user` u ON u.id=d.uploaded_by
            WHERE d.id=%s
            """,
            (document_id,),
        )

    # Function: 哈希查重
    @staticmethod
    def find_by_hash(file_sha256):
        return query_one(
            "SELECT id,document_name,parse_status FROM knowledge_document WHERE file_sha256=%s",
            (file_sha256,),
        )

    # Funcion: 管理员查询知识文件:关键词/状态筛选
    # Input: page, page_size, search, status
    # Output: {items, page, pageSize, total} 其中items{id, document_name, original_file_name, file_type...hunk_count}
    # Annotation: 在admin_rag_routes.py的list_documents()方法中调用
    @staticmethod
    def list(page, page_size, search="", status=""):
        where = ["1=1"]
        params = []
        if search:
            wildcard = f"%{search}%"
            where.append(
                "(d.document_name LIKE %s OR d.original_file_name LIKE %s "
                "OR d.medicine_name LIKE %s OR d.source LIKE %s)"
            )
            params.extend([wildcard, wildcard, wildcard, wildcard])
        if status:
            if status == "enabled":
                where.append("d.enabled=1")
            elif status == "disabled":
                where.append("d.enabled=0")
            elif status in {"PENDING", "PROCESSING", "SUCCESS", "FAILED"}:
                where.append("d.parse_status=%s")
                params.append(status)
            else:
                raise APIError("status 参数错误")
        where_sql = " AND ".join(where)
        total = query_one(
            f"SELECT COUNT(*) AS total FROM knowledge_document d WHERE {where_sql}",
            tuple(params),
        )
        rows = query_all(
            f"""
            SELECT d.id,d.document_name,d.original_file_name,d.file_type,d.file_size,
                   d.medicine_id,d.medicine_name,d.document_type,d.source,d.version,
                   d.remark,d.parse_status,d.parse_error,d.enabled,d.uploaded_by,
                   u.name AS uploaded_by_name,d.created_at,d.updated_at,
                   (SELECT COUNT(*) FROM knowledge_chunk c
                    WHERE c.document_id=d.id) AS chunk_count
            FROM knowledge_document d
            LEFT JOIN `user` u ON u.id=d.uploaded_by
            WHERE {where_sql}
            ORDER BY d.created_at DESC,d.id DESC
            LIMIT %s OFFSET %s
            """,
            tuple(params + [page_size, (page - 1) * page_size]),
        )
        return {
            "items": rows,
            "page": page,
            "pageSize": page_size,
            "total": int((total or {}).get("total") or 0),
        }

    # Function: 根据document_id的status非SUCCESS -> enabled设为0
    # Input: document_id, status, error
    # Output: None
    # Annotation: 用sql中的UPDATE实现状态改变
    @staticmethod
    def set_parse_status(document_id, status, error=None):
        execute(
            """
            UPDATE knowledge_document
            SET parse_status=%s,parse_error=%s,
                enabled=CASE WHEN %s='SUCCESS' THEN enabled ELSE 0 END,
                updated_at=NOW()
            WHERE id=%s
            """,
            (status, error, status, document_id),
        )

    # Function: 检查document_id状态，只有parse_status为SUCCESS的文档才能修改enabled
    # Input: document_id, enabled
    # Output: None
    # Annotation: 在admin_rag_routes.py的enable_document()和disable_document()中调用
    @staticmethod
    def set_enabled(document_id, enabled):
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                UPDATE knowledge_document
                SET enabled=%s,updated_at=NOW()
                WHERE id=%s AND parse_status='SUCCESS'
                """,
                (1 if enabled else 0, document_id),
            )
            if cursor.rowcount:
                return
            cursor.execute(
                "SELECT id,parse_status FROM knowledge_document WHERE id=%s",
                (document_id,),
            )
            row = cursor.fetchone()
            if not row:
                raise APIError("知识文件不存在", code="not_found", status=404)
            raise APIError("只有解析成功的文件才能启用")
        
    # Function: 查询所有enabled（可以参与RAG检索的知识文档）
    # Input: None
    # Output: [{knowledge_document.id, medicine_name}]
    # Annotation:RetrieverService.retrieve()中用于确定允许检索的文档范围
    @staticmethod
    def active_documents():
        return query_all(
            """
            SELECT id,medicine_name FROM knowledge_document
            WHERE enabled=1 AND parse_status='SUCCESS'
            ORDER BY id
            """
        )

    # Function: 根据document_id查询该文档所有分块对应的vector_id
    # Input: document_id
    # Output: [vector_id]
    @staticmethod
    def vector_ids(document_id):
        rows = query_all(
            "SELECT vector_id FROM knowledge_chunk WHERE document_id=%s ORDER BY chunk_index",
            (document_id,),
        )
        return [row["vector_id"] for row in rows]

    # Function: 删除document_id对应的旧分块 -> 新chunks写入knowledge_chunk表 ->
    #           MySQL自动生成分块id添加到返回结果
    # Input: document_id, chunks
    # Output: [{id, chunk_index, content, vector_id, page_number, metadata}]
    @staticmethod
    def replace_chunks(document_id, chunks):
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                "DELETE FROM knowledge_chunk WHERE document_id=%s",
                (document_id,),
            )
            saved = []
            for chunk in chunks:
                cursor.execute(
                    """
                    INSERT INTO knowledge_chunk(
                        document_id,chunk_index,chunk_content,vector_id,
                        page_number,metadata_json,created_at
                    )
                    VALUES(%s,%s,%s,%s,%s,%s,NOW())
                    """,
                    (
                        document_id,
                        chunk["chunk_index"],
                        chunk["content"],
                        chunk["vector_id"],
                        chunk.get("page_number"),
                        # 保留解析阶段元数据，便于排查和未来重建向量库
                        json.dumps(chunk["metadata"], ensure_ascii=False),
                    ),
                )
                item = dict(chunk)
                item["id"] = cursor.lastrowid
                saved.append(item)
            return saved

    # Function: 删除一个document全部文本分块，但保留文档记录、源文件、来源等
    # Input: None
    # Output: None
    @staticmethod
    def delete_chunks(document_id):
        execute("DELETE FROM knowledge_chunk WHERE document_id=%s", (document_id,))

    # Function: 删除一个document全部内容
    # Input: None
    # Output: None
    # Annotation: ON DELETE CASCADE 保证分块等同时被删除
    @staticmethod
    def delete(document_id):
        """删除知识文件主记录，并依赖外键级联删除其文本分块。"""
        affected, _ = execute(
            "DELETE FROM knowledge_document WHERE id=%s",
            (document_id,),
        )
        if not affected:
            raise APIError("知识文件不存在", code="not_found", status=404)


class ConversationRepository:
    @staticmethod
    def create(user_id, title="新对话"):
        """创建只属于当前用户的新对话。"""
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO rag_conversation(user_id,title,created_at,updated_at)
                VALUES(%s,%s,NOW(),NOW())
                """,
                (user_id, title),
            )
            conversation_id = cursor.lastrowid
        return ConversationRepository.get_owned(conversation_id, user_id)

    @staticmethod
    def get_owned(conversation_id, user_id):
        """使用 conversation_id + user_id 查询，避免越权读取。"""
        return query_one(
            """
            SELECT id,user_id,title,created_at,updated_at
            FROM rag_conversation WHERE id=%s AND user_id=%s
            """,
            (conversation_id, user_id),
        )

    @staticmethod
    def require_owned(conversation_id, user_id):
        """读取对话并在所有权不匹配时统一返回不存在。"""
        conversation = ConversationRepository.get_owned(conversation_id, user_id)
        if not conversation:
            raise APIError("对话不存在", code="not_found", status=404)
        return conversation

    @staticmethod
    def list_owned(user_id):
        """列出当前用户对话，并附带每个对话的消息数量。"""
        return query_all(
            """
            SELECT c.id,c.user_id,c.title,c.created_at,c.updated_at,
                   (SELECT COUNT(*) FROM rag_message m
                    WHERE m.conversation_id=c.id) AS message_count
            FROM rag_conversation c
            WHERE c.user_id=%s
            ORDER BY c.updated_at DESC,c.id DESC
            """,
            (user_id,),
        )

    @staticmethod
    def delete_owned(conversation_id, user_id):
        """只删除本人对话；外键级联清理消息和消息引用。"""
        affected, _ = execute(
            "DELETE FROM rag_conversation WHERE id=%s AND user_id=%s",
            (conversation_id, user_id),
        )
        if not affected:
            raise APIError("对话不存在", code="not_found", status=404)

    # Function: 取最新N条，用于组装有限聊天历史
    @staticmethod
    def recent_messages(conversation_id, user_id, limit):
        ConversationRepository.require_owned(conversation_id, user_id)
        rows = query_all(
            """
            SELECT id,role,content,risk_level,created_at
            FROM (
                SELECT id,role,content,risk_level,created_at
                FROM rag_message
                WHERE conversation_id=%s AND user_id=%s
                ORDER BY created_at DESC,id DESC
                LIMIT %s
            ) recent
            ORDER BY created_at,id
            """,
            (conversation_id, user_id, limit),
        )
        return rows

    @staticmethod
    def messages(conversation_id, user_id):
        """读取完整消息，并把引用按 assistant message_id 分组挂回消息对象。"""
        ConversationRepository.require_owned(conversation_id, user_id)
        messages = query_all(
            """
            SELECT id,role,content,risk_level,created_at
            FROM rag_message
            WHERE conversation_id=%s AND user_id=%s
            ORDER BY created_at,id
            """,
            (conversation_id, user_id),
        )
        if not messages:
            return []
        references = query_all(
            """
            SELECT r.id,r.message_id,r.document_id,r.chunk_id,r.document_name,
                   r.medicine_name,r.source,r.page_number,r.relevance_score
            FROM rag_message_reference r
            JOIN rag_message m ON m.id=r.message_id
            WHERE m.conversation_id=%s AND m.user_id=%s
            ORDER BY r.id
            """,
            (conversation_id, user_id),
        )
        grouped = {}
        for reference in references:
            grouped.setdefault(reference["message_id"], []).append(reference)
        for message in messages:
            message["references"] = grouped.get(message["id"], [])
        return messages

    @staticmethod
    def add_exchange(conversation_id, user_id, question, answer, risk_level, references):
        """在一个事务中保存用户问题、助手回答、引用并更新对话标题。"""
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO rag_message(conversation_id,user_id,role,content,risk_level,created_at)
                VALUES(%s,%s,'USER',%s,%s,NOW())
                """,
                (conversation_id, user_id, question, risk_level),
            )
            cursor.execute(
                """
                INSERT INTO rag_message(conversation_id,user_id,role,content,risk_level,created_at)
                VALUES(%s,%s,'ASSISTANT',%s,%s,NOW())
                """,
                (conversation_id, user_id, answer, risk_level),
            )
            assistant_id = cursor.lastrowid
            # 引用保存的是回答生成当时的文档快照信息；即便后来停用文档，历史回答
            # 仍能显示当时使用了哪个来源。
            for reference in references:
                cursor.execute(
                    """
                    INSERT INTO rag_message_reference(
                        message_id,document_id,chunk_id,document_name,
                        medicine_name,source,page_number,relevance_score,created_at
                    )
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,NOW())
                    """,
                    (
                        assistant_id,
                        reference.get("document_id"),
                        reference.get("chunk_id"),
                        reference["document_name"],
                        reference.get("medicine_name"),
                        reference.get("source"),
                        reference.get("page_number"),
                        reference.get("relevance_score"),
                    ),
                )
            # 新对话第一次问答时用问题前 100 字生成标题，后续不再自动覆盖。
            cursor.execute(
                """
                UPDATE rag_conversation
                SET title=CASE WHEN title='新对话' THEN %s ELSE title END,
                    updated_at=NOW()
                WHERE id=%s AND user_id=%s
                """,
                (question[:100], conversation_id, user_id),
            )
        return assistant_id
