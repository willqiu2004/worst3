# ----------------------------------------------------------- #
# Description：读取chunk -> embedding向量化 -> 存储在chroma中
# Date: 06/08/2026
# Author: Tian Qiu
# Annotation: chroma提供向量删除和相似度检索功能
# ----------------------------------------------------------- #
from pathlib import Path
from threading import Lock
from flask import current_app
from langchain_core.documents import Document
from ..utils import APIError
from .embeddings import get_embeddings

_store = None
_store_directory = None
_store_lock = Lock()


# Function: 根据CHROMA_PERSIST_DIRECTORY创建或复用Chroma向量库单例，
#           并配置Embedding模型和cosine相似度
# Input: None
# Output: Chroma instance
# Annotation: 首次调用时创建目录并初始化Chroma，后续调用直接复用_store；
#             在VectorStoreService的add()、delete()和search()中调用
def get_vector_store():
    global _store, _store_directory
    directory = current_app.config["CHROMA_PERSIST_DIRECTORY"]
    if _store is not None and _store_directory == directory:
        return _store
    with _store_lock:
        if _store is None or _store_directory != directory:
            from langchain_chroma import Chroma

            Path(directory).mkdir(parents=True, exist_ok=True)
            _store = Chroma(
                collection_name="medication_knowledge",
                persist_directory=directory,
                embedding_function=get_embeddings(),
                collection_metadata={"hnsw:space": "cosine"},
            )
            _store_directory = directory
    return _store

# 
class VectorStoreService:

    # Function: 将MySQL分块转换成LangChain Document，调用get_vector_store()向量化，配上vector_id，调用get_vector_store()写入Chroma向量库
    # Input: chunks
    # Output: None
    # Annotation: Chroma通过get_vector_store()配置的Embedding模型自动计算向量
    # langchain document模式：(page_content, metadata{document_id, chunk_id, document_name, medicine_name, page_number, vector_id})    
    @staticmethod
    def add(chunks):        # chunks有mysql中传入
        documents = []      # 要写入chroma的文本和元数据
        ids = []            # 向量在chroma中的唯一id
        for chunk in chunks:
            metadata = dict(chunk["metadata"])      # 复制元数据
            metadata["chunk_id"] = str(chunk["id"])
            metadata["vector_id"] = chunk["vector_id"]
            # 转换乘langchain document模式(page_content, metadata{document_id, chunk_id, document_name, medicine_name, page_number, vector_id})
            documents.append(Document(page_content=chunk["content"], metadata=metadata))
            ids.append(chunk["vector_id"])
        try:
            get_vector_store().add_documents(documents=documents, ids=ids)
        except Exception as exc:        # 如果批量添加中途失败，尽力删除本批ID
            try:
                get_vector_store().delete(ids=ids)
            except Exception:
                pass
            raise APIError("向量生成或写入失败，请检查 Embedding 服务") from exc

    # Function: 根据vector_ids从Chroma删除对应向量
    # Input: vector_ids
    # Output: None
    # Annotation: 在文档重新解析或彻底删除前调用，不会删除原始文件，文档记录，文本分块
    #             删除有顺序：先删chroma向量，再删sql分块，再删磁盘文件
    @staticmethod
    def delete(vector_ids):
        if not vector_ids:
            return
        try:
            get_vector_store().delete(ids=vector_ids)
        except Exception as exc:
            raise APIError("向量数据删除失败，请稍后重试") from exc

    # Function: 在指定document_ids范围内，根据用户问题执行cosine向量相似度检索
    # Input: 
    #   question: 用户问题
    #   document_ids: 允许参与本次检索的知识文档ID
    #   top_k: 最多返回多少个相似文本块
    # Output: [(Document, relevance_score)]
    # Annotation: 在RetrieverService.retrieve()中调用
    @staticmethod
    def search(question, document_ids, top_k):
        if not document_ids:
            return []
        string_ids = [str(item) for item in document_ids]
        metadata_filter = (
            {"document_id": string_ids[0]}
            if len(string_ids) == 1
            else {"document_id": {"$in": string_ids}}
        )
        try:
            return get_vector_store().similarity_search_with_relevance_scores(
                question,
                k=top_k,
                filter=metadata_filter,
            )
        except Exception as exc:
            raise APIError("知识库检索暂时不可用，请稍后重试") from exc
