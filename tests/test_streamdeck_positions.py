import unittest

from ai_usage_sentinel.streamdeck.config import parse_config
from ai_usage_sentinel.streamdeck.controller import Controller


class PositionTests(unittest.TestCase):
    def test_controls_follow_layout(self):
        layout = parse_config({"streamdeck": {"layout": {
            "power": 12, "brightness": 13}}})["layout"]
        controller = Controller(None, [lambda brightness: {}], layout=layout)
        controller.event(14)
        self.assertTrue(controller.awake)
        controller.event(12)
        self.assertEqual(controller.brightness, 65)
        controller.event(11)
        self.assertFalse(controller.awake)
        controller.event(12)
        self.assertEqual(controller.brightness, 65)
        controller.event(11)
        self.assertTrue(controller.awake)

    def test_page_collision(self):
        with self.assertRaises(ValueError):
            Controller(None, [lambda b: {}, lambda b: {}],
                       layout={"power": 11})

    def test_rendered_positions(self):
        try:
            from ai_usage_sentinel.streamdeck.layout import dashboard
        except ImportError:
            self.skipTest("Pillow unavailable")
        class Renderer:
            def blank(self): return "blank"
            def usage(self, label, *args, **kwargs): return label
            def tile(self, kind, label, *args, **kwargs): return label
            def power(self): return "POWER"
        layout = parse_config({"streamdeck": {"layout": {
            "five_hour": 2, "weekly": 1, "power": 12,
            "brightness": 13}}})["layout"]
        images = dashboard(Renderer(), {}, 0, layout=layout)
        self.assertEqual(set(images), set(range(15)))
        self.assertEqual(images[0], "WEEKLY")
        self.assertEqual(images[1], "5 HOUR")
        self.assertEqual(images[11], "POWER")
        self.assertEqual(images[12], "LIGHT")
        self.assertEqual(images[13], "blank")
        self.assertEqual(images[14], "blank")
