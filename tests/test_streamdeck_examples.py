import unittest
from pathlib import Path
from ai_usage_sentinel.streamdeck.config import DEFAULT_LAYOUT, load_config


class ExampleTests(unittest.TestCase):
    def test_examples(self):
        root = Path(__file__).resolve().parents[1] / "integrations" / "streamdeck"
        default = load_config(root / "config.example.toml")
        self.assertEqual(default["pages"], [DEFAULT_LAYOUT])
        multi = load_config(root / "config.multipage.example.toml")
        self.assertEqual(len(multi["pages"]), 2)
        self.assertEqual(multi["page_key"], 11)
        self.assertEqual(multi["pages"][0]["five_hour"], 1)
        self.assertEqual(multi["pages"][1]["credits"], 1)
        for page in multi["pages"]:
            self.assertEqual(page["brightness"], 14)
            self.assertEqual(page["power"], 15)
