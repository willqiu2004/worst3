from pathlib import Path

from flask import Blueprint, current_app, request, send_file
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
               p.credential_original_name,p.ocr_text,p.ocr_license_no,p.ocr_institution,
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


@admin_bp.get("/doctors/<int:user_id>/credential")
@roles_required("admin")
def doctor_credential_file(user_id):
    row = query_one("SELECT credential_file_path,credential_original_name FROM doctor_profile WHERE user_id=%s", (user_id,))
    if not row or not row.get("credential_file_path"):
        raise APIError("医生未上传资质文件", code="not_found", status=404)
    base = Path(current_app.config["DOCTOR_CREDENTIAL_UPLOAD_DIRECTORY"]).resolve()
    target = Path(row["credential_file_path"]).resolve()
    if target.parent != base or not target.is_file():
        raise APIError("资质文件不存在", code="not_found", status=404)
    return send_file(target, download_name=row.get("credential_original_name") or target.name)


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


@admin_bp.get("/medicines/scan")
@roles_required("admin")
def scan_medicine_code():
    """识别扫码值并优先匹配本地药品；外部追溯码只作为待核验原始值。"""
    code = str(request.args.get("code") or "").strip()
    if not code or len(code) > 255:
        raise APIError("扫码内容不能为空且不能超过 255 个字符")
    medicine = query_one(
        """
        SELECT id,name,specification,category,barcode,description,status
        FROM medicine WHERE barcode=%s LIMIT 1
        """,
        (code,),
    )
    code_type = "url" if code.lower().startswith(("http://", "https://")) else (
        "product_barcode" if code.isdigit() and len(code) in {8, 12, 13, 14} else "traceability_or_qr"
    )
    return ok({
        "code": code,
        "codeType": code_type,
        "matched": bool(medicine),
        "medicine": medicine,
        "officialAutoImportAvailable": False,
        "verificationNotice": (
            "已匹配本系统药品记录" if medicine else
            "未匹配本地药品。国家药监局公开库可核验批准信息，但全国药品追溯码通常不提供公开批量映射；请核对药盒名称、批准文号、生产企业和规格后再录入。"
        ),
    })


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
    barcode = text_value(payload, "barcode", max_length=255) or None
    description = text_value(payload, "description", max_length=500) or None
    try:
        with db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO medicine(
                    name,specification,category,barcode,description,status,
                    created_by,created_at,updated_at
                ) VALUES(%s,%s,%s,%s,%s,'active',%s,NOW(),NOW())
                """,
                (name, specification, category, barcode, description, current_user()["id"]),
            )
            medicine_id = cursor.lastrowid
    except IntegrityError as exc:
        raise APIError("同名药品的相同规格或条码已存在", code="conflict", status=409) from exc
    return ok(
        {"id": medicine_id, "name": name, "specification": specification,
         "category": category, "barcode": barcode, "description": description,
         "status": "active"},
        "药品规格已创建", status=201,
    )


@admin_bp.post("/medicine-varieties")
@roles_required("admin")
def create_medicine_variety():
    """一次创建同一种药品的多个规格，名称和分类作为品种级公共信息。"""
    payload = json_body()
    name = text_value(payload, "name", required=True, max_length=100)
    category = text_value(payload, "category", required=True, max_length=80)
    variants = value(payload, "variants", "specifications")
    if not isinstance(variants, list) or not variants:
        raise APIError("请至少填写一个药品规格")
    if len(variants) > 30:
        raise APIError("一次最多录入 30 个规格")
    normalized = []
    seen_specs = set()
    seen_barcodes = set()
    for index, item in enumerate(variants, start=1):
        if not isinstance(item, dict):
            raise APIError(f"第 {index} 个规格格式错误")
        specification = text_value(item, "specification", required=True, max_length=100)
        barcode = text_value(item, "barcode", max_length=255) or None
        description = text_value(item, "description", max_length=500) or None
        spec_key = specification.casefold()
        if spec_key in seen_specs:
            raise APIError(f"规格“{specification}”重复")
        if barcode and barcode in seen_barcodes:
            raise APIError(f"条码“{barcode}”重复")
        seen_specs.add(spec_key)
        if barcode:
            seen_barcodes.add(barcode)
        normalized.append((specification, barcode, description))
    try:
        with db_cursor(commit=True) as cursor:
            cursor.executemany(
                """
                INSERT INTO medicine(
                    name,specification,category,barcode,description,status,
                    created_by,created_at,updated_at
                ) VALUES(%s,%s,%s,%s,%s,'active',%s,NOW(),NOW())
                """,
                [
                    (name, specification, category, barcode, description, current_user()["id"])
                    for specification, barcode, description in normalized
                ],
            )
    except IntegrityError as exc:
        raise APIError("同名药品的相同规格或条码已存在", code="conflict", status=409) from exc
    return ok(
        {"name": name, "category": category, "variantCount": len(normalized)},
        f"已录入 {len(normalized)} 个药品规格",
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
        "barcode": ("barcode", 255),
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
def delete_medicine(medicine_id):
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "SELECT name,specification,category FROM medicine WHERE id=%s",
            (medicine_id,),
        )
        medicine = cursor.fetchone()
        if not medicine:
            raise APIError("药品不存在", code="not_found", status=404)
        # 同服禁忌规则随外键级联删除；用药计划、知识文档保留名称快照。
        cursor.execute("DELETE FROM medicine WHERE id=%s", (medicine_id,))
    return ok(
        {
            "id": medicine_id,
            "name": medicine["name"],
            "specification": medicine["specification"],
            "category": medicine["category"],
        },
        f"药品“{medicine['name']}”已删除",
    )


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


@admin_bp.get("/medicine-interactions")
@roles_required("admin")
def medicine_interactions():
    return ok(query_all("""
        SELECT i.id,i.medicine_a_id,i.medicine_b_id,i.severity,i.description,
               i.created_at,i.updated_at,
               a.name AS medicine_a_name,a.specification AS medicine_a_specification,
               b.name AS medicine_b_name,b.specification AS medicine_b_specification
        FROM medicine_interaction i
        JOIN medicine a ON a.id=i.medicine_a_id
        JOIN medicine b ON b.id=i.medicine_b_id
        ORDER BY FIELD(i.severity,'contraindicated','caution'),a.name,b.name
    """))


@admin_bp.post("/medicine-interactions")
@roles_required("admin")
def create_medicine_interaction():
    payload = json_body()
    first = int_value(value(payload, "medicineAId", "medicine_a_id"), field_name="medicineAId", minimum=1, required=True)
    second = int_value(value(payload, "medicineBId", "medicine_b_id"), field_name="medicineBId", minimum=1, required=True)
    if first == second:
        raise APIError("不能把同一个药品设置为自身禁忌")
    medicine_a_id, medicine_b_id = sorted((first, second))
    severity = text_value(payload, "severity", required=True, max_length=20)
    if severity not in {"contraindicated", "caution"}:
        raise APIError("severity 只能是 contraindicated 或 caution")
    description = text_value(payload, "description", required=True, max_length=500)
    try:
        with db_cursor(commit=True) as cursor:
            cursor.execute("SELECT COUNT(*) AS total FROM medicine WHERE id IN (%s,%s)", (medicine_a_id, medicine_b_id))
            if int(cursor.fetchone()["total"]) != 2:
                raise APIError("所选药品不存在", code="not_found", status=404)
            cursor.execute("""
                INSERT INTO medicine_interaction(medicine_a_id,medicine_b_id,severity,description,created_by,created_at,updated_at)
                VALUES(%s,%s,%s,%s,%s,NOW(),NOW())
            """, (medicine_a_id, medicine_b_id, severity, description, current_user()["id"]))
            interaction_id = cursor.lastrowid
    except IntegrityError as exc:
        raise APIError("这两个药品的同服规则已经存在", code="conflict", status=409) from exc
    return ok({"id": interaction_id}, "同服规则已新增", status=201)


@admin_bp.patch("/medicine-interactions/<int:interaction_id>")
@roles_required("admin")
def update_medicine_interaction(interaction_id):
    payload = json_body()
    severity = text_value(payload, "severity", required=True, max_length=20)
    description = text_value(payload, "description", required=True, max_length=500)
    if severity not in {"contraindicated", "caution"}:
        raise APIError("同服风险等级错误")
    with db_cursor(commit=True) as cursor:
        cursor.execute("UPDATE medicine_interaction SET severity=%s,description=%s,updated_at=NOW() WHERE id=%s", (severity, description, interaction_id))
        if not cursor.rowcount:
            raise APIError("同服规则不存在", code="not_found", status=404)
    return ok({"id": interaction_id}, "同服规则已更新")


@admin_bp.delete("/medicine-interactions/<int:interaction_id>")
@roles_required("admin")
def delete_medicine_interaction(interaction_id):
    with db_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM medicine_interaction WHERE id=%s", (interaction_id,))
        if not cursor.rowcount:
            raise APIError("同服规则不存在", code="not_found", status=404)
    return ok({"id": interaction_id}, "同服规则已删除")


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
        where.append("(l.action LIKE %s OR l.detail LIKE %s OR u.name LIKE %s)")
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])
    where_sql = " AND ".join(where)
    total = query_one(
        f"""SELECT COUNT(*) AS total FROM operation_log l
            LEFT JOIN `user` u ON u.id=l.user_id WHERE {where_sql}""",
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
