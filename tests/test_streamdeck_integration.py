"""Offline integration of TOML, rendering and device callbacks."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_usage_sentinel.streamdeck.config import load_config
from ai_usage_sentinel.streamdeck.controller import Controller


class IntegrationTests(unittest.TestCase):
    def test_config_render_and_reconnect(self):
        try:
            from ai_usage_sentinel.streamdeck.renderer import Renderer
            from ai_usage_sentinel.streamdeck.layout import dashboard
        except ImportError:
            self.skipTest("Pillow unavailable")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "streamdeck.toml"
            path.write_text("""[streamdeck]
brightness = 35
page_key = 8
[streamdeck.layout]
brightness = 12
power = 13
[[streamdeck.pages]]
five_hour = 1
[[streamdeck.pages]]
weekly = 2
""")
            config = load_config(path)
        renderer = Renderer()
        pages = [lambda b, layout=layout: dashboard(
            renderer, {}, 0, brightness=b, layout=layout)
            for layout in config["pages"]]
        controller = Controller(renderer, pages, brightness=config["brightness"],
                                layout=config["layout"], page_key=config["page_key"],
                                page_layouts=config["pages"])
        blank = renderer.blank().tobytes()
        stop = threading.Event()

        class Session:
            def __init__(self, keys):
                self.deck = self
                self.keys = iter(keys)
                self.frames = {}
                self.brightness = []
            def reset(self):
                pass
            def set_key_callback(self, callback):
                self.callback = callback
            def set_brightness(self, value):
                self.brightness.append(value)
            def set_key_image(self, index, image):
                self.frames[index] = image
            def native(self, image):
                return image.tobytes()
            def check(self):
                key = next(self.keys)
                if key is None:
                    stop.set()
                else:
                    self.callback(self, key, False)
                    self.callback(self, key, True)

        first = Session([7, 11, 12, None])
        # Avoid wall-clock waits when no event is queued.
        from queue import Queue
        class FastQueue(Queue):
            def get(self, *args, **kwargs):
                return super().get(block=False)
        with patch("ai_usage_sentinel.streamdeck.controller.Queue", FastQueue):
            controller.connected(first, stop)
            self.assertEqual(controller.page, 1)
            self.assertEqual(controller.brightness, 65)
            self.assertFalse(controller.awake)
            self.assertEqual(first.brightness, [35, 65, 0])
            self.assertEqual(set(first.frames), set(range(15)))
            self.assertTrue(all(v == blank for v in first.frames.values()))
            stop.clear()
            second = Session([12, None])
            controller.connected(second, stop)
        self.assertEqual(second.brightness, [0, 65])
        self.assertTrue(controller.awake)
        self.assertEqual(controller.page, 1)
        self.assertEqual(second.frames[0], blank)
        self.assertNotEqual(second.frames[1], blank)
        self.assertNotEqual(second.frames[7], blank)
        self.assertNotEqual(second.frames[11], blank)
        self.assertNotEqual(second.frames[12], blank)
        self.assertEqual(second.frames[14], blank)
