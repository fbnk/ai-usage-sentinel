"""Display control and reconnect loop."""
import logging
from queue import Queue, Empty, Full
import time

from .device import DeviceSession, DeviceUnavailable

LOG = logging.getLogger(__name__)
LEVELS = (10, 35, 65, 100)


class Controller:
    def __init__(self, renderer, pages, *, brightness=35):
        if not pages or brightness not in LEVELS:
            raise ValueError("invalid controller configuration")
        self.renderer = renderer
        self.pages = tuple(pages)
        self.brightness = brightness
        self.page = 0
        self.awake = True

    def event(self, key):
        if key == 14:
            self.awake = not self.awake
        elif self.awake and key == 13:
            self.brightness = LEVELS[(LEVELS.index(self.brightness)+1) % len(LEVELS)]
        elif self.awake and key == 10 and len(self.pages) > 1:
            self.page = (self.page+1) % len(self.pages)

    def images(self):
        if not self.awake:
            return {i: self.renderer.blank() for i in range(15)}
        images = self.pages[self.page](self.brightness)
        if len(self.pages) > 1:
            from .renderer import LAVENDER
            images[10] = self.renderer.tile(
                "page", "PAGE", f"{self.page+1}/{len(self.pages)}",
                "PRESS", LAVENDER, label_y=31.5)
        return images

    def connected(self, session, stop):
        deck = session.deck
        events = Queue(maxsize=32)

        def callback(_deck, key, pressed):
            if pressed and key in (10, 13, 14):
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
