import unittest
from ai_usage_sentinel.streamdeck.config import parse_config
from ai_usage_sentinel.streamdeck.controller import Controller


class PageTests(unittest.TestCase):
    def test_default(self):
        config = parse_config({})
        self.assertEqual(config["pages"], [config["layout"]])

    def test_pages(self):
        config = parse_config({"streamdeck": {
            "page_key": 12, "pages": [{"five_hour": 1}, {"weekly": 1}]}})
        self.assertEqual(config["pages"][1], {"weekly": 1, "brightness": 14, "power": 15})
        controller = Controller(None, [lambda b: {}, lambda b: {}],
                                page_key=12, page_layouts=config["pages"])
        controller.event(10)
        self.assertEqual(controller.page, 0)
        controller.event(11)
        self.assertEqual(controller.page, 1)
        controller.event(14)
        controller.event(11)
        self.assertEqual(controller.page, 1)
        controller.event(14)
        controller.event(11)
        self.assertEqual(controller.page, 0)

    def test_invalid_pages(self):
        for section in (
            {"pages": []}, {"pages": [{}]*17},
            {"pages": [{"power": 1}]},
            {"pages": [{"weekly": 14}]},
            {"pages": [{"weekly": True}]},
            {"pages": [{"weekly": 11}, {}]},
            {"pages": [{"weekly": 1, "credits": 1}]},
            {"page_key": True}, {"page_key": 16},
        ):
            with self.subTest(section=section), self.assertRaises(ValueError):
                parse_config({"streamdeck": section})
