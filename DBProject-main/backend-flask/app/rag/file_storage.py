# ----------------------------------------------------------- #
# Description：负责RAG知识文件的安全存储，包括校验文件是否存在、
#              文件类型和大小，生成安全文件名，计算SHA256，
#              将原始文件保存到指定目录，以及删除磁盘文件
# Date: 06/08/2026
# Author: Tian Qiu
# ----------------------------------------------------------- #
import hashlib
import io
import mimetypes
import uuid
import zipfile
from pathlib import Path

from flask import current_app

from ..utils import APIError


# application/octet-stream 用于兼容部分浏览器无法识别具体类型的上传；即便如此，
# 后面的 _validate_signature 仍会检查真实文件结构。
ALLOWED_MIMES = {
    "pdf": {"application/pdf", "application/octet-stream"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    "txt": {"text/plain", "application/octet-stream"},
}


def _safe_original_name(filename):
    """保留展示用原文件名，同时拒绝 ../ 或目录前缀等路径穿越输入。"""
    original = str(filename or "").strip()
    if not original or len(original) > 255 or "\x00" in original:
        raise APIError("文件名无效")
    if Path(original.replace("\\", "/")).name != original:
        raise APIError("文件名不能包含路径")
    return original


def _validate_signature(file_type, content):
    """根据文件头或容器结构验证上传内容确实匹配声明的文件类型。"""
    if file_type == "pdf" and not content.startswith(b"%PDF-"):
        raise APIError("文件内容不是有效的 PDF")
    if file_type == "docx":
        # DOCX 本质是 ZIP；必须同时包含 OpenXML 类型描述和 Word 主文档。
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise APIError("文件内容不是有效的 DOCX")
        except (zipfile.BadZipFile, OSError) as exc:
            raise APIError("文件内容不是有效的 DOCX") from exc
    if file_type == "txt":
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise APIError("TXT 文件必须使用 UTF-8 编码") from exc
        if "\x00" in decoded:
            raise APIError("TXT 文件内容无效")


def validate_and_store(file_storage):
    if not file_storage or not file_storage.filename:
        raise APIError("请选择要上传的文件")
    original_name = _safe_original_name(file_storage.filename)
    suffix = Path(original_name).suffix.lower().lstrip(".")
    if suffix not in ALLOWED_MIMES:
        raise APIError("仅支持 PDF、DOCX 和 TXT 文件")
    # 同时比较浏览器上报 MIME 和按扩展名推断 MIME，尽早拒绝明显伪装的文件。
    supplied_mime = str(file_storage.mimetype or "").lower()
    guessed_mime = str(mimetypes.guess_type(original_name)[0] or "").lower()
    if supplied_mime and supplied_mime not in ALLOWED_MIMES[suffix]:
        raise APIError("文件 MIME 类型与扩展名不匹配")
    if guessed_mime and guessed_mime not in ALLOWED_MIMES[suffix]:
        raise APIError("文件扩展名对应的 MIME 类型无效")

    max_bytes = current_app.config["RAG_MAX_FILE_SIZE_MB"] * 1024 * 1024
    # 只多读一个字节即可判断超限，避免把任意大文件完整读入内存。
    content = file_storage.stream.read(max_bytes + 1)
    if not content:
        raise APIError("不能上传空文件")
    if len(content) > max_bytes:
        raise APIError(
            f"文件不能超过 {current_app.config['RAG_MAX_FILE_SIZE_MB']} MB"
        )
    _validate_signature(suffix, content)

    base = Path(current_app.config["RAG_UPLOAD_DIRECTORY"]).resolve()
    base.mkdir(parents=True, exist_ok=True)
    # 不直接使用用户文件名作为磁盘名，避免重名覆盖和特殊字符路径问题。
    stored_name = f"{uuid.uuid4().hex}.{suffix}"
    target = (base / stored_name).resolve()
    if target.parent != base:
        raise APIError("文件保存路径无效")
    target.write_bytes(content)
    return {
        "original_file_name": original_name,
        "stored_file_name": stored_name,
        "file_path": str(target),
        "file_type": suffix,
        "file_size": len(content),
        # SHA-256 在 knowledge_document 上有唯一约束，用于按内容去重。
        "file_sha256": hashlib.sha256(content).hexdigest(),
    }


def remove_stored_file(file_path):
    """只允许删除知识库根目录下的直接子文件，拒绝越界路径。"""
    base = Path(current_app.config["RAG_UPLOAD_DIRECTORY"]).resolve()
    target = Path(file_path).resolve()
    if target.parent != base:
        raise APIError("拒绝删除知识库目录之外的文件")
    if target.exists():
        target.unlink()
