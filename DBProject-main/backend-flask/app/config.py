import os
import secrets
from pathlib import Path

from dotenv import load_dotenv


BACKEND_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_ROOT / ".env")


def _session_secret_key():
    """优先读取部署密钥；本地未配置时创建并复用一个不入库的持久密钥。"""
    configured = str(os.getenv("FLASK_SECRET_KEY") or "").strip()
    if configured:
        return configured

    secret_file = BACKEND_ROOT / "data" / ".flask_secret_key"
    try:
        existing = secret_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    except FileNotFoundError:
        pass

    secret_file.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    try:
        # 独占创建可避免同一台机器上的多个后端进程各自写入不同密钥。
        descriptor = os.open(
            secret_file,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
    except FileExistsError:
        # 另一个进程刚刚创建了文件，统一复用它写入的密钥。
        existing = secret_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing
        raise RuntimeError("本地 Flask Session 密钥文件为空")
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(generated)
    return generated


def _local_path(env_name, default):
    """把 RAG 模型、Chroma 和上传目录等相对配置解析为后端下的绝对路径。"""
    configured = Path(os.getenv(env_name, default)).expanduser()
    if not configured.is_absolute():
        configured = BACKEND_ROOT / configured
    return str(configured.resolve())


class Config:
    # 生产环境优先使用 FLASK_SECRET_KEY；本地开发未配置时持久化随机密钥，
    # 避免每次重启都让浏览器中已有的 Flask Session 失效。
    SECRET_KEY = _session_secret_key()
    SESSION_COOKIE_PATH = "/api"
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE",
        "false",
    ).lower() in {"1", "true", "yes"}
    JSON_AS_ASCII = False
    RAG_MAX_FILE_SIZE_MB = max(1, int(os.getenv("RAG_MAX_FILE_SIZE_MB", "20")))
    MAX_CONTENT_LENGTH = int(
        os.getenv("MAX_CONTENT_LENGTH", str((RAG_MAX_FILE_SIZE_MB + 1) * 1024 * 1024))
    )
    DOCTOR_CREDENTIAL_MAX_FILE_SIZE_MB = max(1, int(os.getenv("DOCTOR_CREDENTIAL_MAX_FILE_SIZE_MB", "8")))
    DOCTOR_CREDENTIAL_UPLOAD_DIRECTORY = _local_path("DOCTOR_CREDENTIAL_UPLOAD_DIRECTORY", "./data/doctor_credentials")
    DOCTOR_OCR_LANG = os.getenv("DOCTOR_OCR_LANG", "chi_sim+eng")

    HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = int(os.getenv("FLASK_PORT", "8081"))
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes"}
    CORS_ORIGINS = [
        item.strip()
        for item in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:7081,http://127.0.0.1:7081",
        ).split(",")
        if item.strip()
    ]
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Australia/Sydney")

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_NAME = os.getenv("DB_NAME", "medication_guard")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_CHARSET = os.getenv("DB_CHARSET", "utf8mb4")

    MAX_TIMES_PER_PLAN = max(1, int(os.getenv("MAX_TIMES_PER_PLAN", "24")))
    ENABLE_TASK_SCHEDULER = os.getenv(
        "ENABLE_TASK_SCHEDULER",
        "true",
    ).lower() in {"1", "true", "yes"}
    TASK_SCHEDULER_INTERVAL_SECONDS = max(
        15,
        int(os.getenv("TASK_SCHEDULER_INTERVAL_SECONDS", "60")),
    )
    TASK_BACKFILL_DAYS = max(1, int(os.getenv("TASK_BACKFILL_DAYS", "31")))
    MISSED_GRACE_MINUTES = max(1, int(os.getenv("MISSED_GRACE_MINUTES", "60")))
    EXPIRY_WARNING_DAYS = max(0, int(os.getenv("EXPIRY_WARNING_DAYS", "7")))
    PLAN_END_WARNING_DAYS = max(0, int(os.getenv("PLAN_END_WARNING_DAYS", "3")))

    # -------------------- RAG / 大模型配置 --------------------
    # API Key 只在真正调用大模型时读取和校验，因此即使暂未配置 Key，登录、
    # 用药计划等非 RAG 功能仍然可以正常启动和使用。
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
    # 官方地址会在 rag/llm.py 中使用 ChatDeepSeek；如果这里换成 APIYi 等
    # OpenAI 兼容地址，则自动切换为 ChatOpenAI，不需要修改问答业务代码。
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    DEEPSEEK_TIMEOUT_SECONDS = max(
        5,
        int(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "60")),
    )
    DEEPSEEK_MAX_RETRIES = max(0, int(os.getenv("DEEPSEEK_MAX_RETRIES", "2")))

    # Embedding 在本机运行，用于把知识片段和用户问题转换成可比较的向量。
    EMBEDDING_MODEL_NAME = os.getenv(
        "EMBEDDING_MODEL_NAME",
        "BAAI/bge-small-zh-v1.5",
    )
    EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")
    EMBEDDING_CACHE_DIRECTORY = _local_path(
        "EMBEDDING_CACHE_DIRECTORY",
        "./data/embedding_models",
    )
    # Chroma 保存向量；MySQL 保存文档、原文分块、对话和引用等结构化数据。
    CHROMA_PERSIST_DIRECTORY = _local_path(
        "CHROMA_PERSIST_DIRECTORY",
        "./data/chroma",
    )
    RAG_UPLOAD_DIRECTORY = _local_path(
        "RAG_UPLOAD_DIRECTORY",
        "./data/rag_uploads",
    )
    # 分块保留少量重叠，避免一句完整的用药说明刚好被截断在两个片段之间。
    RAG_CHUNK_SIZE = max(100, int(os.getenv("RAG_CHUNK_SIZE", "800")))
    RAG_CHUNK_OVERLAP = max(0, int(os.getenv("RAG_CHUNK_OVERLAP", "120")))
    if RAG_CHUNK_OVERLAP >= RAG_CHUNK_SIZE:
        RAG_CHUNK_OVERLAP = max(0, RAG_CHUNK_SIZE // 5)
    # 最多取前 TOP_K 个片段，并丢弃低于相关度阈值的结果。
    RAG_TOP_K = max(1, int(os.getenv("RAG_TOP_K", "5")))
    RAG_SCORE_THRESHOLD = min(
        1.0,
        max(0.0, float(os.getenv("RAG_SCORE_THRESHOLD", "0.35"))),
    )
    RAG_MAX_QUESTION_LENGTH = max(
        100,
        int(os.getenv("RAG_MAX_QUESTION_LENGTH", "1000")),
    )
    # 历史消息仅用于理解“它、这个药”等指代；用药事实仍必须来自本次检索资料。
    RAG_HISTORY_LIMIT = max(2, int(os.getenv("RAG_HISTORY_LIMIT", "10")))
    RAG_DUPLICATE_WINDOW_SECONDS = max(
        0,
        int(os.getenv("RAG_DUPLICATE_WINDOW_SECONDS", "2")),
    )
