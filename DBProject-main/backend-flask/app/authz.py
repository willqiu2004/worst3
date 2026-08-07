from functools import wraps

from flask import g, session

from .db import query_one
from .utils import APIError


ROLES = {"elder", "child", "doctor", "admin"}


def current_user():
    user = getattr(g, "current_user", None)
    if not user:
        raise APIError("请先登录", code="unauthorized", status=401)
    return user


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user.get("role") not in allowed_roles:
                raise APIError("无权执行此操作", code="forbidden", status=403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def approved_doctor_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user.get("role") != "doctor":
            raise APIError("仅医生可执行此操作", code="forbidden", status=403)
        profile = query_one(
            "SELECT audit_status FROM doctor_profile WHERE user_id=%s",
            (user["id"],),
        )
        if not profile or profile.get("audit_status") != "approved":
            raise APIError("医生认证尚未通过", code="forbidden", status=403)
        return view(*args, **kwargs)

    return wrapper


def load_session_user():
    user_id = session.get("userId")
    if not user_id:
        return None
    row = query_one(
        """
        SELECT id,phone,role,status,name,session_version,must_change_password
        FROM `user`
        WHERE id=%s
        """,
        (user_id,),
    )
    if (
        not row
        or row.get("status") != "active"
        or int(row.get("session_version") or 0)
        != int(session.get("sessionVersion", -1))
    ):
        session.clear()
        return None
    row["must_change_password"] = bool(row.get("must_change_password"))
    return row
