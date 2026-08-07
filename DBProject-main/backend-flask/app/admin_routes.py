from flask import Blueprint, request
from pymysql.err import IntegrityError

from .authz import current_user, roles_required
from .db import db_cursor, query_all, query_one
from .utils import APIError, int_value, json_body, ok, text_value, value


admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _pagination():
    page = int_value(
        request.args.get("page") or 1,
        field_name="page",
        minimum=1,
        required=True,
    )
    page_size = int_value(
        request.args.get("pageSize") or 20,
        field_name="pageSize",
        minimum=1,
        maximum=200,
        required=True,
    )
    return page, page_size, (page - 1) * page_size


@admin_bp.get("/users")
@roles_required("admin")
def admin_users():
    page, page_size, offset = _pagination()
    role = str(request.args.get("role") or "").strip()
    status = str(request.args.get("status") or "").strip()
    search = str(request.args.get("search") or "").strip()
    where = ["1=1"]
    params = []
    if role:
        if role not in {"elder", "child", "doctor", "admin"}:
            raise APIError("role 参数错误")
        where.append("role=%s")
        params.append(role)
    if status:
        if status not in {"active", "disabled"}:
            raise APIError("status 参数错误")
        where.append("status=%s")
        params.append(status)
    if search:
        where.append("(name LIKE %s OR phone LIKE %s OR email LIKE %s)")
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])
    where_sql = " AND ".join(where)
    total = query_one(
        f"SELECT COUNT(*) AS total FROM `user` WHERE {where_sql}",
        tuple(params),
    )
    rows = query_all(
        f"""
        SELECT id,phone,role,status,name,gender,age,email,emergency_contact,
               created_at,updated_at
        FROM `user`
        WHERE {where_sql}
        ORDER BY created_at DESC,id DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params + [page_size, offset]),
    )
    return ok(
        {
            "items": rows,
            "page": page,
            "pageSize": page_size,
            "total": int((total or {}).get("total") or 0),
        }
    )


@admin_bp.patch("/users/<int:user_id>/status")
@roles_required("admin")
def update_user_status(user_id):
    payload = json_body()
    status = text_value(payload, "status", required=True, max_length=20)
    if status not in {"active", "disabled"}:
        raise APIError("status 只能是 active 或 disabled")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "SELECT id,role,status FROM `user` WHERE id=%s FOR UPDATE",
            (user_id,),
        )
        target = cursor.fetchone()
        if not target:
            raise APIError("用户不存在", code="not_found", status=404)
        if target.get("role") == "admin":
            raise APIError("管理员账号不在首版用户启停范围内", code="forbidden", status=403)
        if target.get("status") == status:
            return ok({"userId": user_id, "status": status}, "账号状态未变化")
        cursor.execute(
            """
            UPDATE `user`
            SET status=%s,session_version=session_version+1,updated_at=NOW()
            WHERE id=%s
            """,
            (status, user_id),
        )
    return ok({"userId": user_id, "status": status}, "账号状态已更新")


@admin_bp.get("/doctors")
@roles_required("admin")
def admin_doctors():
    page, page_size, offset = _pagination()
    audit_status = str(request.args.get("auditStatus") or "").strip()
    if audit_status and audit_status not in {"pending", "approved", "rejected"}:
        raise APIError("auditStatus 参数错误")
    where = ["u.role='doctor'"]
    params = []
    if audit_status:
        where.append("p.audit_status=%s")
        params.append(audit_status)
    where_sql = " AND ".join(where)
    total = query_one(
        f"""
        SELECT COUNT(*) AS total
        FROM `user` u
        JOIN doctor_profile p ON p.user_id=u.id
        WHERE {where_sql}
        """,
        tuple(params),
    )
    rows = query_all(
        f"""
        SELECT u.id AS user_id,u.phone,u.name,u.gender,u.age,u.email,u.status,
               p.license_no,p.institution,p.specialty,p.practice_info,
               p.audit_status,p.audit_reason,p.audited_by,p.audited_at,
               p.created_at,p.updated_at,a.name AS auditor_name
        FROM `user` u
        JOIN doctor_profile p ON p.user_id=u.id
        LEFT JOIN `user` a ON a.id=p.audited_by
        WHERE {where_sql}
        ORDER BY FIELD(p.audit_status,'pending','rejected','approved'),
                 p.updated_at DESC,p.id DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params + [page_size, offset]),
    )
    return ok(
        {
            "items": rows,
            "page": page,
            "pageSize": page_size,
            "total": int((total or {}).get("total") or 0),
        }
    )


@admin_bp.post("/doctors/<int:user_id>/audit")
@roles_required("admin")
def audit_doctor(user_id):
    payload = json_body()
    audit_status = text_value(
        payload,
        "auditStatus",
        "audit_status",
        required=True,
        max_length=20,
    )
    reason = text_value(
        payload,
        "auditReason",
        "audit_reason",
        max_length=255,
    ) or None
    if audit_status not in {"approved", "rejected"}:
        raise APIError("auditStatus 只能是 approved 或 rejected")
    if audit_status == "rejected" and not reason:
        raise APIError("拒绝认证时必须填写 auditReason")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE doctor_profile p
            JOIN `user` u ON u.id=p.user_id
            SET p.audit_status=%s,p.audit_reason=%s,p.audited_by=%s,
                p.audited_at=NOW(),p.updated_at=NOW()
            WHERE p.user_id=%s AND u.role='doctor'
            """,
            (audit_status, reason, current_user()["id"], user_id),
        )
        if not cursor.rowcount:
            cursor.execute(
                """
                SELECT p.id
                FROM doctor_profile p
                JOIN `user` u ON u.id=p.user_id
                WHERE p.user_id=%s AND u.role='doctor'
                """,
                (user_id,),
            )
            if not cursor.fetchone():
                raise APIError("医生资料不存在", code="not_found", status=404)
    return ok(
        {"userId": user_id, "auditStatus": audit_status, "auditReason": reason},
        "医生审核已完成",
    )


@admin_bp.get("/medicines")
@roles_required("admin")
def admin_medicines():
    search = str(request.args.get("search") or "").strip()
    category = str(request.args.get("category") or "").strip()
    status = str(request.args.get("status") or "").strip()
    sql = """
        SELECT id,name,specification,category,barcode,description,status,
               created_by,created_at,updated_at
        FROM medicine
        WHERE 1=1
    """
    params = []
    if search:
        sql += " AND (name LIKE %s OR specification LIKE %s OR barcode LIKE %s)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])
    if category:
        sql += " AND category=%s"
        params.append(category)
    if status:
        if status not in {"active", "inactive"}:
            raise APIError("status 参数错误")
        sql += " AND status=%s"
        params.append(status)
    sql += " ORDER BY category,name,specification,id"
    return ok(query_all(sql, tuple(params)))


@admin_bp.post("/medicines")
@roles_required("admin")
def create_medicine():
    payload = json_body()
    name = text_value(payload, "name", required=True, max_length=100)
    specification = text_value(
        payload,
        "specification",
        required=True,
        max_length=100,
    )
    category = text_value(payload, "category", required=True, max_length=80)
    barcode = text_value(payload, "barcode", max_length=80) or None
    description = text_value(payload, "description", max_length=500) or None
    try:
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO medicine(
                    name,specification,category,barcode,description,status,
                    created_by,created_at,updated_at
                )
                VALUES(%s,%s,%s,%s,%s,'active',%s,NOW(),NOW())
                """,
                (
                    name,
                    specification,
                    category,
                    barcode,
                    description,
                    current_user()["id"],
                ),
            )
            medicine_id = cursor.lastrowid
    except IntegrityError as exc:
        raise APIError("药品名称规格或条码已存在", code="conflict", status=409) from exc
    return ok(
        {
            "id": medicine_id,
            "name": name,
            "specification": specification,
            "category": category,
            "barcode": barcode,
            "description": description,
            "status": "active",
        },
        "药品已创建",
        status=201,
    )


@admin_bp.patch("/medicines/<int:medicine_id>")
@roles_required("admin")
def update_medicine(medicine_id):
    payload = json_body()
    allowed = {
        "name": ("name", 100),
        "specification": ("specification", 100),
        "category": ("category", 80),
        "barcode": ("barcode", 80),
        "description": ("description", 500),
        "status": ("status", 20),
    }
    assignments = []
    params = []
    for input_name, (column, max_length) in allowed.items():
        if input_name not in payload:
            continue
        parsed = (
            str(payload[input_name]).strip()
            if payload[input_name] is not None
            else None
        )
        if input_name in {"name", "specification", "category"} and not parsed:
            raise APIError(f"{input_name} 不能为空")
        if parsed and len(parsed) > max_length:
            raise APIError(f"{input_name} 不能超过 {max_length} 个字符")
        if input_name == "status" and parsed not in {"active", "inactive"}:
            raise APIError("status 只能是 active 或 inactive")
        assignments.append(f"{column}=%s")
        params.append(parsed or None)
    if not assignments:
        raise APIError("没有可更新的药品字段")
    assignments.append("updated_at=NOW()")
    try:
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                f"UPDATE medicine SET {','.join(assignments)} WHERE id=%s",
                tuple(params + [medicine_id]),
            )
            if not cursor.rowcount:
                cursor.execute("SELECT id FROM medicine WHERE id=%s", (medicine_id,))
                if not cursor.fetchone():
                    raise APIError("药品不存在", code="not_found", status=404)
    except IntegrityError as exc:
        raise APIError("药品名称规格或条码已存在", code="conflict", status=409) from exc
    row = query_one(
        """
        SELECT id,name,specification,category,barcode,description,status,
               created_by,created_at,updated_at
        FROM medicine WHERE id=%s
        """,
        (medicine_id,),
    )
    return ok(row, "药品已更新")


@admin_bp.delete("/medicines/<int:medicine_id>")
@roles_required("admin")
def disable_medicine(medicine_id):
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE medicine SET status='inactive',updated_at=NOW() WHERE id=%s",
            (medicine_id,),
        )
        if not cursor.rowcount:
            cursor.execute("SELECT id FROM medicine WHERE id=%s", (medicine_id,))
            if not cursor.fetchone():
                raise APIError("药品不存在", code="not_found", status=404)
    return ok({"id": medicine_id, "status": "inactive"}, "药品已停用")


@admin_bp.get("/medicine-categories")
@roles_required("admin")
def admin_medicine_categories():
    rows = query_all(
        """
        SELECT category,COUNT(*) AS medicine_count,
               SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active_count
        FROM medicine
        WHERE category IS NOT NULL AND category<>''
        GROUP BY category
        ORDER BY category
        """
    )
    return ok(rows)


@admin_bp.get("/logs")
@roles_required("admin")
def admin_logs():
    page, page_size, offset = _pagination()
    user_id = int_value(request.args.get("userId"), field_name="userId", minimum=1)
    method = str(request.args.get("method") or "").strip().upper()
    search = str(request.args.get("search") or "").strip()
    where = ["1=1"]
    params = []
    if user_id:
        where.append("l.user_id=%s")
        params.append(user_id)
    if method:
        where.append("l.method=%s")
        params.append(method)
    if search:
        where.append("(l.path LIKE %s OR l.action LIKE %s OR l.detail LIKE %s)")
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])
    where_sql = " AND ".join(where)
    total = query_one(
        f"SELECT COUNT(*) AS total FROM operation_log l WHERE {where_sql}",
        tuple(params),
    )
    rows = query_all(
        f"""
        SELECT l.id,l.user_id,u.name AS user_name,u.role,l.action,l.method,
               l.path,l.target_type,l.target_id,l.detail,l.ip_address,l.created_at
        FROM operation_log l
        LEFT JOIN `user` u ON u.id=l.user_id
        WHERE {where_sql}
        ORDER BY l.created_at DESC,l.id DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params + [page_size, offset]),
    )
    return ok(
        {
            "items": rows,
            "page": page,
            "pageSize": page_size,
            "total": int((total or {}).get("total") or 0),
        }
    )
