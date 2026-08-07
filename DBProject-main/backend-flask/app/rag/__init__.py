"""用药知识库 RAG 领域模块。"""
"""智能药箱 RAG 子系统。

模块分层：文件保存与解析 → Embedding/Chroma → Repository → 业务 Service → HTTP 路由。
该包不在导入时初始化模型，避免 DeepSeek 或 Embedding 配置影响普通用药业务启动。
"""
