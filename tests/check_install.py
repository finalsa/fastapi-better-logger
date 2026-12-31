"""Run with python -I tests/check_install.py in each clean wheel installation."""

import importlib.util
import json
import logging
import sys
from email.parser import Parser
from pathlib import Path

assert importlib.util.find_spec("orjson") is None


class RejectOptionalImport:
    def find_spec(self, fullname, path, target=None):
        if fullname == "orjson":
            raise AssertionError("Unexpected optional import")


sys.meta_path.insert(0, RejectOptionalImport())

logger = importlib.import_module("fastapi_better_logger")

root = Path(logger.__file__).resolve().parent.parent
metadata, = root.glob("fastapi_better_logger-*.dist-info/METADATA")
headers = Parser().parsestr(metadata.read_text(encoding="utf-8"))
assert "standard" in headers.get_all("Provides-Extra", [])
assert not any("orjson" in req.lower() for req in headers.get_all("Requires-Dist", []))
record = logging.makeLogRecord({"msg": "México"})
assert json.loads(logger.AwsFormatter().format(record))["message"] == "México"
