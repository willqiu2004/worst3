# RAG 用药知识问答模块

## 技术选择

- 前端沿用 Vue 2、Vue Router、Element UI 与现有 Axios 封装。
- 后端沿用 Flask Session、`@roles_required("admin")`、PyMySQL 和统一
  `code/msg/data` 响应。
- LLM 使用 LangChain 官方 `langchain-deepseek` 的 `ChatDeepSeek`，直连
  `https://api.deepseek.com`。
- Embedding 使用本地 `BAAI/bge-small-zh-v1.5`，向量维度 512。
- 向量库使用持久化 Chroma；只有数据库中解析成功且已启用文件的 document ID
  才会进入检索过滤条件。
- 文档解析使用 `PyPDFLoader`、`Docx2txtLoader`、`TextLoader`，文本分块使用
  `RecursiveCharacterTextSplitter`。

## 安装与迁移

```powershell
cd backend-flask
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

在现有 `medication_guard` 数据库执行
`数据库/migrations/002_rag_module.sql`。迁移只新增以下表：

- `knowledge_document`
- `knowledge_chunk`
- `rag_conversation`
- `rag_message`
- `rag_message_reference`

## 配置

后端自动加载 `backend-flask/.env`。真实 Key 只放在这个已忽略的本地文件中：

```dotenv
DEEPSEEK_API_KEY=你的真实_Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
EMBEDDING_MODEL_NAME=BAAI/bge-small-zh-v1.5
EMBEDDING_DEVICE=cpu
EMBEDDING_CACHE_DIRECTORY=./data/embedding_models
CHROMA_PERSIST_DIRECTORY=./data/chroma
RAG_UPLOAD_DIRECTORY=./data/rag_uploads
RAG_CHUNK_SIZE=800
RAG_CHUNK_OVERLAP=120
RAG_TOP_K=5
RAG_SCORE_THRESHOLD=0.35
RAG_MAX_FILE_SIZE_MB=20
```

若 Key 未配置，原系统仍可正常启动，只有问答接口返回 503 和明确配置提示。

## 操作流程

1. 管理员打开“RAG 知识库管理”，填写名称、药品、资料类型、来源和版本并上传。
2. 系统验证扩展名、MIME、文件签名、大小、空文件、重复哈希和文件名安全性。
3. 系统保存 UUID 文件名，解析、清洗、分块、向量化并写入 Chroma。
4. 管理员确认解析成功后手动启用。
5. 登录用户点击右下角悬浮球进入“用药知识助手”。
6. 回答展示真实检索来源；没有足够资料时不调用模型补写医学事实。

停用会立即把 document ID 排除在检索范围外。重解析会先删除旧分块和向量；删除
会移除原文件、数据库记录、分块和向量。所有写接口继续写入原有操作日志。

## API

普通登录用户：

- `POST /api/rag/chat`
- `POST /api/rag/conversations`
- `GET /api/rag/conversations`
- `GET /api/rag/conversations/{id}/messages`
- `DELETE /api/rag/conversations/{id}`

仅管理员：

- `POST /api/admin/rag/documents`
- `GET /api/admin/rag/documents`
- `GET /api/admin/rag/documents/{id}`
- `PUT /api/admin/rag/documents/{id}/enable`
- `PUT /api/admin/rag/documents/{id}/disable`
- `POST /api/admin/rag/documents/{id}/reparse`
- `DELETE /api/admin/rag/documents/{id}`

## 验证

```powershell
cd backend-flask
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

cd ..\frontend-xai-base
npm run build
```

首次运行 Embedding 需要访问 Hugging Face 下载模型。下载完整后会从项目内缓存离线
加载。DeepSeek 联调还需要你自己的有效 Key；测试不会伪造或写入真实 Key。
