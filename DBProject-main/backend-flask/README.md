# 智能药箱用药安全守护平台 Flask API

首版后端使用 Flask、Flask-Cors 和 PyMySQL，默认连接
`127.0.0.1:3306/medication_guard`。后端不会创建或修改表结构；请先手工执行项目
`数据库/medication_guard.sql`。

## 启动

```powershell
cd backend-flask
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

配置通过环境变量覆盖，完整项目见 `.env.example`。后端会自动读取本目录的 `.env`；
生产环境也可以由 PowerShell、IDE 或部署平台注入同名变量并覆盖本地配置。

所有接口位于 `/api`，写接口接收 JSON，响应统一为：

```json
{"code": 1, "msg": "执行成功", "data": {}}
```

`code=1` 表示成功，其他值表示未登录、参数错误、无权限、不存在、冲突或系统异常。
登录使用 Flask session，浏览器跨域调用需携带 cookie。

## API 概览

- 认证资料：`/api/auth/register`、`login`、`logout`、`forgot-password`、
  `change-password`、`profile`
- 基础药品：`GET /api/medicines`、`GET /api/medicines/categories`
- 用药计划：`/api/plans`、`/api/plans/{id}`、`disable`、`archive`
- 多服药时点：`/api/plans/{id}/times`、`/api/plans/{id}/times/{timeId}`
- 每日任务：`/api/tasks`、`generate`、`expire`、`/{id}/confirm`、`/{id}/cancel`
- 老人首页：`GET /api/dashboard`
- 依从统计：`/api/statistics/summary`、`calendar`、`missed-analysis`
- 家庭绑定：`/api/family/requests`、`/api/family/relations`
- 医患绑定：`/api/doctor-relations`
- 通知关怀：`/api/notifications`、`/api/care`
- 医生端：`/api/doctor/patients`、患者 `overview`、`guidance`
- 老人接收指导：`GET /api/guidance`
- 管理端：`/api/admin/users`、`doctors`、`medicines`、
  `medicine-categories`、`logs`
- 用药知识问答：`/api/rag/chat`、`/api/rag/conversations`
- RAG 管理端：`/api/admin/rag/documents`

老人或已绑定子女可管理计划；认证医生仅可读取已绑定老人的计划和统计并发送
最多 200 字指导；管理员使用简单角色隔离维护账号、医生审核、药品和操作日志。
公开找回密码入口不会重置管理员账号；管理员须登录后使用 `change-password`。
普通用户注册成功时接口会返回一次恢复码，用户须自行妥善保存；找回密码需核验
手机号和恢复码，成功后旧恢复码作废并返回新的恢复码。改密、退出或找回密码会
递增会话版本，使其他客户端上的旧会话失效。初始化管理员首次登录后会被强制
修改默认密码。
部署时务必设置随机且保密的 `FLASK_SECRET_KEY`。未设置时后端会为当前进程生成
临时随机密钥，服务重启后旧会话自动失效。

## 每日维护

直接执行 `python run.py` 时，首版内置调度器会按配置间隔自动生成当天任务并
刷新漏服状态；跨日停机后会按 `TASK_BACKFILL_DAYS` 限制回补遗漏日期。生产部署若使用多进程 WSGI，应设置
`ENABLE_TASK_SCHEDULER=false`，再将以下两个幂等 CLI 命令交由操作系统或部署
平台定时调用，避免每个进程各自启动调度线程：

```powershell
$env:FLASK_APP="run:app"
flask generate-medication-tasks
flask expire-medication-tasks
```

也可由管理员调用对应 JSON API。老人打开当天任务或首页时还会补生成当天任务并
刷新漏服状态，避免首版未配置定时器时首页无数据。

## RAG 用药知识问答

首次启用前，在已初始化的数据库上执行增量迁移（不要重新执行会删除首版表的
`medication_guard.sql`）：

```powershell
mysql -u root -p medication_guard
```

进入 MySQL 后执行：

```sql
SOURCE ../数据库/migrations/002_rag_module.sql;
```

随后复制或编辑本目录 `.env`，至少设置：

```dotenv
DEEPSEEK_API_KEY=你的真实_Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
```

LangChain 当前提供官方 `langchain-deepseek` 包，本项目使用 `ChatDeepSeek` 直连
DeepSeek 官方地址，不需要 APIYi。只有在部署网络确实无法访问官方接口且你已有
OpenAI 兼容代理时，才把 `DEEPSEEK_BASE_URL`、Key 和模型名替换为代理提供的值；
自定义地址会自动改用 `ChatOpenAI` 兼容层，RAG 业务代码无需修改。

管理员从“RAG 知识库管理”上传 PDF、DOCX 或 UTF-8 TXT。上传会同步解析，但不会
自动启用；确认 `parseStatus=SUCCESS` 后手动启用。首次解析会下载
`BAAI/bge-small-zh-v1.5` 到 `data/embedding_models`，以后检测到完整快照时自动
离线加载。原始文件、模型缓存与 Chroma 数据均已加入 `.gitignore`。

测试命令：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
