import json
import logging
import math
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time, timezone
from enum import Enum
from typing import List, Optional
from uuid import UUID

from .DefaultFormatter import DefaultFormatter


def _finite_numbers(value, active=None):
    """Keep non-finite values valid JSON without changing the caller's data."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if not isinstance(value, (dict, list, tuple)):
        return value

    if active is None:
        active = set()
    if id(value) in active:
        raise ValueError("Circular reference detected")
    active.add(id(value))
    try:
        if isinstance(value, dict):
            return {key: _finite_numbers(item, active) for key, item in value.items()}
        return [_finite_numbers(item, active) for item in value]
    finally:
        active.remove(id(value))


_DEFAULT_DATEFMT = "%Y-%m-%dT%H:%M:%S.%fZ"


class AwsFormatter(DefaultFormatter, logging.Formatter):

    def __init__(
            self,
            fmt: Optional[str] = None,
            datefmt: Optional[str] = _DEFAULT_DATEFMT,
            style: str = "%",
            json_serialize_default: callable = None,
            add_log_record_attrs: List[str] = None,
            **kwargs
    ):
        super().__init__(fmt, datefmt, style, use_colors=False, **kwargs)
        self.json_serialize_default = self._json_serialize_default
        if json_serialize_default is not None:
            self.json_serialize_default = json_serialize_default
        if add_log_record_attrs is not None:
            self.add_log_record_attrs = add_log_record_attrs
        else:
            self.add_log_record_attrs = [
                "client_addr",
                "request_line",
                "status_code",
                "method",
                "full_path",
                "http_version",
                "body",
            ]

    def _json_serialize_default(self, o):
        if isinstance(o, datetime) and o.utcoffset() is not None and self.datefmt == _DEFAULT_DATEFMT:
            return o.isoformat()
        if isinstance(o, date):
            return datetime.strftime(o, self.datefmt)
        if isinstance(o, time):
            return o.isoformat()
        if isinstance(o, UUID):
            return str(o)
        if isinstance(o, Enum):
            return o.value
        if is_dataclass(o) and not isinstance(o, type):
            return {
                f.name: getattr(o, f.name)
                for f in fields(o)
                if f.repr and not f.name.startswith("_") and hasattr(o, f.name)
            }
        return repr(o)

    def format(self, record: logging.LogRecord) -> str:
        level_name = record.levelname
        seperator = " " * (8 - len(record.levelname))
        record.__dict__["levelprefix"] = level_name + ":" + seperator
        created = datetime.fromtimestamp(record.created, timezone.utc).replace(tzinfo=None)
        msg = {
            "timestamp": created.strftime(self.datefmt),
            "level": record.levelname,
            "message": super().format(record),
            "lineno": record.lineno,
            "file": record.filename,
            "path": record.pathname,
            "logger": record.name,
        }
        if record.exc_info and not record.exc_text:
            msg["message.exception"] = self.formatException(record.exc_info)
        if record.exc_text:
            msg["message.exc_text"] = record.exc_text
        if record.stack_info:
            msg["stack_trace"] = self.formatStack(record.stack_info, )

        for field in self.add_log_record_attrs:
            value = getattr(record, field, None)
            if value:
                msg[field] = value
        record.msg = msg
        return json.dumps(
            _finite_numbers(msg),
            default=lambda value: _finite_numbers(self.json_serialize_default(value)),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
