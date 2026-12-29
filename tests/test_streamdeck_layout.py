import unittest

try:
    from ai_usage_sentinel.streamdeck.layout import dashboard, freshness, countdown
except ModuleNotFoundError as exc:
    if exc.name != "PIL":
        raise
    dashboard = None


class RecordingRenderer:
    def blank(self): return ("blank",)
    def usage(self, *args, **kwargs): return args
    def tile(self, *args, **kwargs): return args
    def power(self): return ("power",)


@unittest.skipIf(dashboard is None, "optional Pillow dependency missing")
class LayoutTests(unittest.TestCase):
    def test_partial(self):
        data = dict(last_success=1000, status="ok", failures=0,
                    ordinary_usage_allowed=True,
                    primary=dict(duration_minutes=300, remaining_percent=0),
                    credits=dict(has_credits=False), reset_credits=0)
        images = dashboard(RecordingRenderer(), data, 1001)
        self.assertEqual(len(images), 15)
        self.assertEqual(images[0][1], 0)
        self.assertIsNone(images[1][1])
        self.assertEqual(images[2][2], "--")
        self.assertEqual(images[3][2], 0)
        self.assertEqual(images[4][2], "FRESH")
        self.assertEqual(images[10], ("blank",))

    def test_freshness(self):
        data = dict(last_success=1000, status="ok", failures=0,
                    ordinary_usage_allowed=False)
        self.assertEqual(freshness(data, 1001)[0], "LIMIT")
        self.assertEqual(freshness(data, 1181)[0], "STALE")
        self.assertEqual(freshness(data, 990)[0], "CHECK")
        self.assertEqual(freshness({}, 1000)[0], "NO DATA")
        data.update(status="error", failures=1)
        self.assertEqual(freshness(data, 1001)[0], "CHECK")

    def test_countdown(self):
        self.assertEqual(countdown(None, 1000), "--")
        self.assertEqual(countdown(1000, 1000), "WAIT")
        self.assertEqual(countdown(1061, 1000), "0h 02m")
