import re
import secrets

from flask import Blueprint, session
from pymysql.err import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .authz import ROLES, current_user
from .db import db_cursor, query_one
from .utils import APIError, int_value, json_body, ok, text_value, value


auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

PHONE_PATTERN = re.compile(r"^\+?\d{6,20}$")
PROFILE_COLUMNS = {
    "name": "name",
    "gender": "gender",
    "age": "age",
    "email": "email",
    "emergencyContact": "emergency_contact",
    "emergency_contact": "emergency_contact",
}


def _validate_phone(phone):
    if not PHONE_PATTERN.fullmatch(phone):
        raise APIError("手机号格式错误")


def _validate_password(password):
    if len(password) < 6 or len(password) > 128:
        raise APIError("密码长度必须为 6 到 128 位")


def _new_recovery_code():
    # 约 72 bit 随机性，只在创建或重置成功时向用户展示一次。
    return secrets.token_urlsafe(9)


def _doctor_values(payload):
    nested = value(payload, "doctorProfile", "doctor_profile", {}) or {}
    if not isinstance(nested, dict):
        raise APIError("doctorProfile 格式错误")
    return {
        "license_no": text_value(
            nested,
            "licenseNo",
            "license_no",
            required=True,
            max_length=80,
        ),
        "institution": text_value(nested, "institution", required=True, max_length=120),
        "specialty": text_value(nested, "specialty", max_length=100),
        "practice_info": text_value(
            nested,
            "practiceInfo",
            "practice_info",
            max_length=500,
        ),
    }


def _profile(user_id):
    row = query_one(
        """
        SELECT id,phone,role,status,name,gender,age,email,emergency_contact,
               must_change_password,created_at,updated_at
        FROM `user`
        WHERE id=%s
        """,
        (user_id,),
    )
    if not row:
        raise APIError("用户不存在", code="not_found", status=404)
    if row.get("role") == "doctor":
        row["doctor_profile"] = query_one(
            """
            SELECT license_no,institution,specialty,practice_info,audit_status,
                   audit_reason,audited_at,created_at,updated_at
            FROM doctor_profile
            WHERE user_id=%s
            """,
            (user_id,),
        )
    return row


@auth_bp.post("/register")
def register():
    payload = json_body()
    phone = text_value(payload, "phone", required=True, max_length=20)
    password = text_value(payload, "password", required=True, max_length=128)
    role = text_value(payload, "role", required=True, max_length=20)
    name = text_value(payload, "name", required=True, max_length=50)
    _validate_phone(phone)
    _validate_password(password)
    if role not in ROLES - {"admin"}:
        raise APIError("注册角色只能是 elder、child 或 doctor")
    gender = text_value(payload, "gender", max_length=20) or "unknown"
    if gender not in {"male", "female", "unknown"}:
        raise APIError("gender 只能是 male、female 或 unknown")
    age = int_value(value(payload, "age"), field_name="age", minimum=0, maximum=150)
    email = text_value(payload, "email", max_length=120) or None
    emergency_contact = text_value(
        payload,
        "emergencyContact",
        "emergency_contact",
        max_length=100,
    ) or None
    doctor_values = _doctor_values(payload) if role == "doctor" else None
    recovery_code = _new_recovery_code()

    try:
        with db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id FROM `user` WHERE phone=%s", (phone,))
            if cursor.fetchone():
                raise APIError("手机号已注册", code="conflict", status=409)
            cursor.execute(
                """
                INSERT INTO `user`(
                    phone,password_hash,recovery_code_hash,role,status,name,
                    gender,age,email,emergency_contact,created_at,updated_at
                )
                VALUES(%s,%s,%s,%s,'active',%s,%s,%s,%s,%s,NOW(),NOW())
                """,
                (
                    phone,
                    generate_password_hash(password),
                    generate_password_hash(recovery_code),
                    role,
                    name,
                    gender,
                    age,
                    email,
                    emergency_contact,
                ),
            )
            user_id = cursor.lastrowid
            if doctor_values:
                cursor.execute(
                    """
                    INSERT INTO doctor_profile(
                        user_id,license_no,institution,specialty,practice_info,
                        audit_status,created_at,updated_at
                    )
                    VALUES(%s,%s,%s,%s,%s,'pending',NOW(),NOW())
                    """,
                    (
                        user_id,
                        doctor_values["license_no"],
                        doctor_values["institution"],
                        doctor_values["specialty"] or None,
                        doctor_values["practice_info"] or None,
                    ),
                )
    except IntegrityError as exc:
        raise APIError("手机号或医生执业编号已存在", code="conflict", status=409) from exc

    return ok(
        {
            "userId": user_id,
            "role": role,
            "doctorAuditStatus": "pending" if role == "doctor" else None,
            "recoveryCode": recovery_code,
        },
        "注册成功",
        status=201,
    )


@auth_bp.post("/login")
def login():
    payload = json_body()
    phone = text_value(payload, "phone", required=True, max_length=20)
    password = text_value(payload, "password", required=True, max_length=128)
    _validate_phone(phone)
    row = query_one(
        """
        SELECT id,phone,password_hash,role,status,name,session_version,
               must_change_password
        FROM `user`
        WHERE phone=%s
        """,
        (phone,),
    )
    if not row or not check_password_hash(row.get("password_hash") or "", password):
        raise APIError("手机号或密码错误", code="unauthorized", status=401)
    if row.get("status") != "active":
        raise APIError("账号已停用", code="forbidden", status=403)
    session.clear()
    session["userId"] = row["id"]
    session["sessionVersion"] = int(row.get("session_version") or 0)
    return ok(
        {
            "userId": row["id"],
            "phone": row["phone"],
            "role": row["role"],
            "name": row.get("name"),
            "mustChangePassword": bool(row.get("must_change_password")),
        },
        "登录成功",
    )


@auth_bp.post("/logout")
def logout():
    user = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE `user`
            SET session_version=session_version+1,updated_at=NOW()
            WHERE id=%s
            """,
            (user["id"],),
        )
    session.clear()
    return ok(message="退出成功")


@auth_bp.post("/forgot-password")
def forgot_password():
    payload = json_body()
    phone = text_value(payload, "phone", required=True, max_length=20)
    recovery_code = text_value(
        payload,
        "recoveryCode",
        "recovery_code",
        required=True,
        max_length=100,
    )
    new_password = text_value(
        payload,
        "newPassword",
        "new_password",
        required=True,
        max_length=128,
    )
    _validate_phone(phone)
    _validate_password(new_password)
    next_recovery_code = _new_recovery_code()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,role,recovery_code_hash FROM `user`
            WHERE phone=%s AND status='active'
            FOR UPDATE
            """,
            (phone,),
        )
        row = cursor.fetchone()
        if (
            not row
            or row.get("role") == "admin"
            or not row.get("recovery_code_hash")
            or not check_password_hash(
                row.get("recovery_code_hash"),
                recovery_code,
            )
        ):
            raise APIError(
                "手机号或恢复码错误",
                code="bad_request",
                status=400,
            )
        cursor.execute(
            """
            UPDATE `user`
            SET password_hash=%s,recovery_code_hash=%s,
                session_version=session_version+1,must_change_password=0,
                updated_at=NOW()
            WHERE id=%s
            """,
            (
                generate_password_hash(new_password),
                generate_password_hash(next_recovery_code),
                row["id"],
            ),
        )
    return ok(
        {"recoveryCode": next_recovery_code},
        "密码已重置，请保存新的恢复码",
    )


@auth_bp.post("/change-password")
def change_password():
    user = current_user()
    payload = json_body()
    current_password = text_value(
        payload,
        "currentPassword",
        "current_password",
        required=True,
        max_length=128,
    )
    new_password = text_value(
        payload,
        "newPassword",
        "new_password",
        required=True,
        max_length=128,
    )
    _validate_password(new_password)
    row = query_one(
        "SELECT password_hash FROM `user` WHERE id=%s",
        (user["id"],),
    )
    if not row or not check_password_hash(
        row.get("password_hash") or "",
        current_password,
    ):
        raise APIError("当前密码错误")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE `user`
            SET password_hash=%s,session_version=session_version+1,
                must_change_password=0,updated_at=NOW()
            WHERE id=%s
            """,
            (generate_password_hash(new_password), user["id"]),
        )
        cursor.execute(
            "SELECT session_version FROM `user` WHERE id=%s",
            (user["id"],),
        )
        new_version = int(cursor.fetchone()["session_version"])
    session["sessionVersion"] = new_version
    return ok(message="密码已修改")


@auth_bp.get("/profile")
def get_profile():
    user = current_user()
    return ok(_profile(user["id"]))


@auth_bp.patch("/profile")
def update_profile():
    user = current_user()
    payload = json_body()
    assignments = []
    params = []
    seen_columns = set()
    for input_name, column in PROFILE_COLUMNS.items():
        if input_name not in payload or column in seen_columns:
            continue
        raw = payload[input_name]
        if column == "age":
            parsed = int_value(raw, field_name="age", minimum=0, maximum=150)
        else:
            parsed = str(raw).strip() if raw is not None else None
            if column == "name" and not parsed:
                raise APIError("name 不能为空")
            max_lengths = {
                "name": 50,
                "gender": 20,
                "email": 120,
                "emergency_contact": 100,
            }
            if parsed and len(parsed) > max_lengths.get(column, len(parsed)):
                raise APIError(
                    f"{input_name} 不能超过 {max_lengths[column]} 个字符"
                )
            if column == "gender":
                parsed = parsed or "unknown"
                if parsed not in {"male", "female", "unknown"}:
                    raise APIError("gender 只能是 male、female 或 unknown")
        assignments.append(f"{column}=%s")
        params.append(None if parsed == "" else parsed)
        seen_columns.add(column)
    doctor_payload = value(payload, "doctorProfile", "doctor_profile")
    if not assignments and doctor_payload is None:
        raise APIError("没有可更新的资料字段")

    with db_cursor(commit=True) as cursor:
        if assignments:
            assignments.append("updated_at=NOW()")
            cursor.execute(
                f"UPDATE `user` SET {','.join(assignments)} WHERE id=%s",
                tuple(params + [user["id"]]),
            )
        if doctor_payload is not None:
            if user.get("role") != "doctor":
                raise APIError("仅医生可修改执业信息", code="forbidden", status=403)
            doctor_values = _doctor_values(payload)
            cursor.execute(
                """
                UPDATE doctor_profile
                SET license_no=%s,institution=%s,specialty=%s,practice_info=%s,
                    audit_status='pending',audit_reason=NULL,audited_by=NULL,
                    audited_at=NULL,updated_at=NOW()
                WHERE user_id=%s
                """,
                (
                    doctor_values["license_no"],
                    doctor_values["institution"],
                    doctor_values["specialty"] or None,
                    doctor_values["practice_info"] or None,
                    user["id"],
                ),
            )
    return ok(_profile(user["id"]), "资料已更新")
