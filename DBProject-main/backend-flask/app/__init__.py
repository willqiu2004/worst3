import json
import click
from flask import Flask, g, request, session
from flask_cors import CORS
from pymysql.err import IntegrityError
from werkzeug.exceptions import HTTPException

from .authz import load_session_user
from .config import Config
from .db import execute, query_one
from .utils import APIError, ERROR_CODES, fail, local_now, ok


PUBLIC_PATHS = {
    "/api/health",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/forgot-password",
    "/api/auth/doctor-credential/ocr",
}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PASSWORD_CHANGE_PATHS = {
    "/api/auth/change-password",
    "/api/auth/logout",
}


def _business_audit_entry(response):
    """把技术路由转换为管理员能直接理解的中文业务审计记录。"""
    endpoint = request.endpoint or "unknown"
    payload = request.get_json(silent=True) or {}
    response_payload = response.get_json(silent=True) or {}
    data = response_payload.get("data") or {}
    target_id = None
    target_type = "系统"
    action = "执行了系统操作"
    detail = response_payload.get("msg") or "操作成功"

    if endpoint == "admin.update_user_status":
        target_id = request.view_args.get("user_id")
        target = query_one("SELECT name,phone FROM `user` WHERE id=%s", (target_id,)) or {}
        status = payload.get("status")
        action = ("停用了" if status == "disabled" else "恢复了") + f"用户“{target.get('name') or target.get('phone') or target_id}”的账号"
        target_type = "用户账号"
        detail = f"账号状态修改为：{'停用' if status == 'disabled' else '正常'}"
    elif endpoint == "admin.audit_doctor":
        target_id = request.view_args.get("user_id")
        target = query_one("SELECT name,phone FROM `user` WHERE id=%s", (target_id,)) or {}
        approved = payload.get("auditStatus") == "approved"
        action = ("通过了" if approved else "拒绝了") + f"医生“{target.get('name') or target.get('phone') or target_id}”的认证"
        target_type = "医生审核"
        detail = f"审核结果：{'通过' if approved else '拒绝'}"
        if payload.get("auditReason"):
            detail += f"；审核说明：{payload['auditReason']}"
    elif endpoint in {"admin.create_medicine", "admin.create_medicine_variety"}:
        name = data.get("name") or payload.get("name") or "未命名药品"
        target_id = data.get("id")
        count = data.get("variantCount") or 1
        action = f"新增了药品“{name}”"
        target_type = "药品信息"
        detail = f"药品名称：{name}；分类：{data.get('category') or payload.get('category') or '-'}；新增规格数：{count}"
    elif endpoint == "admin.update_medicine":
        target_id = request.view_args.get("medicine_id")
        medicine = query_one("SELECT name,specification,category,status FROM medicine WHERE id=%s", (target_id,)) or {}
        action = f"修改了药品“{medicine.get('name') or target_id}”"
        target_type = "药品信息"
        changes = []
        labels = {"name": "名称", "specification": "规格", "category": "分类", "status": "状态"}
        for key, label in labels.items():
            if key in payload:
                value_text = {"active": "启用", "inactive": "停用"}.get(payload[key], payload[key])
                changes.append(f"{label}改为“{value_text}”")
        detail = "；".join(changes) or f"当前规格：{medicine.get('specification') or '-'}"
    elif endpoint == "admin.delete_medicine":
        target_id = request.view_args.get("medicine_id")
        name = data.get("name") or target_id
        specification = data.get("specification") or "-"
        action = f"删除了药品“{name}”"
        target_type = "药品信息"
        detail = f"删除规格：{specification}；关联的同服禁忌规则已级联删除，历史计划保留药品名称快照"
    elif endpoint == "admin_rag.upload_document":
        target_id = data.get("id")
        document_name = data.get("documentName") or data.get("document_name") or request.form.get("documentName") or "未命名文件"
        action = f"上传了 RAG 知识文件“{document_name}”"
        target_type = "RAG 知识库"
        detail = f"资料类型：{request.form.get('documentType') or '-'}；关联药品：{request.form.get('medicineName') or '-'}；来源：{request.form.get('source') or '-'}"
    elif endpoint and endpoint.startswith("admin_rag."):
        target_id = (request.view_args or {}).get("document_id")
        verb = {"enable_document": "启用了", "disable_document": "停用了", "reparse_document": "重新解析了", "delete_document": "删除了"}.get(endpoint.split(".")[-1], "维护了")
        action = f"{verb} RAG 知识文件（编号 {target_id or '-'}）"
        target_type = "RAG 知识库"
    elif endpoint == "auth.update_profile":
        action = "修改了自己的邮箱"
        target_type = "个人资料"
        detail = f"新邮箱：{payload.get('email') or '未填写'}"
    elif endpoint == "auth.change_password":
        action = "修改了自己的登录密码"
        target_type = "账号安全"
        detail = "密码已安全更新，日志不记录密码内容"
    else:
        endpoint_names = {
            "auth.register": "注册了新账号", "auth.logout": "退出了系统",
            "medicine.create_plan": "新增了用药计划", "medicine.update_plan": "修改了用药计划",
        }
        action = endpoint_names.get(endpoint, "完成了一项系统操作")
        target_type = "其他"
    return action[:100], target_type[:50], target_id, detail[:500]


def create_app(config_object=Config):
    """创建并配置 Flask 应用，注册业务/RAG 路由以及全局请求和错误处理。"""
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.json.ensure_ascii = False
    CORS(
        app,
        supports_credentials=True,
        origins=app.config["CORS_ORIGINS"],
    )

    from .admin_routes import admin_bp
    # RAG 分为管理员知识库接口和普通登录用户问答接口；在这里只注册路由，
    # 不会立即加载 Embedding 模型或连接 DeepSeek。
    from .admin_rag_routes import admin_rag_bp
    from .auth_routes import auth_bp
    from .doctor_routes import doctor_bp
    from .medication_routes import medicine_bp
    from .relation_routes import relation_bp
    from .rag_routes import rag_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(medicine_bp)
    app.register_blueprint(relation_bp)
    app.register_blueprint(doctor_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(admin_rag_bp)
    app.register_blueprint(rag_bp)

    @app.before_request
    def require_login():
        """在进入业务或 RAG 路由前检查请求来源、Session 和强制改密状态。"""
        if request.method == "OPTIONS" or not request.path.startswith("/api"):
            return None
        origin = request.headers.get("Origin")
        if (
            request.method in WRITE_METHODS
            and origin
            and origin not in app.config["CORS_ORIGINS"]
        ):
            raise APIError("请求来源不受信任", code="forbidden", status=403)
        if request.path in PUBLIC_PATHS:
            return None
        user = load_session_user()
        if not user:
            raise APIError("请先登录", code="unauthorized", status=401)
        g.current_user = user
        if (
            user.get("must_change_password")
            and request.path not in PASSWORD_CHANGE_PATHS
            and not (
                request.path == "/api/auth/profile"
                and request.method == "GET"
            )
        ):
            raise APIError(
                "请先修改初始密码",
                code="forbidden",
                status=403,
                data={"mustChangePassword": True},
            )
        return None

    @app.after_request
    def write_operation_log(response):
        """为成功的写请求追加操作日志，日志失败不影响原业务响应。"""
        if (
            request.method not in WRITE_METHODS
            or not request.path.startswith("/api")
            or response.status_code >= 400
            or request.path == "/api/health"
        ):
            return response
        user = getattr(g, "current_user", None)
        user_id = user.get("id") if user else session.get("userId")
        # 不直接信任可由客户端伪造的 X-Forwarded-For；反向代理部署时应在
        # 受控入口使用 ProxyFix，再由 request.remote_addr 提供可信来源。
        ip_address = str(request.remote_addr or "")[:45] or None
        try:
            action, target_type, target_id, detail = _business_audit_entry(response)
            execute(
                """
                INSERT INTO operation_log(
                    user_id,action,method,path,target_type,target_id,
                    detail,ip_address,created_at
                )
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,NOW())
                """,
                (
                    user_id,
                    action,
                    request.method,
                    request.path,
                    target_type,
                    target_id,
                    detail,
                    ip_address,
                ),
            )
        except Exception:
            app.logger.exception("写入操作日志失败")
        return response

    @app.errorhandler(APIError)
    def handle_api_error(error):
        """把可预期业务异常转换成统一 code/msg/data JSON 响应。"""
        return fail(
            error.message,
            code=error.code,
            status=error.status,
            data=error.data,
        )

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(error):
        """把未在具体路由处理的数据库约束冲突转换成 409 响应。"""
        app.logger.warning("数据库约束冲突: %s", error)
        return fail(
            "数据已存在或被其他记录引用",
            code="conflict",
            status=409,
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        """把 Flask/Werkzeug HTTP 异常转换成统一 JSON，包括 RAG 文件超限。"""
        if error.code == 413:
            # Flask 会在进入上传路由前依据 MAX_CONTENT_LENGTH 拒绝超大文件，
            # 因此在全局错误层转换成前端可直接展示的中文提示。
            return fail(
                f"上传内容过大，知识文件不能超过 {app.config['RAG_MAX_FILE_SIZE_MB']} MB",
                code="bad_request",
                status=413,
            )
        code = "not_found" if error.code == 404 else "bad_request"
        return fail(error.description, code=code, status=error.code)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        """记录未预期异常的服务端堆栈，并向客户端隐藏内部实现细节。"""
        app.logger.exception("未处理的接口异常")
        return fail(
            "系统异常，请稍后重试",
            code="server_error",
            status=500,
        )

    @app.get("/api/health")
    def health():
        """返回应用进程、目标数据库名称和当前业务时区时间。"""
        return ok(
            {
                "status": "ok",
                "database": app.config["DB_NAME"],
                "time": local_now(),
            }
        )

    @app.cli.command("generate-medication-tasks")
    @click.option("--date", "date_value", default=None, help="YYYY-MM-DD，默认今天")
    def generate_medication_tasks_command(date_value):
        """通过 Flask CLI 幂等生成指定日期的全部有效用药任务。"""
        from .services import generate_tasks
        from .utils import parse_date

        target_date = parse_date(date_value, field_name="date") if date_value else None
        result = generate_tasks(target_date)
        click.echo(
            f"eligible={result['eligible']} created={result['created']} date={result['date']}"
        )

    @app.cli.command("expire-medication-tasks")
    @click.option("--grace-minutes", default=None, type=int)
    def expire_medication_tasks_command(grace_minutes):
        """通过 Flask CLI 把超过宽限期的待服任务标记为漏服并通知子女。"""
        from .services import expire_tasks

        result = expire_tasks(grace_minutes=grace_minutes)
        click.echo(
            f"expired={result['expired']} notifications={result['notifications']}"
        )

    return app
