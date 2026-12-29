import json
import stat
import tempfile
import time
import unittest
from pathlib import Path

from ai_usage_sentinel.display.models import project
from ai_usage_sentinel.display.exporter import export
from ai_usage_sentinel.models import normalize
from ai_usage_sentinel.storage import Storage


class DisplayTests(unittest.TestCase):
    def state(self):
        now = time.time()
        snapshot = normalize({
            "rateLimits": {
                "primary": {"usedPercent": 100, "windowDurationMins": 300},
                "credits": {"hasCredits": False},
            },
            "rateLimitResetCredits": {"availableCount": 0},
        })
        return dict(schema_version=1, snapshot=snapshot, last_success=now,
                    last_attempt=now, failures=0, status="ok", error=None)

    def test_missing_state(self):
        data = project(None)
        self.assertIsNone(data["last_success"])
        self.assertIsNone(data["primary"]["remaining_percent"])

    def test_zero_and_missing(self):
        data = project(self.state())
        self.assertEqual(data["primary"]["remaining_percent"], 0)
        self.assertIsNone(data["secondary"]["remaining_percent"])
        self.assertIsNone(data["credits"]["balance"])
        self.assertEqual(data["reset_credits"], 0)
        self.assertNotIn("snapshot", data)
        self.assertNotIn("limit_groups", data)

    def test_error_preserves_values(self):
        state = self.state()
        state.update(status="error", error="timeout", failures=1)
        data = project(state)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["primary"]["remaining_percent"], 0)

    def test_export_permissions_and_invalid_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "snapshot.json"
            target = Path(directory) / "display.json"
            Storage(source).save(self.state())
            export(source, target)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
            export(source, target, shared=True)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
            before = target.read_bytes()
            source.write_text("{invalid")
            with self.assertRaises(ValueError):
                export(source, target)
            self.assertEqual(target.read_bytes(), before)
            self.assertEqual(json.loads(before)["reset_credits"], 0)

    def test_same_path_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "snapshot.json"
            with self.assertRaises(ValueError):
                export(source, source)
