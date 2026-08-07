# ----------------------------------------------------------- #
# Description：管理员维护RAG知识文件，包括文件上传与验证/文件搜索/已上传文件启用/停用/重新解析/删除
# Date: 06/08/2026
# Author: Tian Qiu
# Annotation: 上传文件解析成功后，仍然需要管理员/enable启用文件参与rag检索流程
# ----------------------------------------------------------- #

from flask import Blueprint, request

from .authz import current_user, roles_required
from .db import query_one
from .rag.repository import KnowledgeDocumentRepository
from .rag.services import KnowledgeDocumentService
from .utils import APIError, int_value, ok


admin_rag_bp = Blueprint("admin_rag", __name__, url_prefix="/api/admin/rag")

# 前端只能提交这里列出的资料类型，避免知识库元数据出现任意且不可统计的值
DOCUMENT_TYPES = {
    "药品说明书",
    "用药指南",
    "药物相互作用资料",
    "不良反应资料",
    "特殊人群用药资料",
    "漏服或误服处理资料",
    "其他",
}


# 读取知识库中文件的页码、每页数量，使用范围限制
def _page_values():
    page = int_value(
        request.args.get("page") or 1,
        field_name="page",
        minimum=1,
        required=True,
    )
    page_size = int_value(
        request.args.get("pageSize") or 20,
        field_name="pageSize",
        minimum=1,
        maximum=100,
        required=True,
    )
    return page, page_size


# Function：资料类型字段：段文字去除首尾空白，返回文本
# Input: 表单字段的验证规则，包括：
#   name: 从表单中读取的字段名;
#   required: 是否必填;
    max_length: 最大字符数
# Output： 去除首位空格后的字符串
# Annotation: 资料类型字段长度上限50，在sql语句中对应
def _form_text(name, *, required=False, max_length=None):
    value = str(request.form.get(name) or "").strip()
    if required and not value:
        raise APIError(f"{name} 不能为空")
    if max_length is not None and len(value) > max_length:
        raise APIError(f"{name} 不能超过 {max_length} 个字符")
    return value


# Function：admin上传资料/资料类型，该函数校验document_type, medicine_name, medicine_id
@admin_rag_bp.post("/documents")        # 把下面的函数注册成post接口，即POST /api/admin/rag/documents
@roles_required("admin")
def upload_document():
    # 验证document type
    document_type = _form_text("documentType", required=True, max_length=50)
    if document_type not in DOCUMENT_TYPES:
        raise APIError("documentType 参数错误")
    # 验证药品名称
    medicine_name = _form_text("medicineName", required=True, max_length=100)
    medicine_id = int_value(
        request.form.get("medicineId"),
        field_name="medicineId",
        minimum=1,
    )
    # 验证medicine_id和medicine_type一致
    if medicine_id:
        medicine = query_one(
            "SELECT id,name FROM medicine WHERE id=%s",
            (medicine_id,),
        )
        if not medicine:
            raise APIError("关联药品不存在", code="not_found", status=404)
        if medicine["name"] != medicine_name:
            raise APIError("关联药品与药品名称不一致")
   
    # 把“上传文件+文件说明信息+当前管理员id”交给知识库服务处理
    document = KnowledgeDocumentService.upload(
        request.files.get("file"),      # 获取上传文件
        {
            "document_name": _form_text(
                "documentName",
                required=True,
                max_length=200,
            ),
            "medicine_id": medicine_id,
            "medicine_name": medicine_name,
            "document_type": document_type,
            "source": _form_text("source", required=True, max_length=255),      # 资料来源
            "version": _form_text("version", max_length=50) or None,            # 资料版本（非必要）
            "remark": _form_text("remark", max_length=500) or None,             # 管理员备注（非必要），不参加向量检索
        },
        current_user()["id"],
    )
    message = (
        "文件已上传并解析成功"
        if document["parse_status"] == "SUCCESS"
        else "文件已上传，但解析失败，请查看原因后重试"
    )
    return ok(document, message, status=201)


# Function：admin管理员查看上传到RAG的文件，按照关键词/状态筛选
# 路径：/api/admin/rag/documents
# Input: search/status 字段
# Output: 对应的list:{items: 文件记录列表, page: 当前页, pageSize: 每页数量, total: 总记录数}
@admin_rag_bp.get("/documents")
@roles_required("admin")
def list_documents():
    page, page_size = _page_values()        # page为页，page_size为每页的记录条数
    search = str(request.args.get("search") or "").strip()[:200]        # 前端获取搜索内容，最多保留200字符
    status = str(request.args.get("status") or "").strip()              # 向量化的阶段：启用/停用/等待解析...
    return ok(
        KnowledgeDocumentRepository.list(page, page_size, search, status)
    )

# 功能：管理员提供文档id，查询某一个RAG知识文件的详细信息
# 路径：GET /api/admin/rag/documents/<document_id>
# Input: document_id
# Output：返回前端 json{id, documentName, medicineName, parseStatus, parseError, enabled, chunkCount}
@admin_rag_bp.get("/documents/<int:document_id>")
@roles_required("admin")
def get_document(document_id):
    document = KnowledgeDocumentRepository.get(document_id)
    if not document:
        raise APIError("知识文件不存在", code="not_found", status=404)
    return ok(document)

# 功能：启用一个解析成功的知识库文件 -> 参与rag检索流程
# 路径：/api/admin/rag/documents/<document_id>/enable
# Input：document_id
# Output: None
@admin_rag_bp.put("/documents/<int:document_id>/enable")
@roles_required("admin")
def enable_document(document_id):
    KnowledgeDocumentRepository.set_enabled(document_id, True)
    return ok(KnowledgeDocumentRepository.get(document_id), "知识文件已启用")

# 功能：停用一个知识库文件，让检索器忽略该文档
# 路径：/api/admin/rag/documents/<document_id>/disable
# Input：document_id
# Output: None
@admin_rag_bp.put("/documents/<int:document_id>/disable")
@roles_required("admin")
def disable_document(document_id):
    document = KnowledgeDocumentRepository.get(document_id)
    if not document:
        raise APIError("知识文件不存在", code="not_found", status=404)
    if document["parse_status"] == "SUCCESS":
        KnowledgeDocumentRepository.set_enabled(document_id, False)
    elif document.get("enabled"):
        KnowledgeDocumentRepository.set_parse_status(
            document_id,
            document["parse_status"],
            document.get("parse_error"),
        )
    return ok(KnowledgeDocumentRepository.get(document_id), "知识文件已停用")

# 功能：重新解析某文件：包括重新文本分块、向量化等
# 路径：/api/admin/rag/documents/<document_id>/reparse
# Input：document_id
# Output: None
@admin_rag_bp.post("/documents/<int:document_id>/reparse")
@roles_required("admin")
def reparse_document(document_id):
    document = KnowledgeDocumentService.reparse(document_id)
    message = "重新解析成功" if document["parse_status"] == "SUCCESS" else "重新解析失败"
    return ok(document, message)

# 功能：彻底删除一个知识库文件，包括chroma向量、mysql记录和源文件
# 路径：/api/admin/rag/documents/<document_id>
# Input：document_id
# Output: None
@admin_rag_bp.delete("/documents/<int:document_id>")
@roles_required("admin")
def delete_document(document_id):
    KnowledgeDocumentService.delete(document_id)
    return ok({"id": document_id}, "知识文件已删除")
