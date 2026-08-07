# ----------------------------------------------------------- #
# Description: 用户使用的RAG问答系统，实现为用户创建新对话/列出(查询)对话/删除对话/查询对话对应的知识库文件
# Date: 06/08/2026
# Author: Tian Qiu
# ----------------------------------------------------------- #
from flask import Blueprint

from .authz import current_user
from .rag.repository import ConversationRepository
from .rag.services import ChatRequestGuard, RagChatService
from .utils import int_value, json_body, ok, text_value, value


rag_bp = Blueprint("rag", __name__, url_prefix="/api/rag")

# Function: 接收当前用户问题，限制问题长度(定义在.env中)
# url: /api/rag/chat
# Input: POST /api/rag/chat 即application/json，即{question", "conversationId"}
# Output: {"conversationId", "messageId", "answer", "riskLevel", "references"}
@rag_bp.post("/chat")
def chat():
    from flask import current_app
    payload = json_body()
    max_length = current_app.config["RAG_MAX_QUESTION_LENGTH"]  #限制用户提问长度
    question = text_value(
        payload,
        "question",
        required=True,
        max_length=max_length,
    )
    conversation_id = int_value(
        value(payload, "conversationId", "conversation_id"),
        field_name="conversationId",
        minimum=1,
    )
    user_id = current_user()["id"]
    # 同一用户同一时刻只处理一个问题，并在很短时间内阻止相同问题重复提交
    # Guard 退出时会释放进程内锁，真正的问答流程由 RagChatService 完成
    with ChatRequestGuard(user_id, question):
        result = RagChatService.ask(user_id, conversation_id, question)
    return ok(result)

# Function: 为当前登录用户创建一个新的空白问答会话，每条对话绑定user_id
# url: /api/rag/conversations
# Input: None
# Output: 新对话的 id、userId、title、createdAt、updatedAt
@rag_bp.post("/conversations")
def create_conversation():
    payload = json_body()
    title = text_value(payload, "title", max_length=100) or "新对话"
    # 每条对话都绑定当前 user_id；便于该用户后续读取和删除
    conversation = ConversationRepository.create(current_user()["id"], title)
    return ok(conversation, "对话已创建", status=201)

# Function: 最近更新时间倒序列出用户全部会话
# url: /api/rag/conversations
# Input: None
# Output: 用户对话列表，即每条id、userId、title、createdAt、updatedAt和消息数量
@rag_bp.get("/conversations")
def list_conversations():
    return ok(ConversationRepository.list_owned(current_user()["id"]))

# Function: 查询某个对话中的全部消息，返回每条回答引用的RAG知识
# url: /api/rag/conversations/<conversation_id>/messages
# Input:  conversation_id，用户ID
# Output: {"conversation": 对话信息, "messages": 消息及引用列表}
@rag_bp.get("/conversations/<int:conversation_id>/messages")
def conversation_messages(conversation_id):
    user_id = current_user()["id"]
    conversation = ConversationRepository.require_owned(conversation_id, user_id)
    messages = ConversationRepository.messages(conversation_id, user_id)        # repository.py中实现
    return ok({"conversation": conversation, "messages": messages})

# Function: 删除当前用户指定的会话
# Input: None
# Output：{"id": 被删除的对话ID}
# Annotation: 用sql语句 ON DELETE CASCADE的级联删除该对话数据库中所有消息
@rag_bp.delete("/conversations/<int:conversation_id>")
def delete_conversation(conversation_id):
    ConversationRepository.delete_owned(conversation_id, current_user()["id"])
    return ok({"id": conversation_id}, "对话已删除")
