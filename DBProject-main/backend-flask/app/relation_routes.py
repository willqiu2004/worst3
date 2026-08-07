from flask import Blueprint, request

from .authz import current_user, roles_required
from .db import db_cursor, query_all, query_one
from .utils import APIError, int_value, json_body, ok, text_value, value


relation_bp = Blueprint("relations", __name__, url_prefix="/api")


def _approved_doctor(user_id, cursor=None):
    sql = """
        SELECT u.id,u.phone,u.name,p.audit_status
        FROM `user` u
        JOIN doctor_profile p ON p.user_id=u.id
        WHERE u.id=%s AND u.role='doctor' AND u.status='active'
    """
    if cursor:
        cursor.execute(sql, (user_id,))
        row = cursor.fetchone()
    else:
        row = query_one(sql, (user_id,))
    return row if row and row.get("audit_status") == "approved" else None


def _notify(
    cursor,
    *,
    user_id,
    sender_id,
    notification_type,
    title,
    content,
    priority="normal",
    related_type=None,
    related_id=None,
):
    cursor.execute(
        """
        INSERT INTO notification(
            user_id,sender_id,type,title,content,priority,status,
            related_type,related_id,created_at,read_at
        )
        VALUES(%s,%s,%s,%s,%s,%s,'unread',%s,%s,NOW(),NULL)
        """,
        (
            user_id,
            sender_id,
            notification_type,
            title,
            content,
            priority,
            related_type,
            related_id,
        ),
    )


@relation_bp.post("/family/requests")
@roles_required("child")
def create_family_request():
    payload = json_body()
    elder_phone = text_value(
        payload,
        "elderPhone",
        "elder_phone",
        required=True,
        max_length=20,
    )
    child = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,name,phone FROM `user`
            WHERE phone=%s AND role='elder' AND status='active'
            """,
            (elder_phone,),
        )
        elder = cursor.fetchone()
        if not elder:
            raise APIError("未找到该老人账号", code="not_found", status=404)
        cursor.execute(
            """
            SELECT id,status FROM family_relation
            WHERE elder_id=%s AND child_id=%s
            FOR UPDATE
            """,
            (elder["id"], child["id"]),
        )
        existing = cursor.fetchone()
        if existing and existing.get("status") == "accepted":
            raise APIError("已与该老人建立绑定", code="conflict", status=409)
        if existing and existing.get("status") == "pending":
            raise APIError("绑定申请正在等待处理", code="conflict", status=409)
        if existing:
            relation_id = existing["id"]
            cursor.execute(
                """
                UPDATE family_relation
                SET status='pending',created_at=NOW(),responded_at=NULL
                WHERE id=%s
                """,
                (relation_id,),
            )
        else:
            cursor.execute(
                """
                INSERT INTO family_relation(
                    elder_id,child_id,status,created_at,responded_at
                )
                VALUES(%s,%s,'pending',NOW(),NULL)
                """,
                (elder["id"], child["id"]),
            )
            relation_id = cursor.lastrowid
        _notify(
            cursor,
            user_id=elder["id"],
            sender_id=child["id"],
            notification_type="binding",
            title="家庭绑定申请",
            content=f"{child.get('name') or child.get('phone')} 申请成为您的看护人",
            priority="high",
            related_type="family_relation",
            related_id=relation_id,
        )
    return ok(
        {"relationId": relation_id, "status": "pending", "elder": elder},
        "绑定申请已发送",
        status=201,
    )


@relation_bp.get("/family/relations")
@roles_required("elder", "child")
def family_relations():
    user = current_user()
    if user.get("role") == "elder":
        where = "r.elder_id=%s"
    else:
        where = "r.child_id=%s"
    rows = query_all(
        f"""
        SELECT r.id,r.elder_id,r.child_id,r.status,r.created_at,r.responded_at,
               e.name AS elder_name,e.phone AS elder_phone,e.status AS elder_status,
               c.name AS child_name,c.phone AS child_phone,c.status AS child_status
        FROM family_relation r
        JOIN `user` e ON e.id=r.elder_id
        JOIN `user` c ON c.id=r.child_id
        WHERE {where}
        ORDER BY FIELD(r.status,'pending','accepted','rejected','cancelled'),r.id DESC
        """,
        (user["id"],),
    )
    return ok(rows)


@relation_bp.post("/family/relations/<int:relation_id>/respond")
@roles_required("elder")
def respond_family_relation(relation_id):
    payload = json_body()
    action = text_value(payload, "action", required=True, max_length=20)
    if action not in {"accept", "reject"}:
        raise APIError("action 只能是 accept 或 reject")
    new_status = "accepted" if action == "accept" else "rejected"
    elder = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT r.id,r.child_id,r.status,c.name,c.phone
            FROM family_relation r
            JOIN `user` c ON c.id=r.child_id
            WHERE r.id=%s AND r.elder_id=%s
            FOR UPDATE
            """,
            (relation_id, elder["id"]),
        )
        relation = cursor.fetchone()
        if not relation:
            raise APIError("绑定申请不存在", code="not_found", status=404)
        if relation.get("status") != "pending":
            raise APIError("该申请已处理", code="conflict", status=409)
        cursor.execute(
            """
            UPDATE family_relation
            SET status=%s,responded_at=NOW()
            WHERE id=%s
            """,
            (new_status, relation_id),
        )
        _notify(
            cursor,
            user_id=relation["child_id"],
            sender_id=elder["id"],
            notification_type="binding",
            title="家庭绑定结果",
            content=f"{elder.get('name') or elder.get('phone')} 已{('同意' if action == 'accept' else '拒绝')}您的绑定申请",
            related_type="family_relation",
            related_id=relation_id,
        )
    return ok({"relationId": relation_id, "status": new_status}, "申请已处理")


@relation_bp.post("/family/relations/<int:relation_id>/cancel")
@roles_required("elder", "child")
def cancel_family_relation(relation_id):
    user = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,elder_id,child_id,status
            FROM family_relation
            WHERE id=%s
            FOR UPDATE
            """,
            (relation_id,),
        )
        relation = cursor.fetchone()
        if not relation:
            raise APIError("绑定关系不存在", code="not_found", status=404)
        if user["id"] not in {relation["elder_id"], relation["child_id"]}:
            raise APIError("无权解除该关系", code="forbidden", status=403)
        if relation.get("status") == "cancelled":
            raise APIError("该关系已经解除", code="conflict", status=409)
        cursor.execute(
            """
            UPDATE family_relation
            SET status='cancelled',responded_at=NOW()
            WHERE id=%s
            """,
            (relation_id,),
        )
        counterpart = (
            relation["child_id"]
            if user["id"] == relation["elder_id"]
            else relation["elder_id"]
        )
        _notify(
            cursor,
            user_id=counterpart,
            sender_id=user["id"],
            notification_type="binding",
            title="家庭绑定已解除",
            content=f"{user.get('name') or user.get('phone')} 解除了家庭绑定关系",
            related_type="family_relation",
            related_id=relation_id,
        )
    return ok({"relationId": relation_id, "status": "cancelled"}, "绑定已解除")


@relation_bp.post("/doctor-relations")
@roles_required("elder", "doctor")
def create_doctor_relation():
    payload = json_body()
    user = current_user()
    if user.get("role") == "doctor":
        if not _approved_doctor(user["id"]):
            raise APIError("医生认证尚未通过", code="forbidden", status=403)
        counterpart_phone = text_value(
            payload,
            "elderPhone",
            "elder_phone",
            required=True,
            max_length=20,
        )
        target_role = "elder"
    else:
        counterpart_phone = text_value(
            payload,
            "doctorPhone",
            "doctor_phone",
            required=True,
            max_length=20,
        )
        target_role = "doctor"

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,name,phone,role FROM `user`
            WHERE phone=%s AND role=%s AND status='active'
            """,
            (counterpart_phone, target_role),
        )
        counterpart = cursor.fetchone()
        if not counterpart:
            raise APIError("未找到目标账号", code="not_found", status=404)
        if target_role == "doctor" and not _approved_doctor(counterpart["id"], cursor):
            raise APIError("目标医生尚未通过认证", code="forbidden", status=403)
        doctor_id = user["id"] if user.get("role") == "doctor" else counterpart["id"]
        elder_id = user["id"] if user.get("role") == "elder" else counterpart["id"]
        doctor_confirmed = 1 if user.get("role") == "doctor" else 0
        elder_confirmed = 1 if user.get("role") == "elder" else 0
        cursor.execute(
            """
            SELECT id,status FROM doctor_patient_relation
            WHERE doctor_id=%s AND elder_id=%s
            FOR UPDATE
            """,
            (doctor_id, elder_id),
        )
        existing = cursor.fetchone()
        if existing and existing.get("status") == "accepted":
            raise APIError("医患关系已经建立", code="conflict", status=409)
        if existing and existing.get("status") == "pending":
            raise APIError("绑定申请正在等待确认", code="conflict", status=409)
        if existing:
            relation_id = existing["id"]
            cursor.execute(
                """
                UPDATE doctor_patient_relation
                SET doctor_confirmed=%s,elder_confirmed=%s,status='pending',
                    created_at=NOW(),updated_at=NOW()
                WHERE id=%s
                """,
                (doctor_confirmed, elder_confirmed, relation_id),
            )
        else:
            cursor.execute(
                """
                INSERT INTO doctor_patient_relation(
                    doctor_id,elder_id,doctor_confirmed,elder_confirmed,
                    status,created_at,updated_at
                )
                VALUES(%s,%s,%s,%s,'pending',NOW(),NOW())
                """,
                (doctor_id, elder_id, doctor_confirmed, elder_confirmed),
            )
            relation_id = cursor.lastrowid
        _notify(
            cursor,
            user_id=counterpart["id"],
            sender_id=user["id"],
            notification_type="binding",
            title="医患绑定申请",
            content=f"{user.get('name') or user.get('phone')} 邀请您确认医患绑定",
            priority="high",
            related_type="doctor_patient_relation",
            related_id=relation_id,
        )
    return ok(
        {"relationId": relation_id, "status": "pending"},
        "绑定申请已发送",
        status=201,
    )


@relation_bp.get("/doctor-relations")
@roles_required("elder", "doctor")
def doctor_relations():
    user = current_user()
    if user.get("role") == "doctor":
        if not _approved_doctor(user["id"]):
            raise APIError("医生认证尚未通过", code="forbidden", status=403)
        where = "r.doctor_id=%s"
    else:
        where = "r.elder_id=%s"
    rows = query_all(
        f"""
        SELECT r.id,r.doctor_id,r.elder_id,r.doctor_confirmed,
               r.elder_confirmed,r.status,r.created_at,r.updated_at,
               d.name AS doctor_name,d.phone AS doctor_phone,
               e.name AS elder_name,e.phone AS elder_phone,
               p.institution,p.specialty,p.audit_status
        FROM doctor_patient_relation r
        JOIN `user` d ON d.id=r.doctor_id
        JOIN `user` e ON e.id=r.elder_id
        JOIN doctor_profile p ON p.user_id=r.doctor_id
        WHERE {where}
        ORDER BY FIELD(r.status,'pending','accepted','rejected','cancelled'),r.id DESC
        """,
        (user["id"],),
    )
    return ok(rows)


def _doctor_relation_action(relation_id, action):
    user = current_user()
    if user.get("role") == "doctor" and not _approved_doctor(user["id"]):
        raise APIError("医生认证尚未通过", code="forbidden", status=403)
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,doctor_id,elder_id,doctor_confirmed,elder_confirmed,status
            FROM doctor_patient_relation
            WHERE id=%s
            FOR UPDATE
            """,
            (relation_id,),
        )
        relation = cursor.fetchone()
        if not relation:
            raise APIError("医患关系不存在", code="not_found", status=404)
        if user["id"] not in {relation["doctor_id"], relation["elder_id"]}:
            raise APIError("无权处理该关系", code="forbidden", status=403)
        if action == "confirm":
            if relation.get("status") != "pending":
                raise APIError("该申请已处理", code="conflict", status=409)
            doctor_confirmed = bool(relation["doctor_confirmed"])
            elder_confirmed = bool(relation["elder_confirmed"])
            if user["id"] == relation["doctor_id"]:
                doctor_confirmed = True
            else:
                elder_confirmed = True
            new_status = "accepted" if doctor_confirmed and elder_confirmed else "pending"
            cursor.execute(
                """
                UPDATE doctor_patient_relation
                SET doctor_confirmed=%s,elder_confirmed=%s,status=%s,updated_at=NOW()
                WHERE id=%s
                """,
                (
                    int(doctor_confirmed),
                    int(elder_confirmed),
                    new_status,
                    relation_id,
                ),
            )
        elif action == "reject":
            if relation.get("status") != "pending":
                raise APIError("只有待确认关系可拒绝", code="conflict", status=409)
            new_status = "rejected"
            cursor.execute(
                """
                UPDATE doctor_patient_relation
                SET status='rejected',updated_at=NOW()
                WHERE id=%s
                """,
                (relation_id,),
            )
        else:
            if relation.get("status") == "cancelled":
                raise APIError("该关系已经解除", code="conflict", status=409)
            new_status = "cancelled"
            cursor.execute(
                """
                UPDATE doctor_patient_relation
                SET status='cancelled',updated_at=NOW()
                WHERE id=%s
                """,
                (relation_id,),
            )
        counterpart = (
            relation["elder_id"]
            if user["id"] == relation["doctor_id"]
            else relation["doctor_id"]
        )
        action_text = {
            "confirm": "确认",
            "reject": "拒绝",
            "cancel": "解除",
        }[action]
        _notify(
            cursor,
            user_id=counterpart,
            sender_id=user["id"],
            notification_type="binding",
            title="医患绑定更新",
            content=f"{user.get('name') or user.get('phone')} 已{action_text}医患绑定",
            related_type="doctor_patient_relation",
            related_id=relation_id,
        )
    return ok({"relationId": relation_id, "status": new_status}, "关系状态已更新")


@relation_bp.post("/doctor-relations/<int:relation_id>/confirm")
@roles_required("elder", "doctor")
def confirm_doctor_relation(relation_id):
    return _doctor_relation_action(relation_id, "confirm")


@relation_bp.post("/doctor-relations/<int:relation_id>/reject")
@roles_required("elder", "doctor")
def reject_doctor_relation(relation_id):
    return _doctor_relation_action(relation_id, "reject")


@relation_bp.post("/doctor-relations/<int:relation_id>/cancel")
@roles_required("elder", "doctor")
def cancel_doctor_relation(relation_id):
    return _doctor_relation_action(relation_id, "cancel")


@relation_bp.get("/notifications")
def notifications():
    user = current_user()
    unread = str(request.args.get("unread") or "").lower()
    limit = int_value(
        request.args.get("limit") or 50,
        field_name="limit",
        minimum=1,
        maximum=200,
        required=True,
    )
    sql = """
        SELECT n.id,n.user_id,n.sender_id,n.type,n.title,n.content,n.priority,
               n.status,n.related_type,n.related_id,n.created_at,n.read_at,
               s.name AS sender_name
        FROM notification n
        LEFT JOIN `user` s ON s.id=n.sender_id
        WHERE n.user_id=%s
    """
    params = [user["id"]]
    if unread in {"1", "true", "yes"}:
        sql += " AND n.status='unread'"
    sql += " ORDER BY FIELD(n.priority,'urgent','high','normal','low'),n.created_at DESC,n.id DESC LIMIT %s"
    params.append(limit)
    return ok(query_all(sql, tuple(params)))


@relation_bp.post("/notifications/<int:notification_id>/read")
def read_notification(notification_id):
    user = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE notification
            SET status='read',read_at=COALESCE(read_at,NOW())
            WHERE id=%s AND user_id=%s
            """,
            (notification_id, user["id"]),
        )
        if not cursor.rowcount:
            cursor.execute(
                "SELECT id FROM notification WHERE id=%s AND user_id=%s",
                (notification_id, user["id"]),
            )
            if not cursor.fetchone():
                raise APIError("通知不存在", code="not_found", status=404)
    return ok({"notificationId": notification_id, "status": "read"}, "通知已读")


@relation_bp.post("/care")
@roles_required("child")
def send_care():
    payload = json_body()
    elder_id = int_value(
        value(payload, "elderId", "elder_id"),
        field_name="elderId",
        minimum=1,
        required=True,
    )
    content = text_value(payload, "content", required=True, max_length=500)
    child = current_user()
    relation = query_one(
        """
        SELECT r.id,e.name,e.status AS elder_status
        FROM family_relation r
        JOIN `user` e ON e.id=r.elder_id
        WHERE r.child_id=%s AND r.elder_id=%s AND r.status='accepted'
        """,
        (child["id"], elder_id),
    )
    if not relation or relation.get("elder_status") != "active":
        raise APIError("尚未与该老人建立有效绑定", code="forbidden", status=403)
    with db_cursor(commit=True) as cursor:
        _notify(
            cursor,
            user_id=elder_id,
            sender_id=child["id"],
            notification_type="care",
            title="家人关怀",
            content=content,
            priority="normal",
            related_type="family_relation",
            related_id=relation["id"],
        )
        notification_id = cursor.lastrowid
    return ok(
        {"notificationId": notification_id, "elderId": elder_id},
        "关怀提醒已发送",
        status=201,
    )
