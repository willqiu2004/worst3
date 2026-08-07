# ----------------------------------------------------------- #
# Description: 把上传的PDF、DOCX、TXT解析成文本，清理，切成可检索的文本块
# Date: 06/08/2026
# Author: Tian Qiu
# ----------------------------------------------------------- #
import re

from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from ..utils import APIError

# Function: 根据数据库记录的file_type选择对应LangChain text loader
# Input: document字典: {file_type, file_path}
# Output：对应文件类型的LangChain Loader对象
# Annotation: 只做文件与loader的对应关系，不做进一步处理
def _loader(document):
    file_type = document["file_type"]
    file_path = document["file_path"]
    if file_type == "pdf":
        return PyPDFLoader(file_path)
    if file_type == "docx":
        return Docx2txtLoader(file_path)
    if file_type == "txt":
        return TextLoader(file_path, encoding="utf-8", autodetect_encoding=True)
    raise APIError("不支持的知识文件类型")

# Function: 统一空白和换行，防止影响向量检索
# Input: 原始文本字符串text
# Output: 删除空字符、统一空格和换行后的字符串
def _clean_text(text):
    """统一空白和换行，降低排版噪声对分块与向量检索的影响。"""
    value = str(text or "").replace("\x00", "")     # 空字符
    value = re.sub(r"[\t\f\v]+", " ", value)
    value = re.sub(r"\r\n?", "\n", value)
    value = re.sub(r"[ \u3000]+", " ", value)       # 中文排版的空格
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()

# Function: 读取PDF/DOCX/TXT文件 -> 清理 -> 添加知识来源元数据 ->
#           将文字切分成适合Embedding的文本块
# Input: 
#   document: {file_type, file_path, document_name, medicine_name, document_type, source, version}
    chunk_size: 文本块最大字符数
    chunk_overlap: 相邻文本块重叠字符数
# Output: 
#   文本块列表result{chunk_index, content, page_number, metadata, vector_id}
def load_and_split(document, chunk_size, chunk_overlap):
    try:
        pages = _loader(document).load()        # page格式(page_content, metadata)
    except Exception as exc:
        raise APIError("文件内容解析失败，请确认文件未损坏或加密") from exc
    cleaned = []        # 保存清理后仍然包含有效文字的页面
    # 清理document中每一页：循环录入，同时在metadata中写入source(来源)
    for index, page in enumerate(pages):
        content = _clean_text(page.page_content)
        if not content:
            continue
        page.page_content = content     # 将未清理的内容 -> 清理内容
        source_page = page.metadata.get("page")
        page_number = (
            int(source_page) + 1
            if isinstance(source_page, int)
            else (index + 1 if document["file_type"] == "pdf" else None)
        )
        # 将页面数据 -> RAG需要元数据格式
        page.metadata = {
            "document_id": str(document["id"]),
            "document_name": document["document_name"],
            "medicine_name": document["medicine_name"],
            "document_type": document["document_type"],
            "source": document["source"],
            "version": document.get("version") or "",
            "page_number": page_number or 0,
        }
        cleaned.append(page)        # 该页面加入cleaned[]中
    if not cleaned:
        raise APIError("文件中未提取到可用文字")

    # 优先在段落、换行和中文句末切分；实在无法满足长度才退化到字符级
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", "。", "；", "！", "？", ".", ";", " ", ""],
    )
    chunks = splitter.split_documents(cleaned)  # chunks存放分块好的page_content(文本块内容)和metadata（原页面直接复制）
    result = []     # 保存整理后的所有文本块
    for index, chunk in enumerate(chunks):
        content = _clean_text(chunk.page_content)       # 二次清理
        if not content:
            continue
        metadata = dict(chunk.metadata)
        metadata["chunk_index"] = index
        result.append(
            {
                "chunk_index": index,
                "content": content,
                "page_number": metadata.get("page_number") or None,
                "metadata": metadata,
                "vector_id": f"doc-{document['id']}-chunk-{index}",
            }
        )
    if not result:
        raise APIError("文件分块后没有可用文字")
    return result
