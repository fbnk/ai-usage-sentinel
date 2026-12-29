import tempfile
import unittest
from pathlib import Path

from ai_usage_sentinel.streamdeck.config import DEFAULT_LAYOUT, load_config, parse_config


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(load_config()["layout"], DEFAULT_LAYOUT)
        self.assertEqual(load_config()["brightness"], 35)
        self.assertEqual(load_config()["stale_after_seconds"], 180)

    def test_overrides(self):
        config = parse_config({"streamdeck": {
            "brightness": 65, "stale_after_seconds": 300,
            "layout": {"five_hour": 2, "weekly": 1}}})
        self.assertEqual(config["layout"]["five_hour"], 2)
        self.assertEqual(config["layout"]["weekly"], 1)
        self.assertEqual(config["brightness"], 65)
        self.assertEqual(config["stale_after_seconds"], 300)
        self.assertEqual(DEFAULT_LAYOUT["five_hour"], 1)

    def test_invalid(self):
        for section in (
            {"brightness": True}, {"brightness": 20},
            {"stale_after_seconds": False}, {"stale_after_seconds": 0},
            {"stale_after_seconds": 86401}, {"layout": {"power": 1}},
            {"layout": {"power": 16}}, {"layout": {"power": True}},
            {"layout": {"unknown": 8}}, {"layout": []}, {"unknown": 1},
        ):
            with self.subTest(section=section), self.assertRaises(ValueError):
                parse_config({"streamdeck": section})
        with self.assertRaises(ValueError):
            parse_config({"unknown": {}})

    def test_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text("[streamdeck]\nbrightness = 10\n")
            self.assertEqual(load_config(path)["brightness"], 10)
            path.write_text("[broken")
            with self.assertRaises(ValueError):
                load_config(path)
            path.write_bytes(b" " * 65537)
            with self.assertRaises(ValueError):
                load_config(path)
            path.unlink()
            with self.assertRaises(OSError):
                load_config(path)
