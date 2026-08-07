import atexit
import threading
from datetime import timedelta

from .db import db_cursor, query_one
from .services import expire_tasks, generate_tasks
from .utils import local_today


def _maintenance_dates(app):
    today = local_today()
    row = query_one(
        """
        SELECT MAX(DATE(created_at)) AS last_date
        FROM operation_log
        WHERE action='scheduler.daily_maintenance'
        """
    )
    last_date = (row or {}).get("last_date")
    start_date = (
        last_date + timedelta(days=1)
        if last_date and last_date < today
        else today
    )
    earliest = today - timedelta(days=app.config["TASK_BACKFILL_DAYS"] - 1)
    if start_date < earliest:
        start_date = earliest
    result = []
    current = start_date
    while current <= today:
        result.append(current)
        current += timedelta(days=1)
    return result


def _record_daily_maintenance(target_date, created, expired):
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id FROM operation_log
            WHERE action='scheduler.daily_maintenance'
              AND DATE(created_at)=%s
            LIMIT 1
            FOR UPDATE
            """,
            (target_date,),
        )
        if cursor.fetchone():
            return
        cursor.execute(
            """
            INSERT INTO operation_log(
                user_id,action,method,path,target_type,target_id,
                detail,ip_address,created_at
            )
            VALUES(
                NULL,'scheduler.daily_maintenance','SYSTEM',
                '/internal/task-scheduler','tasks',NULL,%s,NULL,NOW()
            )
            """,
            (f"补生成 {created} 个任务，标记 {expired} 个漏服",),
        )


def start_task_scheduler(app):
    """Start the small first-version scheduler used by ``python run.py``."""
    if not app.config["ENABLE_TASK_SCHEDULER"]:
        return None

    stop_event = threading.Event()

    def run_cycle():
        while not stop_event.is_set():
            try:
                with app.app_context():
                    dates = _maintenance_dates(app)
                    created = 0
                    for target_date in dates:
                        created += generate_tasks(target_date)["created"]
                    expired = expire_tasks()
                    _record_daily_maintenance(
                        local_today(),
                        created,
                        expired["expired"],
                    )
                    app.logger.info(
                        "用药任务维护：覆盖 %s 天，生成 %s，标记漏服 %s",
                        len(dates),
                        created,
                        expired["expired"],
                    )
            except Exception:
                app.logger.exception("用药任务定时维护失败")
            stop_event.wait(app.config["TASK_SCHEDULER_INTERVAL_SECONDS"])

    thread = threading.Thread(
        target=run_cycle,
        name="medication-task-scheduler",
        daemon=True,
    )
    thread.start()
    atexit.register(stop_event.set)
    return thread
