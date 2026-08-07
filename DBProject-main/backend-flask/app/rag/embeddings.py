# ----------------------------------------------------------- #
# Description：加载本地中文embedding模型，只负责把文本 -> 向量
# Date: 06/08/2026
# Author: Tian Qiu
# Annotation: 避免产生多个实例 -> 进程内互斥锁
# ----------------------------------------------------------- #

from threading import Lock
from pathlib import Path
from flask import current_app

_embedding = None               # 缓存当前进程已经创建的模型
_embedding_signature = None     # 检测Flask配置是否发生变化
_embedding_lock = Lock()        # 线程互斥锁，防止多个请求同时加载embedding模型

# Function: 检查本地Hugging Face缓存中是否存在embedding模型
# Input: cache_directory, model_name
# Output: True/False
def _has_complete_snapshot(cache_directory, model_name):
    model_cache = Path(cache_directory) / (
        "models--" + model_name.replace("/", "--")
    ) / "snapshots"
    if not model_cache.is_dir():
        return False
    return any(
        (snapshot / "config.json").is_file()
        and (snapshot / "modules.json").is_file()
        and any(snapshot.glob("*.safetensors"))
        for snapshot in model_cache.iterdir()
        if snapshot.is_dir()
    )


# Function: 根据Flask配置加载并缓存embedding模型
# Input: None
# Output: embedding模型
def get_embeddings():
    global _embedding, _embedding_signature
    signature = (
        current_app.config["EMBEDDING_MODEL_NAME"],
        current_app.config["EMBEDDING_DEVICE"],
        current_app.config["EMBEDDING_CACHE_DIRECTORY"],
    )
    if _embedding is not None and _embedding_signature == signature:
        return _embedding
    with _embedding_lock:
        if _embedding is None or _embedding_signature != signature:
            from langchain_huggingface import HuggingFaceEmbeddings

            _embedding = HuggingFaceEmbeddings(
                model_name=signature[0],
                model_kwargs={
                    "device": signature[1],
                    "local_files_only": _has_complete_snapshot(
                        signature[2],
                        signature[0],
                    ),
                },
                cache_folder=signature[2],
                encode_kwargs={"normalize_embeddings": True},
            )
            _embedding_signature = signature
    return _embedding
