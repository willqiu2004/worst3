from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pymysql
from flask import current_app, has_app_context
from pymysql.cursors import DictCursor

from .config import Config


def _setting(name):
    return current_app.config[name] if has_app_context() else getattr(Config, name)


def get_connection():
    offset = datetime.now(ZoneInfo(_setting("APP_TIMEZONE"))).utcoffset()
    offset_seconds = int(offset.total_seconds()) if offset else 0
    sign = "+" if offset_seconds >= 0 else "-"
    offset_seconds = abs(offset_seconds)
    hours, remainder = divmod(offset_seconds, 3600)
    minutes = remainder // 60
    mysql_time_zone = f"{sign}{hours:02d}:{minutes:02d}"
    return pymysql.connect(
        host=_setting("DB_HOST"),
        port=_setting("DB_PORT"),
        user=_setting("DB_USER"),
        password=_setting("DB_PASSWORD"),
        database=_setting("DB_NAME"),
        charset=_setting("DB_CHARSET"),
        cursorclass=DictCursor,
        autocommit=False,
        init_command=f"SET time_zone = '{mysql_time_zone}'",
    )


@contextmanager
def db_cursor(commit=False):
    connection = get_connection()
    try:
        with connection.cursor() as cursor:
            yield cursor
        if commit:
            connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def query_all(sql, params=None):
    with db_cursor() as cursor:
        cursor.execute(sql, params or ())
        return cursor.fetchall()


def query_one(sql, params=None):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def query_value(sql, params=None, default=None):
    row = query_one(sql, params)
    if not row:
        return default
    return next(iter(row.values()))


def execute(sql, params=None):
    with db_cursor(commit=True) as cursor:
        cursor.execute(sql, params or ())
        return cursor.rowcount, cursor.lastrowid


def execute_many(sql, params):
    with db_cursor(commit=True) as cursor:
        affected = cursor.executemany(sql, params)
        return affected
