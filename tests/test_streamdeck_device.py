import unittest
from ai_usage_sentinel.streamdeck.device import DeviceSession, DeviceUnavailable


class FakeDeck:
    def __init__(self, keys=15):
        self.keys = keys
        self.closed = False
        self.fail_reset = False

    def open(self): pass
    def is_visual(self): return True
    def key_count(self): return self.keys
    def key_image_format(self): return {"size": (72, 72)}
    def set_key_callback(self, callback): pass
    def reset(self):
        if self.fail_reset:
            raise OSError("disconnected")
    def close(self): self.closed = True


class DeviceTests(unittest.TestCase):
    def test_disconnect_and_cleanup(self):
        deck = FakeDeck()
        identity = [("usb",)]
        with self.assertRaises(DeviceUnavailable):
            with DeviceSession(lambda: [deck], lambda: tuple(identity)) as session:
                session.check()
                identity.clear()
                deck.fail_reset = True
                session.check()
        self.assertTrue(deck.closed)

    def test_unsupported(self):
        deck = FakeDeck(6)
        with self.assertRaises(DeviceUnavailable):
            with DeviceSession(lambda: [deck], lambda: ("usb",)):
                self.fail("unsupported device accepted")
        self.assertTrue(deck.closed)

    def test_ambiguous(self):
        for devices in ([], [FakeDeck(), FakeDeck()]):
            with self.assertRaises(DeviceUnavailable):
                with DeviceSession(lambda: devices, lambda: ("usb",)):
                    self.fail("ambiguous device selection")

    def test_normal_cleanup(self):
        deck = FakeDeck()
        with DeviceSession(lambda: [deck], lambda: ("usb",)) as session:
            session.check()
        self.assertTrue(deck.closed)
