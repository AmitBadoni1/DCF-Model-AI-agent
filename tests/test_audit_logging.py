from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app.core.audit_log import append_jsonl_log


class AuditLoggingTests(unittest.TestCase):
    def test_append_jsonl_log_writes_timestamped_record(self):
        root = Path("data_cache") / "test_logs" / str(uuid4())
        try:
            with patch("app.core.audit_log.settings") as settings:
                settings.data_cache_dir = root
                append_jsonl_log("example", {"event": "request", "provider": "alphavantage"})

            log_path = root / "logs" / "example.jsonl"
            record = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(record["event"], "request")
            self.assertEqual(record["provider"], "alphavantage")
            self.assertIn("timestamp", record)
        finally:
            if root.exists():
                shutil.rmtree(root)


if __name__ == "__main__":
    unittest.main()
