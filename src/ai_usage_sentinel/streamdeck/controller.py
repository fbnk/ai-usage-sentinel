"""Display control and reconnect loop."""
import logging
from queue import Queue, Empty, Full
import time

from .config import parse_config
from .device import DeviceSession, DeviceUnavailable

LOG = logging.getLogger(__name__)
LEVELS = (10, 35, 65, 100)


class Controller:
    def __init__(self, renderer, pages, *, brightness=35, layout=None, page_key=11, page_layouts=None):
        if not pages or brightness not in LEVELS:
            raise ValueError("invalid controller configuration")
        layout = parse_config({"streamdeck": {"layout": layout or {}}})["layout"]
        self.power_key = layout["power"] - 1
        self.light_key = layout["brightness"] - 1
        if type(page_key) is not int or not 1 <= page_key <= 15:
            raise ValueError("invalid page key")
        self.page_key = page_key - 1
        if page_layouts is None:
            page_layouts = [layout] * len(pages)
        if len(page_layouts) != len(pages):
            raise ValueError("page layout count mismatch")
        if len(pages) > 1 and any(page_key in p.values() for p in page_layouts):
            raise ValueError("page key conflicts with layout")
        self.renderer = renderer
        self.pages = tuple(pages)
        self.brightness = brightness
        self.page = 0
        self.awake = True

    def event(self, key):
        if key == self.power_key:
            self.awake = not self.awake
        elif self.awake and key == self.light_key:
            self.brightness = LEVELS[(LEVELS.index(self.brightness)+1) % len(LEVELS)]
        elif self.awake and key == self.page_key and len(self.pages) > 1:
            self.page = (self.page+1) % len(self.pages)

    def images(self):
        if not self.awake:
            return {i: self.renderer.blank() for i in range(15)}
        images = self.pages[self.page](self.brightness)
        if len(self.pages) > 1:
            from .renderer import LAVENDER
            images[self.page_key] = self.renderer.tile(
                "page", "PAGE", f"{self.page+1}/{len(self.pages)}",
                "PRESS", LAVENDER, label_y=31.5)
        return images

    def connected(self, session, stop):
        deck = session.deck
        events = Queue(maxsize=32)

        def callback(_deck, key, pressed):
            if pressed and (key in (self.light_key, self.power_key) or
                            (len(self.pages) > 1 and key == self.page_key)):
                try:
                    events.put_nowait(key)
                except Full:
                    pass

        deck.reset()
        deck.set_key_callback(callback)
        previous = {}
        last_brightness = None
        while not stop.is_set():
            session.check()
            brightness = self.brightness if self.awake else 0
            if brightness != last_brightness:
                deck.set_brightness(brightness)
                last_brightness = brightness
            for index, image in self.images().items():
                pixels = image.tobytes()
                if previous.get(index) != pixels:
                    deck.set_key_image(index, session.native(image))
                    previous[index] = pixels
            try:
                self.event(events.get(timeout=1))
            except Empty:
                pass

    def run(self, stop, *, session_factory=DeviceSession, retry_seconds=10):
        from StreamDeck.Transport.Transport import TransportError
        while not stop.is_set():
            try:
                with session_factory() as session:
                    LOG.info("Stream Deck connected")
                    self.connected(session, stop)
            except (DeviceUnavailable, TransportError, OSError):
                LOG.warning("Stream Deck unavailable; retrying")
                stop.wait(retry_seconds)
