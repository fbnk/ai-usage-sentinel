import unittest
from ai_usage_sentinel.streamdeck.controller import Controller


class ControllerTests(unittest.TestCase):
    def test_controls(self):
        c = Controller(None, [lambda b: {}, lambda b: {}])
        c.event(10)
        self.assertEqual(c.page, 1)
        c.event(13)
        self.assertEqual(c.brightness, 65)
        c.event(14)
        self.assertFalse(c.awake)
        c.event(10)
        c.event(13)
        self.assertEqual(c.page, 1)
        self.assertEqual(c.brightness, 65)
        c.event(14)
        self.assertTrue(c.awake)
        c.event(10)
        self.assertEqual(c.page, 0)

    def test_single_page(self):
        c = Controller(None, [lambda b: {}], brightness=100)
        c.event(10)
        self.assertEqual(c.page, 0)
        c.event(13)
        self.assertEqual(c.brightness, 10)

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            Controller(None, [])
        with self.assertRaises(ValueError):
            Controller(None, [lambda b: {}], brightness=0)
