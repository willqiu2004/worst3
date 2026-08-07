import calendar
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from flask import current_app

from .authz import current_user
from .db import db_cursor, query_all, query_one
from .utils import APIError, int_value, local_now, local_today, parse_date


CONFIRMED_STATUSES = {"taken", "delayed"}


def ensure_elder(elder_id):
    elder_id = int_value(elder_id, field_name="elderId", minimum=1, required=True)
    row = query_one(
        "SELECT id,phone,name,status FROM `user` WHERE id=%s AND role='elder'",
        (elder_id,),
    )
    if not row or row.get("status") != "active":
        raise APIError("老人账号不存在或已停用", code="not_found", status=404)
    return row


def resolve_elder_id(raw_elder_id=None, *, allow_doctor=True, allow_admin=False):
    user = current_user()
    role = user.get("role")
    if role == "elder":
        if raw_elder_id not in (None, "", user["id"], str(user["id"])):
            raise APIError("不能访问其他老人的数据", code="forbidden", status=403)
        return user["id"]

    elder_id = int_value(
        raw_elder_id,
        field_name="elderId",
        minimum=1,
        required=True,
    )
    ensure_elder(elder_id)
    if role == "child":
        linked = query_one(
            """
            SELECT id FROM family_relation
            WHERE child_id=%s AND elder_id=%s AND status='accepted'
            """,
            (user["id"], elder_id),
        )
        if not linked:
            raise APIError("尚未与该老人建立看护关系", code="forbidden", status=403)
        return elder_id
    if role == "doctor" and allow_doctor:
        approved = query_one(
            """
            SELECT r.id
            FROM doctor_patient_relation r
            JOIN doctor_profile p ON p.user_id=r.doctor_id
            WHERE r.doctor_id=%s AND r.elder_id=%s AND r.status='accepted'
              AND p.audit_status='approved'
            """,
            (user["id"], elder_id),
        )
        if not approved:
            raise APIError("尚未与该老人建立有效医患关系", code="forbidden", status=403)
        return elder_id
    if role == "admin" and allow_admin:
        return elder_id
    raise APIError("无权访问该老人数据", code="forbidden", status=403)


def require_plan_manager(elder_id):
    user = current_user()
    if user.get("role") not in {"elder", "child"}:
        raise APIError("仅老人或已绑定子女可管理计划", code="forbidden", status=403)
    return resolve_elder_id(elder_id, allow_doctor=False)


def get_plan(plan_id):
    row = query_one(
        """
        SELECT p.id,p.elder_id,p.created_by,p.medicine_id,p.medicine_name,
               p.specification,p.dose,p.meal_timing,p.start_date,p.end_date,
               p.expiry_date,p.status,p.created_at,p.updated_at,
               m.category,m.barcode,m.description AS medicine_description
        FROM medication_plan p
        LEFT JOIN medicine m ON m.id=p.medicine_id
        WHERE p.id=%s
        """,
        (plan_id,),
    )
    if not row:
        raise APIError("用药计划不存在", code="not_found", status=404)
    row["times"] = [
        {"id": item["id"], "take_time": item["take_time"]}
        for item in query_all(
            """
            SELECT id,take_time
            FROM medication_time
            WHERE plan_id=%s AND status='active'
            ORDER BY take_time,id
            """,
            (plan_id,),
        )
    ]
    return row


def list_plans(elder_id, *, status=None):
    sql = """
        SELECT p.id,p.elder_id,p.created_by,p.medicine_id,p.medicine_name,
               p.specification,p.dose,p.meal_timing,p.start_date,p.end_date,
               p.expiry_date,p.status,p.created_at,p.updated_at,
               m.category,m.barcode,m.description AS medicine_description
        FROM medication_plan p
        LEFT JOIN medicine m ON m.id=p.medicine_id
        WHERE p.elder_id=%s
    """
    params = [elder_id]
    if status:
        sql += " AND p.status=%s"
        params.append(status)
    sql += " ORDER BY p.status,p.start_date DESC,p.id DESC"
    rows = query_all(sql, tuple(params))
    if not rows:
        return []
    plan_ids = [row["id"] for row in rows]
    placeholders = ",".join(["%s"] * len(plan_ids))
    time_rows = query_all(
        f"""
        SELECT id,plan_id,take_time
        FROM medication_time
        WHERE plan_id IN ({placeholders}) AND status='active'
        ORDER BY take_time,id
        """,
        tuple(plan_ids),
    )
    times_by_plan = defaultdict(list)
    for item in time_rows:
        times_by_plan[item["plan_id"]].append(
            {"id": item["id"], "take_time": item["take_time"]}
        )
    for row in rows:
        row["times"] = times_by_plan[row["id"]]
    return rows


def generate_tasks(target_date=None, elder_id=None):
    target_date = target_date or local_today()
    sql = """
        SELECT p.id AS plan_id,p.elder_id,t.id AS time_id,t.take_time,
               p.medicine_id,p.medicine_name,p.specification,p.dose,
               p.meal_timing,p.created_at,t.updated_at AS time_effective_at,
               m.category,m.barcode
        FROM medication_plan p
        JOIN medication_time t ON t.plan_id=p.id
        JOIN `user` u ON u.id=p.elder_id
        LEFT JOIN medicine m ON m.id=p.medicine_id
        WHERE p.status='active' AND t.status='active' AND u.status='active'
          AND p.start_date<=%s AND p.end_date>=%s
          AND p.expiry_date>=%s
          AND DATE(p.created_at)<=%s
    """
    params = [target_date, target_date, target_date, target_date]
    if elder_id is not None:
        sql += " AND p.elder_id=%s"
        params.append(elder_id)
    # 锁住本次命中的计划和时点，避免计划停用/改时点与任务生成并发时插入幽灵任务。
    sql += " FOR SHARE"
    created = 0
    eligible = 0
    with db_cursor(commit=True) as cursor:
        cursor.execute(sql, tuple(params))
        rows = cursor.fetchall()
        for row in rows:
            take_time = row["take_time"]
            if isinstance(take_time, timedelta):
                take_time = (datetime.min + take_time).time()
            if not isinstance(take_time, time):
                take_time = datetime.strptime(str(take_time), "%H:%M:%S").time()
            scheduled_at = datetime.combine(target_date, take_time)
            # 当天临时新增的计划不应把创建前已经过去的时点补记为漏服。
            effective_at = max(row["created_at"], row["time_effective_at"])
            if scheduled_at < effective_at:
                continue
            eligible += 1
            cursor.execute(
                """
                INSERT IGNORE INTO medication_task(
                    plan_id,time_id,elder_id,medicine_id,medicine_name,
                    specification,dose,meal_timing,category,barcode,
                    scheduled_at,status,confirmed_at,created_at,updated_at
                )
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                       'pending',NULL,NOW(),NOW())
                """,
                (
                    row["plan_id"],
                    row["time_id"],
                    row["elder_id"],
                    row["medicine_id"],
                    row["medicine_name"],
                    row["specification"],
                    row["dose"],
                    row["meal_timing"],
                    row["category"],
                    row["barcode"],
                    scheduled_at,
                ),
            )
            if cursor.rowcount:
                created += 1
                continue
            # A plan/time edit may have cancelled a future generated task without
            # creating a user cancellation record. Reactivate only that technical
            # cancellation; a task explicitly cancelled by an elder stays cancelled.
            cursor.execute(
                """
                SELECT t.id,t.status,
                       EXISTS(
                           SELECT 1 FROM medication_record r
                           WHERE r.task_id=t.id AND r.status='cancelled'
                       ) AS user_cancelled
                FROM medication_task t
                WHERE t.plan_id=%s AND t.time_id=%s AND t.scheduled_at=%s
                """,
                (row["plan_id"], row["time_id"], scheduled_at),
            )
            existing = cursor.fetchone()
            if (
                existing
                and existing.get("status") == "cancelled"
                and not existing.get("user_cancelled")
            ):
                cursor.execute(
                    """
                    UPDATE medication_task
                    SET status='pending',confirmed_at=NULL,medicine_id=%s,
                        medicine_name=%s,specification=%s,dose=%s,
                        meal_timing=%s,category=%s,barcode=%s,updated_at=NOW()
                    WHERE id=%s
                    """,
                    (
                        row["medicine_id"],
                        row["medicine_name"],
                        row["specification"],
                        row["dose"],
                        row["meal_timing"],
                        row["category"],
                        row["barcode"],
                        existing["id"],
                    ),
                )
                created += cursor.rowcount
    return {"date": target_date, "created": created, "eligible": eligible}


def expire_tasks(*, elder_id=None, grace_minutes=None, now=None):
    now = now or local_now()
    grace_minutes = (
        current_app.config["MISSED_GRACE_MINUTES"]
        if grace_minutes is None
        else int_value(
            grace_minutes,
            field_name="graceMinutes",
            minimum=1,
            maximum=1440,
            required=True,
        )
    )
    deadline = now - timedelta(minutes=grace_minutes)
    sql = """
    SELECT t.id, t.elder_id, t.scheduled_at, t.medicine_name, u.name AS elder_name
    FROM medication_task t
    JOIN `user` u ON u.id = t.elder_id
    WHERE t.status='pending' AND t.scheduled_at<%s
    """
    params = [deadline]
    if elder_id is not None:
        sql += " AND t.elder_id=%s"
        params.append(elder_id)
    sql += " ORDER BY t.id FOR UPDATE"

    expired = 0
    notifications = 0
    with db_cursor(commit=True) as cursor:
        cursor.execute(sql, tuple(params))
        tasks = cursor.fetchall()
        for task in tasks:
            cursor.execute(
                """
                UPDATE medication_task
                SET status='missed',updated_at=NOW()
                WHERE id=%s AND status='pending'
                """,
                (task["id"],),
            )
            if not cursor.rowcount:
                continue
            expired += 1
            cursor.execute(
                """
                INSERT INTO medication_record(
                    task_id,elder_id,operator_id,status,recorded_at,note,created_at
                )
                VALUES(%s,%s,NULL,'missed',NOW(),'超过确认时限',NOW())
                ON DUPLICATE KEY UPDATE
                    status='missed',recorded_at=NOW(),note='超过确认时限'
                """,
                (task["id"], task["elder_id"]),
            )
            cursor.execute(
                """
                SELECT child_id
                FROM family_relation
                WHERE elder_id=%s AND status='accepted'
                """,
                (task["elder_id"],),
            )
            child_rows = cursor.fetchall()
            for child in child_rows:
                scheduled_text = task["scheduled_at"].strftime("%Y-%m-%d %H:%M")
                cursor.execute(
                    """
                    INSERT INTO notification(
                        user_id,sender_id,type,title,content,priority,status,
                        related_type,related_id,created_at,read_at
                    )
                    VALUES(%s,NULL,'missed','漏服提醒',%s,'urgent','unread',
                           'medication_task',%s,NOW(),NULL)
                    """,
                    (
                        child["child_id"],
                        f"{scheduled_text} {task['elder_name']} 的 {task['medicine_name']} 尚未确认服用",
                        task["id"],
                    ),
                )
                notifications += 1
    return {
        "expired": expired,
        "notifications": notifications,
        "graceMinutes": grace_minutes,
    }


def list_tasks(elder_id, target_date):
    return query_all(
        """
        SELECT t.id,t.plan_id,t.time_id,t.elder_id,t.scheduled_at,t.status,
               t.confirmed_at,t.created_at,t.updated_at,
               t.medicine_id,t.medicine_name,t.specification,t.dose,
               t.meal_timing,t.category,t.barcode
        FROM medication_task t
        WHERE t.elder_id=%s AND DATE(t.scheduled_at)=%s
        ORDER BY t.scheduled_at,t.id
        """,
        (elder_id, target_date),
    )


def summary_for_range(elder_id, start_date, end_date):
    row = query_one(
        """
        SELECT
            SUM(CASE WHEN status<>'cancelled' THEN 1 ELSE 0 END) AS should_take,
            SUM(CASE WHEN status IN ('taken','delayed') THEN 1 ELSE 0 END) AS confirmed,
            SUM(CASE WHEN status='taken' THEN 1 ELSE 0 END) AS taken,
            SUM(CASE WHEN status='delayed' THEN 1 ELSE 0 END) AS `delayed`,
            SUM(CASE WHEN status='missed' THEN 1 ELSE 0 END) AS missed,
            SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) AS pending,
            SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END) AS cancelled
        FROM medication_task
        WHERE elder_id=%s AND DATE(scheduled_at) BETWEEN %s AND %s
        """,
        (elder_id, start_date, end_date),
    ) or {}
    for field in (
        "should_take",
        "confirmed",
        "taken",
        "delayed",
        "missed",
        "pending",
        "cancelled",
    ):
        row[field] = int(row.get(field) or 0)
    denominator = row["should_take"]
    row["adherence_rate"] = (
        round(row["confirmed"] * 100.0 / denominator, 2) if denominator else 0
    )
    row["on_time_rate"] = (
        round(row["taken"] * 100.0 / denominator, 2) if denominator else 0
    )
    row["missed_rate"] = (
        round(row["missed"] * 100.0 / denominator, 2) if denominator else 0
    )
    row["start_date"] = start_date
    row["end_date"] = end_date
    return row


def period_range(period, anchor=None):
    anchor = parse_date(anchor, field_name="date") or local_today()
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        last_day = calendar.monthrange(anchor.year, anchor.month)[1]
        return anchor.replace(day=1), anchor.replace(day=last_day)
    raise APIError("period 只能是 week 或 month")


def dashboard_data(elder_id, target_date=None):
    target_date = target_date or local_today()
    if target_date == local_today():
        generate_tasks(target_date, elder_id)
        expire_tasks(elder_id=elder_id)
    tasks = list_tasks(elder_id, target_date)
    should_take = sum(1 for item in tasks if item["status"] != "cancelled")
    confirmed = sum(1 for item in tasks if item["status"] in CONFIRMED_STATUSES)
    missed = sum(1 for item in tasks if item["status"] == "missed")
    pending = [item for item in tasks if item["status"] == "pending"]
    reminders = []
    for item in tasks:
        if item["status"] == "missed":
            reminders.append(
                {
                    "type": "missed",
                    "priority": "urgent",
                    "title": "漏服提醒",
                    "detail": item,
                }
            )

    expiry_end = target_date + timedelta(
        days=current_app.config["EXPIRY_WARNING_DAYS"]
    )
    plan_end = target_date + timedelta(
        days=current_app.config["PLAN_END_WARNING_DAYS"]
    )
    warning_plans = query_all(
        """
        SELECT p.id,p.medicine_name,p.expiry_date,p.end_date
        FROM medication_plan p
        WHERE p.elder_id=%s AND p.status='active'
          AND (
            (p.expiry_date IS NOT NULL AND p.expiry_date<=%s)
            OR p.end_date BETWEEN %s AND %s
          )
        ORDER BY p.expiry_date,p.end_date,p.id
        """,
        (elder_id, expiry_end, target_date, plan_end),
    )
    for plan in warning_plans:
        expiry_date = plan.get("expiry_date")
        end_date = plan.get("end_date")
        if expiry_date and expiry_date <= expiry_end:
            expired = expiry_date < target_date
            reminders.append(
                {
                    "type": "expiry",
                    "priority": "urgent" if expired else "high",
                    "title": "药品已过期" if expired else "药品即将过期",
                    "detail": plan,
                }
            )
        if end_date and target_date <= end_date <= plan_end:
            reminders.append(
                {
                    "type": "plan_ending",
                    "priority": "normal",
                    "title": "用药计划即将结束",
                    "detail": plan,
                }
            )
    priority_order = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
    reminders.sort(key=lambda item: priority_order.get(item["priority"], 9))
    return {
        "date": target_date,
        "elderId": elder_id,
        "shouldTake": should_take,
        "confirmed": confirmed,
        "taken": sum(1 for item in tasks if item["status"] == "taken"),
        "delayed": sum(1 for item in tasks if item["status"] == "delayed"),
        "missed": missed,
        "completionRate": round(confirmed * 100.0 / should_take, 2)
        if should_take
        else 0,
        "pendingTasks": pending,
        "tasks": tasks,
        "reminders": reminders,
    }
