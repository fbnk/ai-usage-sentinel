import json
import tempfile
import unittest
from pathlib import Path
from ai_usage_sentinel.display.models import project
from ai_usage_sentinel.display.reader import read_display


class ReaderTests(unittest.TestCase):
    def test_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "display.json"
            self.assertEqual(read_display(path), {})
            data = project(None)
            path.write_text(json.dumps(data))
            self.assertEqual(read_display(path), data)
            for raw in ("[]", "{", "null", "x"*65537):
                path.write_text(raw)
                self.assertEqual(read_display(path), {})
            data["primary"]["remaining_percent"] = True
            path.write_text(json.dumps(data))
            self.assertEqual(read_display(path), {})
            path.unlink()
            path.symlink_to("/dev/null")
            self.assertEqual(read_display(path), {})
