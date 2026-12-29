import unittest

try:
    from PIL import ImageFont
except ImportError:
    ImageFont = None


@unittest.skipIf(ImageFont is None, "optional Pillow dependency missing")
class RenderingTests(unittest.TestCase):
    def setUp(self):
        from ai_usage_sentinel.streamdeck.renderer import Renderer
        try:
            self.renderer = Renderer()
        except OSError:
            self.skipTest("DejaVu fonts not installed")

    def test_images(self):
        r = self.renderer
        for kind in ("clock", "calendar", "credits", "reset", "sun", "page", "activity"):
            with self.subTest(kind=kind):
                image = r.tile(kind, "LABEL", "123", "FOOTER")
                self.assertEqual(image.size, (72, 72))
                self.assertEqual(image.mode, "RGB")
                self.assertGreater(len(image.getcolors(5184)), 1)
        self.assertEqual(r.power().size, (72, 72))
        self.assertEqual(r.blank().getpixel((0, 0)), (0, 0, 0))

    def test_usage_states(self):
        r = self.renderer
        zero = r.usage("5 HOUR", 0, "WAIT").tobytes()
        missing = r.usage("5 HOUR", None, "WAIT").tobytes()
        full = r.usage("5 HOUR", 100, "WAIT").tobytes()
        self.assertEqual(len({zero, missing, full}), 3)
        for value in (True, -1, 101, float("nan")):
            self.assertEqual(r.usage("5 HOUR", value, "WAIT").tobytes(), missing)

    def test_deterministic(self):
        r = self.renderer
        self.assertEqual(r.usage("WEEKLY", 87, "4d 12h", True).tobytes(),
                         r.usage("WEEKLY", 87, "4d 12h", True).tobytes())
