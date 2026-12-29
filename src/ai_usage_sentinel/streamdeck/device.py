"""Device selection and cleanup, with no USB access at import time."""
import logging
from pathlib import Path

LOG = logging.getLogger(__name__)


class DeviceUnavailable(RuntimeError):
    pass


def enumerate_devices():
    from StreamDeck.DeviceManager import DeviceManager
    return DeviceManager().enumerate()


def usb_identity(root=Path("/sys/bus/usb/devices")):
    """Track Elgato USB topology, including re-enumeration while dark."""
    devices = []
    for path in root.iterdir():
        try:
            if (path / "idVendor").read_text().strip() != "0fd9":
                continue
            devices.append((path.name,
                            (path / "idProduct").read_text().strip(),
                            (path / "busnum").read_text().strip(),
                            (path / "devnum").read_text().strip()))
        except OSError:
            continue
    return tuple(sorted(devices))


class DeviceSession:
    def __init__(self, enumerate_fn=enumerate_devices, identity_fn=usb_identity):
        self.enumerate_fn = enumerate_fn
        self.identity_fn = identity_fn
        self.deck = None
        self.identity = None

    def __enter__(self):
        before = self.identity_fn()
        devices = self.enumerate_fn()
        if not devices:
            raise DeviceUnavailable("No Stream Deck detected")
        if len(devices) > 1:
            raise DeviceUnavailable("Multiple Stream Deck devices detected")
        self.deck = devices[0]
        try:
            self.deck.open()
            if (not self.deck.is_visual() or self.deck.key_count() != 15
                    or tuple(self.deck.key_image_format()["size"]) != (72, 72)):
                raise DeviceUnavailable("Unsupported Stream Deck layout")
            self.identity = self.identity_fn()
            if not self.identity or self.identity != before:
                raise DeviceUnavailable("USB topology changed during connection")
            return self
        except BaseException:
            self.close()
            raise

    def check(self):
        if self.deck is None or self.identity_fn() != self.identity:
            raise DeviceUnavailable("Stream Deck USB connection changed")

    def native(self, image):
        from StreamDeck.ImageHelpers import PILHelper
        return PILHelper.to_native_format(self.deck, image)

    def close(self):
        deck, self.deck = self.deck, None
        if deck is None:
            return
        for action in (lambda: deck.set_key_callback(None), deck.reset, deck.close):
            try:
                action()
            except Exception:
                LOG.debug("Device cleanup operation failed")

    def __exit__(self, exc_type, exc, traceback):
        self.close()
        return False
