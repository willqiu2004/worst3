from datetime import date

from flask import Blueprint, request

from .authz import approved_doctor_required, current_user, roles_required
from .db import db_cursor, query_all
from .services import (
    dashboard_data,
    list_plans,
    period_range,
    resolve_elder_id,
    summary_for_range,
)
from .utils import APIError, int_value, json_body, local_today, ok, text_value


doctor_bp = Blueprint("doctor", __name__, url_prefix="/api")


@doctor_bp.get("/doctor/patients")
@approved_doctor_required
def doctor_patients():
    doctor = current_user()
    rows = query_all(
        """
        SELECT e.id AS elder_id,e.name,e.gender,e.age,
               r.created_at AS bound_at,
               COUNT(t.id) AS today_should_take,
               SUM(CASE WHEN t.status IN ('taken','delayed') THEN 1 ELSE 0 END)
                   AS today_confirmed,
               SUM(CASE WHEN t.status='missed' THEN 1 ELSE 0 END) AS today_missed
        FROM doctor_patient_relation r
        JOIN `user` e ON e.id=r.elder_id AND e.status='active'
        LEFT JOIN medication_task t
          ON t.elder_id=e.id AND DATE(t.scheduled_at)=CURDATE()
             AND t.status<>'cancelled'
        WHERE r.doctor_id=%s AND r.status='accepted'
        GROUP BY e.id,e.name,e.gender,e.age,r.created_at
        ORDER BY e.name,e.id
        """,
        (doctor["id"],),
    )
    for row in rows:
        total = int(row.get("today_should_take") or 0)
        confirmed = int(row.get("today_confirmed") or 0)
        row["today_completion_rate"] = (
            round(confirmed * 100.0 / total, 2) if total else 0
        )
    return ok(rows)


@doctor_bp.get("/doctor/patients/<int:elder_id>/overview")
@approved_doctor_required
def doctor_patient_overview(elder_id):
    elder_id = resolve_elder_id(elder_id)
    today = local_today()
    week_start, week_end = period_range("week", today)
    month_start, month_end = period_range("month", today)
    current_plans = [
        row
        for row in list_plans(elder_id, status="active")
        if row["start_date"] <= today <= row["end_date"]
        and row["expiry_date"] >= today
    ]
    return ok(
        {
            "elderId": elder_id,
            "dashboard": dashboard_data(elder_id, today),
            "currentPlans": current_plans,
            "week": summary_for_range(elder_id, week_start, week_end),
            "month": summary_for_range(elder_id, month_start, month_end),
        }
    )


@doctor_bp.get("/doctor/patients/<int:elder_id>/guidance")
@approved_doctor_required
def doctor_guidance_list(elder_id):
    elder_id = resolve_elder_id(elder_id)
    limit = int_value(
        request.args.get("limit") or 100,
        field_name="limit",
        minimum=1,
        maximum=200,
        required=True,
    )
    rows = query_all(
        """
        SELECT g.id,g.doctor_id,g.elder_id,g.content,g.created_at,
               d.name AS doctor_name,d.phone AS doctor_phone
        FROM doctor_guidance g
        JOIN `user` d ON d.id=g.doctor_id
        WHERE g.doctor_id=%s AND g.elder_id=%s
        ORDER BY g.created_at DESC,g.id DESC
        LIMIT %s
        """,
        (current_user()["id"], elder_id, limit),
    )
    return ok(rows)


@doctor_bp.post("/doctor/patients/<int:elder_id>/guidance")
@approved_doctor_required
def send_doctor_guidance(elder_id):
    elder_id = resolve_elder_id(elder_id)
    payload = json_body()
    content = text_value(payload, "content", required=True, max_length=200)
    doctor = current_user()
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO doctor_guidance(doctor_id,elder_id,content,created_at)
            VALUES(%s,%s,%s,NOW())
            """,
            (doctor["id"], elder_id, content),
        )
        guidance_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO notification(
                user_id,sender_id,type,title,content,priority,status,
                related_type,related_id,created_at,read_at
            )
            VALUES(%s,%s,'guidance','医生用药指导',%s,'high','unread',
                   'doctor_guidance',%s,NOW(),NULL)
            """,
            (elder_id, doctor["id"], content, guidance_id),
        )
    return ok(
        {
            "id": guidance_id,
            "doctorId": doctor["id"],
            "elderId": elder_id,
            "content": content,
        },
        "用药指导已发送",
        status=201,
    )


@doctor_bp.get("/guidance")
@roles_required("elder")
def elder_guidance():
    elder = current_user()
    limit = int_value(
        request.args.get("limit") or 100,
        field_name="limit",
        minimum=1,
        maximum=200,
        required=True,
    )
    rows = query_all(
        """
        SELECT g.id,g.doctor_id,g.elder_id,g.content,g.created_at,
               d.name AS doctor_name,d.phone AS doctor_phone,
               p.institution,p.specialty
        FROM doctor_guidance g
        JOIN `user` d ON d.id=g.doctor_id
        LEFT JOIN doctor_profile p ON p.user_id=g.doctor_id
        WHERE g.elder_id=%s
        ORDER BY g.created_at DESC,g.id DESC
        LIMIT %s
        """,
        (elder["id"], limit),
    )
    return ok(rows)
