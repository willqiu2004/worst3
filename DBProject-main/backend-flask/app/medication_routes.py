from datetime import date, datetime

from flask import Blueprint, current_app, request
from pymysql.err import IntegrityError

from .authz import current_user, roles_required
from .db import db_cursor, query_all, query_one
from .services import (
    dashboard_data,
    expire_tasks,
    generate_tasks,
    get_plan,
    list_plans,
    list_tasks,
    period_range,
    require_plan_manager,
    resolve_elder_id,
    summary_for_range,
)
from .utils import (
    APIError,
    int_value,
    json_body,
    local_now,
    local_today,
    ok,
    parse_date,
    parse_month,
    parse_take_time,
    text_value,
    value,
)


medicine_bp = Blueprint("medicine", __name__, url_prefix="/api")

PLAN_STATUSES = {"active", "inactive", "archived"}
MEAL_TIMINGS = {"before", "after"}


def _normalize_times(raw_times, *, required=False):
    if raw_times is None:
        if required:
            raise APIError("times 至少需要一个服药时间")
        return None
    if not isinstance(raw_times, list) or not raw_times:
        raise APIError("times 必须是非空数组")
    max_times = current_app.config["MAX_TIMES_PER_PLAN"]
    if len(raw_times) > max_times:
        raise APIError(f"每个计划最多设置 {max_times} 个服药时间")
    result = []
    seen = set()
    for item in raw_times:
        raw = (
            value(item, "takeTime", "take_time")
            if isinstance(item, dict)
            else item
        )
        parsed = parse_take_time(raw)
        text = parsed.strftime("%H:%M:%S")
        if text not in seen:
            result.append(parsed)
            seen.add(text)
    return result


def _medicine_snapshot(cursor, medicine_id):
    if medicine_id is None:
        return None
    cursor.execute(
        """
        SELECT id,name,specification,category,barcode,status
        FROM medicine
        WHERE id=%s
        """,
        (medicine_id,),
    )
    row = cursor.fetchone()
    if not row or row.get("status") != "active":
        raise APIError("所选基础药品不存在或已停用", code="not_found", status=404)
    return row


def _plan_values(payload, *, current=None, cursor):
    creating = current is None
    medicine_key_present = "medicineId" in payload or "medicine_id" in payload
    medicine_id = (
        int_value(
            value(payload, "medicineId", "medicine_id"),
            field_name="medicineId",
            minimum=1,
        )
        if medicine_key_present
        else (current.get("medicine_id") if current else None)
    )
    current_medicine_id = current.get("medicine_id") if current else None
    medicine = (
        _medicine_snapshot(cursor, medicine_id)
        if medicine_id is not None
        and (creating or medicine_id != current_medicine_id)
        else None
    )

    def present(camel, snake=None):
        return camel in payload or (snake is not None and snake in payload)

    medicine_name = (
        text_value(
            payload,
            "medicineName",
            "medicine_name",
            required=creating and medicine is None,
            max_length=100,
        )
        if present("medicineName", "medicine_name")
        else (current.get("medicine_name") if current else "")
    )
    specification = (
        text_value(
            payload,
            "specification",
            required=creating and medicine is None,
            max_length=100,
        )
        if present("specification")
        else (current.get("specification") if current else "")
    )
    if medicine:
        if not present("medicineName", "medicine_name") or not medicine_name:
            medicine_name = medicine["name"]
        if not present("specification") or not specification:
            specification = medicine["specification"]
    if not medicine_name:
        raise APIError("medicineName 不能为空")
    if not specification:
        raise APIError("specification 不能为空")

    dose = (
        text_value(payload, "dose", required=creating, max_length=50)
        if present("dose")
        else (current.get("dose") if current else "")
    )
    meal_timing = (
        text_value(
            payload,
            "mealTiming",
            "meal_timing",
            required=creating,
            max_length=20,
        )
        if present("mealTiming", "meal_timing")
        else (current.get("meal_timing") if current else "")
    )
    if not dose:
        raise APIError("dose 不能为空")
    if meal_timing not in MEAL_TIMINGS:
        raise APIError("mealTiming 只能是 before 或 after")

    start_date = (
        parse_date(
            value(payload, "startDate", "start_date"),
            field_name="startDate",
            required=creating,
        )
        if present("startDate", "start_date")
        else (current.get("start_date") if current else None)
    )
    end_date = (
        parse_date(
            value(payload, "endDate", "end_date"),
            field_name="endDate",
            required=creating,
        )
        if present("endDate", "end_date")
        else (current.get("end_date") if current else None)
    )
    expiry_date = (
        parse_date(
            value(payload, "expiryDate", "expiry_date"),
            field_name="expiryDate",
            required=creating,
        )
        if present("expiryDate", "expiry_date")
        else (current.get("expiry_date") if current else None)
    )
    if start_date > end_date:
        raise APIError("startDate 不能晚于 endDate")
    if expiry_date is None:
        raise APIError("expiryDate 不能为空")
    if expiry_date < start_date:
        raise APIError("expiryDate 不能早于 startDate")
    return {
        "medicine_id": medicine_id,
        "medicine_name": medicine_name,
        "specification": specification,
        "dose": dose,
        "meal_timing": meal_timing,
        "start_date": start_date,
        "end_date": end_date,
        "expiry_date": expiry_date,
    }


def _reject_contraindicated_plan(cursor, elder_id, fields, exclude_plan_id=None):
    if not fields.get("medicine_id"):
        return
    sql = """
        SELECT p.id,p.medicine_name,p.specification,i.description
        FROM medication_plan p
        JOIN medicine_interaction i
          ON (i.medicine_a_id=LEAST(p.medicine_id,%s)
          AND i.medicine_b_id=GREATEST(p.medicine_id,%s))
        WHERE p.elder_id=%s AND p.status='active'
          AND i.severity='contraindicated'
          AND p.start_date<=%s AND p.end_date>=%s
    """
    params = [fields["medicine_id"], fields["medicine_id"], elder_id, fields["end_date"], fields["start_date"]]
    if exclude_plan_id:
        sql += " AND p.id<>%s"
        params.append(exclude_plan_id)
    conflict = query_one(sql, tuple(params))
    if conflict:
        raise APIError(
            f"禁止与“{conflict['medicine_name']}（{conflict['specification']}）”同期服用：{conflict['description']}",
            code="medicine_contraindication",
            status=409,
        )


def _plan_for_access(plan_id, *, manage=False):
    plan = get_plan(int_value(plan_id, field_name="planId", minimum=1, required=True))
    if manage:
        require_plan_manager(plan["elder_id"])
    else:
        resolve_elder_id(plan["elder_id"])
        if current_user().get("role") == "doctor":
            today = local_today()
            if (
                plan.get("status") != "active"
                or not (plan["start_date"] <= today <= plan["end_date"])
                or plan["expiry_date"] < today
            ):
                raise APIError(
                    "医生只能查看当前有效计划",
                    code="forbidden",
                    status=403,
                )
    return plan


def _lock_plan_for_manage(cursor, plan_id, *, allow_archived=False):
    cursor.execute(
        """
        SELECT id,elder_id,created_by,medicine_id,medicine_name,specification,
               dose,meal_timing,start_date,end_date,expiry_date,status,
               created_at,updated_at
        FROM medication_plan
        WHERE id=%s
        FOR UPDATE
        """,
        (plan_id,),
    )
    plan = cursor.fetchone()
    if not plan:
        raise APIError("用药计划不存在", code="not_found", status=404)
    require_plan_manager(plan["elder_id"])
    if plan.get("status") == "archived" and not allow_archived:
        raise APIError("已归档计划不能修改", code="conflict", status=409)
    return plan


def _replace_times(cursor, plan_id, times):
    cursor.execute(
        "SELECT id,take_time,status FROM medication_time WHERE plan_id=%s FOR UPDATE",
        (plan_id,),
    )
    existing = cursor.fetchall()
    by_text = {}
    for row in existing:
        raw = row["take_time"]
        if hasattr(raw, "total_seconds"):
            seconds = int(raw.total_seconds())
            text = f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
        else:
            text = str(raw)
        by_text[text] = row
    target_texts = {item.strftime("%H:%M:%S") for item in times}

    for text, row in by_text.items():
        if text in target_texts:
            if row.get("status") != "active":
                cursor.execute(
                    "UPDATE medication_time SET status='active' WHERE id=%s",
                    (row["id"],),
                )
            continue
        cursor.execute(
            "SELECT COUNT(*) AS total FROM medication_task WHERE time_id=%s",
            (row["id"],),
        )
        has_tasks = int((cursor.fetchone() or {}).get("total") or 0) > 0
        if has_tasks:
            cursor.execute(
                """
                UPDATE medication_task
                SET status='cancelled',updated_at=NOW()
                WHERE time_id=%s AND status='pending' AND scheduled_at>=NOW()
                """,
                (row["id"],),
            )
            cursor.execute(
                "UPDATE medication_time SET status='inactive' WHERE id=%s",
                (row["id"],),
            )
        else:
            cursor.execute("DELETE FROM medication_time WHERE id=%s", (row["id"],))

    for take_time in times:
        text = take_time.strftime("%H:%M:%S")
        if text not in by_text:
            cursor.execute(
                """
                INSERT INTO medication_time(plan_id,take_time,status,created_at)
                VALUES(%s,%s,'active',NOW())
                """,
                (plan_id, take_time),
            )


@medicine_bp.get("/medicines")
def medicines():
    search = str(request.args.get("search") or "").strip()
    category = str(request.args.get("category") or "").strip()
    sql = """
        SELECT id,name,specification,category,barcode,description,status,
               created_at,updated_at
        FROM medicine
        WHERE status='active'
    """
    params = []
    if search:
        sql += " AND (name LIKE %s OR specification LIKE %s OR barcode LIKE %s)"
        wildcard = f"%{search}%"
        params.extend([wildcard, wildcard, wildcard])
    if category:
        sql += " AND category=%s"
        params.append(category)
    sql += " ORDER BY category,name,specification,id"
    return ok(query_all(sql, tuple(params)))


@medicine_bp.get("/medicines/categories")
def medicine_categories():
    rows = query_all(
        """
        SELECT DISTINCT category
        FROM medicine
        WHERE status='active' AND category IS NOT NULL AND category<>''
        ORDER BY category
        """
    )
    return ok([row["category"] for row in rows])


@medicine_bp.get("/plans")
@roles_required("elder", "child", "doctor")
def plans():
    elder_id = resolve_elder_id(request.args.get("elderId"))
    status = str(request.args.get("status") or "").strip() or None
    if status and status not in PLAN_STATUSES:
        raise APIError("status 参数错误")
    if current_user().get("role") == "doctor":
        status = "active"
    rows = list_plans(elder_id, status=status)
    if current_user().get("role") == "doctor":
        today = local_today()
        rows = [
            row
            for row in rows
            if row["start_date"] <= today <= row["end_date"]
            and row["expiry_date"] >= today
        ]
    return ok(rows)


@medicine_bp.post("/plans")
@roles_required("elder", "child")
def create_plan():
    payload = json_body()
    elder_id = require_plan_manager(value(payload, "elderId", "elder_id"))
    times = _normalize_times(value(payload, "times"), required=True)
    with db_cursor(commit=True) as cursor:
        fields = _plan_values(payload, cursor=cursor)
        _reject_contraindicated_plan(cursor, elder_id, fields)
        cursor.execute(
            """
            INSERT INTO medication_plan(
                elder_id,created_by,medicine_id,medicine_name,specification,
                dose,meal_timing,start_date,end_date,expiry_date,status,
                created_at,updated_at
            )
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'active',NOW(),NOW())
            """,
            (
                elder_id,
                current_user()["id"],
                fields["medicine_id"],
                fields["medicine_name"],
                fields["specification"],
                fields["dose"],
                fields["meal_timing"],
                fields["start_date"],
                fields["end_date"],
                fields["expiry_date"],
            ),
        )
        plan_id = cursor.lastrowid
        for take_time in times:
            cursor.execute(
                """
                INSERT INTO medication_time(plan_id,take_time,status,created_at)
                VALUES(%s,%s,'active',NOW())
                """,
                (plan_id, take_time),
            )
    return ok(get_plan(plan_id), "用药计划已创建", status=201)


@medicine_bp.get("/plans/<int:plan_id>")
@roles_required("elder", "child", "doctor")
def plan_detail(plan_id):
    return ok(_plan_for_access(plan_id))


@medicine_bp.patch("/plans/<int:plan_id>")
@roles_required("elder", "child")
def update_plan(plan_id):
    payload = json_body()
    times = _normalize_times(value(payload, "times")) if "times" in payload else None
    with db_cursor(commit=True) as cursor:
        current = _lock_plan_for_manage(cursor, plan_id)
        fields = _plan_values(payload, current=current, cursor=cursor)
        _reject_contraindicated_plan(cursor, current["elder_id"], fields, plan_id)
        cursor.execute(
            """
            UPDATE medication_plan
            SET medicine_id=%s,medicine_name=%s,specification=%s,dose=%s,
                meal_timing=%s,start_date=%s,end_date=%s,expiry_date=%s,
                updated_at=NOW()
            WHERE id=%s
            """,
            (
                fields["medicine_id"],
                fields["medicine_name"],
                fields["specification"],
                fields["dose"],
                fields["meal_timing"],
                fields["start_date"],
                fields["end_date"],
                fields["expiry_date"],
                plan_id,
            ),
        )
        cursor.execute(
            """
            UPDATE medication_task
            SET status='cancelled',updated_at=NOW()
            WHERE plan_id=%s AND status='pending' AND scheduled_at>=NOW()
              AND DATE(scheduled_at) NOT BETWEEN %s AND %s
            """,
            (plan_id, fields["start_date"], fields["end_date"]),
        )
        cursor.execute(
            """
            UPDATE medication_task t
            JOIN medication_plan p ON p.id=t.plan_id
            LEFT JOIN medicine m ON m.id=p.medicine_id
            SET t.medicine_id=p.medicine_id,t.medicine_name=%s,
                t.specification=%s,t.dose=%s,t.meal_timing=%s,
                t.category=m.category,t.barcode=m.barcode,t.updated_at=NOW()
            WHERE t.plan_id=%s AND t.status='pending' AND t.scheduled_at>=NOW()
            """,
            (
                fields["medicine_name"],
                fields["specification"],
                fields["dose"],
                fields["meal_timing"],
                plan_id,
            ),
        )
        cursor.execute(
            """
            UPDATE medication_task
            SET status='cancelled',updated_at=NOW()
            WHERE plan_id=%s AND status='pending'
              AND DATE(scheduled_at)>%s
            """,
            (plan_id, fields["expiry_date"]),
        )
        if times is not None:
            _replace_times(cursor, plan_id, times)
    return ok(get_plan(plan_id), "用药计划已更新")


def _change_plan_status(plan_id, status):
    with db_cursor(commit=True) as cursor:
        plan = _lock_plan_for_manage(cursor, plan_id, allow_archived=True)
        if plan.get("status") == "archived" and status != "archived":
            raise APIError("已归档计划不能恢复", code="conflict", status=409)
        cursor.execute(
            "UPDATE medication_plan SET status=%s,updated_at=NOW() WHERE id=%s",
            (status, plan_id),
        )
        if status in {"inactive", "archived"}:
            cursor.execute(
                """
                UPDATE medication_task
                SET status='cancelled',updated_at=NOW()
                WHERE plan_id=%s AND status='pending' AND scheduled_at>=NOW()
                """,
                (plan_id,),
            )
    return ok(get_plan(plan_id), "计划状态已更新")


@medicine_bp.post("/plans/<int:plan_id>/disable")
@roles_required("elder", "child")
def disable_plan(plan_id):
    return _change_plan_status(plan_id, "inactive")


@medicine_bp.post("/plans/<int:plan_id>/archive")
@roles_required("elder", "child")
def archive_plan(plan_id):
    return _change_plan_status(plan_id, "archived")


@medicine_bp.delete("/plans/<int:plan_id>")
@roles_required("elder", "child")
def delete_plan(plan_id):
    return _change_plan_status(plan_id, "archived")


@medicine_bp.get("/plans/<int:plan_id>/times")
@roles_required("elder", "child", "doctor")
def plan_times(plan_id):
    plan = _plan_for_access(plan_id)
    return ok(plan["times"])


@medicine_bp.post("/plans/<int:plan_id>/times")
@roles_required("elder", "child")
def add_plan_time(plan_id):
    payload = json_body()
    take_time = parse_take_time(value(payload, "takeTime", "take_time"))
    try:
        with db_cursor(commit=True) as cursor:
            _lock_plan_for_manage(cursor, plan_id)
            cursor.execute(
                """
                SELECT id,status FROM medication_time
                WHERE plan_id=%s AND take_time=%s
                FOR UPDATE
                """,
                (plan_id, take_time),
            )
            row = cursor.fetchone()
            if row:
                if row.get("status") == "active":
                    raise APIError("该服药时间已存在", code="conflict", status=409)
            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM medication_time
                WHERE plan_id=%s AND status='active'
                """,
                (plan_id,),
            )
            if int((cursor.fetchone() or {}).get("total") or 0) >= current_app.config[
                "MAX_TIMES_PER_PLAN"
            ]:
                raise APIError(
                    f"每个计划最多设置 {current_app.config['MAX_TIMES_PER_PLAN']} 个服药时间"
                )
            if row:
                cursor.execute(
                    "UPDATE medication_time SET status='active' WHERE id=%s",
                    (row["id"],),
                )
                time_id = row["id"]
            else:
                cursor.execute(
                    """
                    INSERT INTO medication_time(plan_id,take_time,status,created_at)
                    VALUES(%s,%s,'active',NOW())
                    """,
                    (plan_id, take_time),
                )
                time_id = cursor.lastrowid
    except IntegrityError as exc:
        raise APIError("该服药时间已存在", code="conflict", status=409) from exc
    return ok({"id": time_id, "takeTime": take_time}, "服药时间已添加", status=201)


@medicine_bp.patch("/plans/<int:plan_id>/times/<int:time_id>")
@roles_required("elder", "child")
def update_plan_time(plan_id, time_id):
    payload = json_body()
    take_time = parse_take_time(value(payload, "takeTime", "take_time"))
    try:
        with db_cursor(commit=True) as cursor:
            _lock_plan_for_manage(cursor, plan_id)
            cursor.execute(
                """
                SELECT id FROM medication_time
                WHERE id=%s AND plan_id=%s AND status='active'
                FOR UPDATE
                """,
                (time_id, plan_id),
            )
            if not cursor.fetchone():
                raise APIError("服药时间不存在", code="not_found", status=404)
            cursor.execute(
                """
                UPDATE medication_task
                SET status='cancelled',updated_at=NOW()
                WHERE time_id=%s AND status='pending' AND scheduled_at>=NOW()
                """,
                (time_id,),
            )
            cursor.execute(
                "UPDATE medication_time SET take_time=%s WHERE id=%s",
                (take_time, time_id),
            )
    except IntegrityError as exc:
        raise APIError("该服药时间已存在", code="conflict", status=409) from exc
    return ok({"id": time_id, "takeTime": take_time}, "服药时间已更新")


@medicine_bp.delete("/plans/<int:plan_id>/times/<int:time_id>")
@roles_required("elder", "child")
def delete_plan_time(plan_id, time_id):
    with db_cursor(commit=True) as cursor:
        _lock_plan_for_manage(cursor, plan_id)
        cursor.execute(
            """
            SELECT id
            FROM medication_time
            WHERE plan_id=%s AND status='active'
            FOR UPDATE
            """,
            (plan_id,),
        )
        active_time_ids = [row["id"] for row in cursor.fetchall()]
        if time_id not in active_time_ids:
            raise APIError("服药时间不存在", code="not_found", status=404)
        if len(active_time_ids) <= 1:
            raise APIError("计划至少需要保留一个服药时间", code="conflict", status=409)
        cursor.execute(
            """
            UPDATE medication_task
            SET status='cancelled',updated_at=NOW()
            WHERE time_id=%s AND status='pending' AND scheduled_at>=NOW()
            """,
            (time_id,),
        )
        cursor.execute(
            "SELECT COUNT(*) AS total FROM medication_task WHERE time_id=%s",
            (time_id,),
        )
        has_tasks = int((cursor.fetchone() or {}).get("total") or 0) > 0
        if has_tasks:
            cursor.execute(
                "UPDATE medication_time SET status='inactive' WHERE id=%s",
                (time_id,),
            )
        else:
            cursor.execute("DELETE FROM medication_time WHERE id=%s", (time_id,))
    return ok(message="服药时间已删除")


@medicine_bp.post("/tasks/generate")
@roles_required("admin")
def generate_daily_tasks():
    payload = json_body()
    target_date = parse_date(value(payload, "date"), field_name="date") or local_today()
    user = current_user()
    raw_elder_id = value(payload, "elderId", "elder_id")
    if user.get("role") == "admin" and raw_elder_id in (None, ""):
        elder_id = None
    else:
        elder_id = resolve_elder_id(
            raw_elder_id,
            allow_doctor=False,
            allow_admin=True,
        )
    return ok(generate_tasks(target_date, elder_id))


@medicine_bp.post("/tasks/expire")
@roles_required("admin")
def expire_daily_tasks():
    payload = json_body()
    user = current_user()
    raw_elder_id = value(payload, "elderId", "elder_id")
    if user.get("role") == "admin" and raw_elder_id in (None, ""):
        elder_id = None
    else:
        elder_id = resolve_elder_id(
            raw_elder_id,
            allow_doctor=False,
            allow_admin=True,
        )
    return ok(
        expire_tasks(
            elder_id=elder_id,
            grace_minutes=value(payload, "graceMinutes", "grace_minutes"),
        )
    )


@medicine_bp.get("/tasks")
@roles_required("elder", "child", "doctor")
def tasks():
    elder_id = resolve_elder_id(request.args.get("elderId"))
    target_date = parse_date(request.args.get("date"), field_name="date") or local_today()
    if target_date == local_today():
        generate_tasks(target_date, elder_id)
        expire_tasks(elder_id=elder_id)
    return ok(list_tasks(elder_id, target_date))


@medicine_bp.post("/tasks/<int:task_id>/confirm")
@roles_required("elder")
def confirm_task(task_id):
    payload = json_body()
    note = text_value(payload, "note", max_length=255) or None
    now = local_now()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,elder_id,status
            FROM medication_task
            WHERE id=%s
            FOR UPDATE
            """,
            (task_id,),
        )
        task = cursor.fetchone()
        if not task:
            raise APIError("服药任务不存在", code="not_found", status=404)
        if task["elder_id"] != current_user()["id"]:
            raise APIError("不能确认其他老人的任务", code="forbidden", status=403)
        if task["status"] not in {"pending", "missed"}:
            raise APIError("当前任务状态不能确认", code="conflict", status=409)
        new_status = "delayed" if task["status"] == "missed" else "taken"
        cursor.execute(
            """
            UPDATE medication_task
            SET status=%s,confirmed_at=%s,updated_at=NOW()
            WHERE id=%s
            """,
            (new_status, now, task_id),
        )
        cursor.execute(
            """
            INSERT INTO medication_record(
                task_id,elder_id,operator_id,status,recorded_at,note,created_at
            )
            VALUES(%s,%s,%s,%s,%s,%s,NOW())
            ON DUPLICATE KEY UPDATE
                operator_id=VALUES(operator_id),status=VALUES(status),
                recorded_at=VALUES(recorded_at),note=VALUES(note)
            """,
            (
                task_id,
                task["elder_id"],
                current_user()["id"],
                new_status,
                now,
                note,
            ),
        )
    return ok(
        {"taskId": task_id, "status": new_status, "confirmedAt": now},
        "服药已确认",
    )


@medicine_bp.post("/tasks/<int:task_id>/cancel")
@roles_required("elder")
def cancel_task(task_id):
    payload = json_body()
    note = text_value(payload, "note", max_length=255) or "老人取消本次服药"
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id,elder_id,status
            FROM medication_task
            WHERE id=%s
            FOR UPDATE
            """,
            (task_id,),
        )
        task = cursor.fetchone()
        if not task:
            raise APIError("服药任务不存在", code="not_found", status=404)
        if task["elder_id"] != current_user()["id"]:
            raise APIError("不能取消其他老人的任务", code="forbidden", status=403)
        if task["status"] != "pending":
            raise APIError("只有待服药任务可以取消", code="conflict", status=409)
        cursor.execute(
            """
            UPDATE medication_task
            SET status='cancelled',updated_at=NOW()
            WHERE id=%s
            """,
            (task_id,),
        )
        cursor.execute(
            """
            INSERT INTO medication_record(
                task_id,elder_id,operator_id,status,recorded_at,note,created_at
            )
            VALUES(%s,%s,%s,'cancelled',NOW(),%s,NOW())
            """,
            (task_id, task["elder_id"], current_user()["id"], note),
        )
    return ok({"taskId": task_id, "status": "cancelled"}, "任务已取消")


@medicine_bp.get("/dashboard")
@roles_required("elder", "child")
def dashboard():
    elder_id = resolve_elder_id(request.args.get("elderId"), allow_doctor=False)
    target_date = parse_date(request.args.get("date"), field_name="date") or local_today()
    return ok(dashboard_data(elder_id, target_date))


@medicine_bp.get("/statistics/summary")
@roles_required("elder", "child", "doctor")
def statistics_summary():
    elder_id = resolve_elder_id(request.args.get("elderId"))
    period = str(request.args.get("period") or "week")
    start_date, end_date = period_range(period, request.args.get("date"))
    if start_date <= local_today() <= end_date:
        generate_tasks(local_today(), elder_id)
        expire_tasks(elder_id=elder_id)
    data = summary_for_range(elder_id, start_date, end_date)
    data["period"] = period
    return ok(data)


@medicine_bp.get("/statistics/calendar")
@roles_required("elder", "child", "doctor")
def statistics_calendar():
    elder_id = resolve_elder_id(request.args.get("elderId"))
    year, month = parse_month(request.args.get("month"))
    start_date = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    end_date = date.fromordinal(next_month.toordinal() - 1)
    if start_date <= local_today() <= end_date:
        generate_tasks(local_today(), elder_id)
        expire_tasks(elder_id=elder_id)
    rows = query_all(
        """
        SELECT DATE(scheduled_at) AS date,
               SUM(CASE WHEN status<>'cancelled' THEN 1 ELSE 0 END) AS should_take,
               SUM(CASE WHEN status IN ('taken','delayed') THEN 1 ELSE 0 END) AS confirmed,
               SUM(CASE WHEN status='missed' THEN 1 ELSE 0 END) AS missed,
               SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END) AS cancelled
        FROM medication_task
        WHERE elder_id=%s AND DATE(scheduled_at) BETWEEN %s AND %s
        GROUP BY DATE(scheduled_at)
        ORDER BY DATE(scheduled_at)
        """,
        (elder_id, start_date, end_date),
    )
    for row in rows:
        denominator = int(row.get("should_take") or 0)
        confirmed = int(row.get("confirmed") or 0)
        row["completion_rate"] = (
            round(confirmed * 100.0 / denominator, 2) if denominator else 0
        )
    return ok({"month": f"{year:04d}-{month:02d}", "days": rows})


@medicine_bp.get("/statistics/missed-analysis")
@roles_required("elder", "child", "doctor")
def missed_analysis():
    elder_id = resolve_elder_id(request.args.get("elderId"))
    period = str(request.args.get("period") or "month")
    start_date, end_date = period_range(period, request.args.get("date"))
    if start_date <= local_today() <= end_date:
        generate_tasks(local_today(), elder_id)
        expire_tasks(elder_id=elder_id)
    medicines = query_all(
        """
        SELECT t.medicine_name,t.specification,COUNT(*) AS missed_count
        FROM medication_task t
        WHERE t.elder_id=%s AND t.status='missed'
          AND DATE(t.scheduled_at) BETWEEN %s AND %s
        GROUP BY t.medicine_name,t.specification
        ORDER BY missed_count DESC,t.medicine_name
        """,
        (elder_id, start_date, end_date),
    )
    time_slots = query_all(
        """
        SELECT HOUR(scheduled_at) AS hour,COUNT(*) AS missed_count
        FROM medication_task
        WHERE elder_id=%s AND status='missed'
          AND DATE(scheduled_at) BETWEEN %s AND %s
        GROUP BY HOUR(scheduled_at)
        ORDER BY missed_count DESC,hour
        """,
        (elder_id, start_date, end_date),
    )
    for row in time_slots:
        hour = int(row["hour"])
        row["time_slot"] = f"{hour:02d}:00-{(hour + 1) % 24:02d}:00"
    return ok(
        {
            "period": period,
            "startDate": start_date,
            "endDate": end_date,
            "medicines": medicines,
            "timeSlots": time_slots,
            "mostMissedMedicine": medicines[0] if medicines else None,
            "mostMissedTimeSlot": time_slots[0] if time_slots else None,
        }
    )
