import json
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from enum import Enum
from unittest import TestCase
from unittest.mock import Mock
from uuid import UUID

from fastapi_better_logger import AwsAccessFormatter, AwsAccessLogHandler, AwsFormatter, AwsLogHandler


def record(**attrs):
    return logging.makeLogRecord({
        "msg": "México %s", "args": ("🚀",), "name": "app",
        "levelname": "INFO", "created": 0, **attrs,
    })


class State(Enum):
    READY = "ready"


@dataclass
class Event:
    state: State
    _private: str
    hidden: str = field(repr=False)


class FormatterTests(TestCase):
    def test_compact_unicode_and_metadata(self):
        raw = AwsFormatter().format(record(body={"items": [1, 2]}))
        self.assertIsInstance(raw, str)
        self.assertIn('"message":"México 🚀"', raw)
        self.assertIn('"body":{"items":[1,2]}', raw)
        data = json.loads(raw)
        self.assertEqual(data["timestamp"], "1970-01-01T00:00:00.000000Z")
        self.assertEqual(data["logger"], "app")
        self.assertEqual(data["level"], "INFO")

    def test_access(self):
        item = record(
            msg='%s - "%s %s HTTP/%s" %s',
            args=("localhost", "GET", "/hola", "1.1", 200),
        )
        data = json.loads(AwsAccessFormatter().format(item))
        self.assertEqual(data["request_line"], "GET /hola HTTP/1.1")
        self.assertEqual(data["status_code"], "200 OK")
        self.assertEqual(data["client_addr"], "localhost")

    def test_dates_and_attributes(self):
        fmt = AwsFormatter(datefmt="%Y-%m-%d", add_log_record_attrs=["details"])
        details = [date(2023, 12, 1), datetime(2023, 12, 2), time(12, 30), UUID(int=0)]
        data = json.loads(fmt.format(record(details=details, body="excluded")))
        self.assertNotIn("body", data)
        self.assertEqual(data["details"], [
            "2023-12-01", "2023-12-02", "12:30:00", str(UUID(int=0)),
        ])

    def test_nonfinite_values(self):
        body = {"numbers": (float("nan"), float("inf"), -float("inf"), 0.5)}
        data = json.loads(AwsFormatter().format(record(body=body)))
        self.assertEqual(data["body"]["numbers"], [None, None, None, 0.5])

    def test_dataclass_and_redaction(self):
        event = Event(State.READY, "private-value", "hidden-value")
        data = json.loads(AwsFormatter().format(record(body=event)))
        self.assertEqual(data["body"], {"state": "ready"})
        fmt = AwsFormatter(json_serialize_default=lambda value: "[redacted]")
        self.assertEqual(json.loads(fmt.format(record(body=event)))["body"], "[redacted]")

    def test_callback_error_is_not_swallowed(self):
        def reject(value):
            raise TypeError("rejected")

        fmt = AwsFormatter(json_serialize_default=reject)
        with self.assertRaisesRegex(TypeError, "rejected"):
            fmt.format(record(body=object()))

    def test_cycle_and_shared_values(self):
        item = {"id": 3}
        fmt = AwsFormatter()
        data = json.loads(fmt.format(record(body=[item, item])))
        self.assertEqual(data["body"], [{"id": 3}, {"id": 3}])
        item["self"] = item
        with self.assertRaisesRegex(ValueError, "Circular reference"):
            fmt.format(record(body=item))

    def test_exception_and_stack(self):
        try:
            raise ValueError("synthetic")
        except ValueError as exc:
            info = (type(exc), exc, exc.__traceback__)
            raw = AwsFormatter().format(record(exc_info=info, stack_info="stack"))
        data = json.loads(raw)
        self.assertIn("ValueError: synthetic", data["message.exc_text"])
        self.assertEqual(data["stack_trace"], "stack")

    def test_aware_datetime_preserves_offset_and_custom_format(self):
        value = datetime(2024, 1, 2, 3, 4, tzinfo=timezone(timedelta(hours=-6)))
        data = json.loads(AwsFormatter().format(record(body=value)))
        self.assertEqual(data["body"], "2024-01-02T03:04:00-06:00")
        fmt = AwsFormatter(datefmt="%H:%M %z")
        self.assertEqual(json.loads(fmt.format(record(body=value)))["body"], "03:04 -0600")

    def test_handlers_send_redacted_json(self):
        for handler_type in (AwsLogHandler, AwsAccessLogHandler):
            with self.subTest(handler=handler_type):
                client = Mock()
                client.put_log_events.return_value = {"nextSequenceToken": "1"}
                handler = handler_type(
                    "group", "stream", use_queues=False, boto3_client=client,
                    create_log_group=False, create_log_stream=False,
                    json_serialize_default=lambda value: "[redacted]",
                )
                self.addCleanup(handler.close)
                item = record(body=object())
                if handler_type is AwsAccessLogHandler:
                    item.msg = '%s - "%s %s HTTP/%s" %s'
                    item.args = ("localhost", "GET", "/hola", "1.1", 200)
                handler.handle(item)
                client.put_log_events.assert_called_once()
                event, = client.put_log_events.call_args[1]["logEvents"]
                self.assertIsInstance(event["message"], str)
                self.assertEqual(json.loads(event["message"])["body"], "[redacted]")
