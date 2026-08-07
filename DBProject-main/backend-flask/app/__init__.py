import click
from flask import Flask, g, request, session
from flask_cors import CORS
from pymysql.err import IntegrityError
from werkzeug.exceptions import HTTPException

from .authz import load_session_user
from .config import Config
from .db import execute
from .utils import APIError, ERROR_CODES, fail, local_now, ok


PUBLIC_PATHS = {
    "/api/health",
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/forgot-password",
}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
PASSWORD_CHANGE_PATHS = {
    "/api/auth/change-password",
    "/api/auth/logout",
}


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
        path_parts = request.path.strip("/").split("/")
        target_type = (
            path_parts[2]
            if len(path_parts) > 2 and path_parts[1] == "admin"
            else (path_parts[1] if len(path_parts) > 1 else "api")
        )
        target_id = next(
            (int(part) for part in reversed(path_parts) if part.isdigit()),
            None,
        )
        # 不直接信任可由客户端伪造的 X-Forwarded-For；反向代理部署时应在
        # 受控入口使用 ProxyFix，再由 request.remote_addr 提供可信来源。
        ip_address = str(request.remote_addr or "")[:45] or None
        try:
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
                    request.endpoint or "unknown",
                    request.method,
                    request.path,
                    target_type,
                    target_id,
                    f"{request.endpoint or 'unknown'} · HTTP {response.status_code}",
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
