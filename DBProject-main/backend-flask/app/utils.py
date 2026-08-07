import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import current_app, has_app_context, request

from .config import Config

SUCCESS_CODE = 1
ERROR_CODES = {
    "unauthorized": 0,
    "bad_request": 2,
    "forbidden": 3,
    "not_found": 4,
    "conflict": 5,
    "server_error": -1,
}


def local_now():
    timezone_name = (
        current_app.config["APP_TIMEZONE"]
        if has_app_context()
        else Config.APP_TIMEZONE
    )
    return datetime.now(ZoneInfo(timezone_name)).replace(tzinfo=None)


def local_today():
    return local_now().date()


class APIError(Exception):
    def __init__(self, message, *, code="bad_request", status=400, data=None):
        super().__init__(message)
        self.message = message
        self.code = ERROR_CODES.get(code, code if isinstance(code, int) else 2)
        self.status = status
        self.data = data


def _camel_key(key):
    return re.sub(r"_([a-z])", lambda match: match.group(1).upper(), str(key))


def normalize(value):
    if isinstance(value, dict):
        return {_camel_key(key): normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [normalize(item) for item in value]
    if isinstance(value, Decimal):
        as_int = int(value)
        return as_int if value == as_int else float(value)
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, timedelta):
        total_seconds = int(value.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return value


def json_response(payload, status=200):
    response = current_app.json.response(normalize(payload))
    response.status_code = status
    return response


def ok(data=None, message="执行成功", status=200):
    return json_response(
        {"code": SUCCESS_CODE, "msg": message, "data": {} if data is None else data},
        status=status,
    )


def fail(message, *, code="bad_request", status=400, data=None):
    error_code = ERROR_CODES.get(code, code if isinstance(code, int) else 2)
    return json_response(
        {"code": error_code, "msg": message, "data": {} if data is None else data},
        status=status,
    )


def json_body():
    if not request.is_json:
        raise APIError("请求体必须是 JSON", status=415)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise APIError("JSON 请求体格式错误")
    return payload


def value(payload, camel_name, snake_name=None, default=None):
    if camel_name in payload:
        return payload[camel_name]
    if snake_name and snake_name in payload:
        return payload[snake_name]
    return default


def text_value(payload, camel_name, snake_name=None, *, required=False, max_length=None):
    raw = value(payload, camel_name, snake_name)
    result = "" if raw is None else str(raw).strip()
    if required and not result:
        raise APIError(f"{camel_name} 不能为空")
    if max_length is not None and len(result) > max_length:
        raise APIError(f"{camel_name} 不能超过 {max_length} 个字符")
    return result


def int_value(raw, *, field_name="id", minimum=None, maximum=None, required=False):
    if raw in (None, ""):
        if required:
            raise APIError(f"{field_name} 不能为空")
        return None
    try:
        result = int(raw)
    except (TypeError, ValueError) as exc:
        raise APIError(f"{field_name} 必须是整数") from exc
    if minimum is not None and result < minimum:
        raise APIError(f"{field_name} 不能小于 {minimum}")
    if maximum is not None and result > maximum:
        raise APIError(f"{field_name} 不能大于 {maximum}")
    return result


def parse_date(raw, *, field_name="date", required=False):
    if raw in (None, ""):
        if required:
            raise APIError(f"{field_name} 不能为空")
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    try:
        return datetime.strptime(str(raw), "%Y-%m-%d").date()
    except ValueError as exc:
        raise APIError(f"{field_name} 必须使用 YYYY-MM-DD 格式") from exc


def parse_month(raw):
    if raw in (None, ""):
        today = local_today()
        return today.year, today.month
    try:
        parsed = datetime.strptime(str(raw), "%Y-%m")
    except ValueError as exc:
        raise APIError("month 必须使用 YYYY-MM 格式") from exc
    return parsed.year, parsed.month


def parse_take_time(raw):
    text = str(raw or "").strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            pass
    raise APIError("服药时间必须使用 HH:MM 或 HH:MM:SS 格式")
