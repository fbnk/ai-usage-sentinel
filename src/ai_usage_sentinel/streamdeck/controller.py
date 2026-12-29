"""Display control and reconnect loop."""
import logging
import multiprocessing
import time
from queue import Queue, Empty, Full

from .config import parse_config
from .device import DeviceSession, DeviceUnavailable
from .worker import EXPECTED_UNAVAILABLE_EXIT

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
        """Retained in-process interface for existing unit tests and callers."""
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

    def _run_spawned(self, stop, worker_config, retry_seconds, *,
                     worker_target=None, context=None, stop_timeout=2,
                     startup_timeout=30, progress_timeout=45):
        from .worker import worker_main

        context = context or multiprocessing.get_context("spawn")
        worker_target = worker_target or worker_main
        while not stop.is_set():
            parent, child = context.Pipe(duplex=True)
            state = {"page": self.page, "brightness": self.brightness,
                     "awake": self.awake}
            process = context.Process(
                target=worker_target,
                args=(child, *worker_config, state),
                name="ai-usage-sentinel-usb-worker",
                daemon=False,
            )
            try:
                process.start()
            except Exception:
                parent.close()
                child.close()
                raise
            child.close()
            connected = False
            stopping = False
            worker_unavailable = False
            last_progress = time.monotonic()
            try:
                while process.is_alive():
                    if stop.is_set():
                        stopping = True
                        try:
                            parent.send(("stop",))
                        except (BrokenPipeError, EOFError, OSError):
                            pass
                        process.join(timeout=stop_timeout)
                        if process.is_alive():
                            process.terminate()
                            process.join(timeout=stop_timeout)
                        if process.is_alive() and hasattr(process, "kill"):
                            process.kill()
                            process.join()
                        break
                    if time.monotonic() - last_progress > (
                            progress_timeout if connected else startup_timeout):
                        LOG.warning("USB worker made no progress; restarting (pid %s)",
                                    process.pid)
                        break
                    if parent.poll(0.1):
                        try:
                            message = parent.recv()
                        except EOFError:
                            break
                        if message == ("connected",):
                            connected = True
                            last_progress = time.monotonic()
                            LOG.info("Stream Deck connected (worker pid %s)", process.pid)
                        elif (isinstance(message, tuple) and len(message) == 2
                              and message[0] == "unavailable"
                              and isinstance(message[1], str)):
                            worker_unavailable = True
                            LOG.warning("Stream Deck unavailable (%s); retrying",
                                        message[1])
                            break
                        elif message == ("heartbeat",):
                            last_progress = time.monotonic()
                        elif (isinstance(message, tuple) and len(message) == 2
                              and message[0] == "key" and type(message[1]) is int
                              and 0 <= message[1] < 15):
                            self.event(message[1])
                            state = {"page": self.page, "brightness": self.brightness,
                                     "awake": self.awake}
                            try:
                                parent.send(("state", state))
                                last_progress = time.monotonic()
                            except (BrokenPipeError, EOFError, OSError):
                                LOG.warning("USB worker closed its state channel")
                                break
                        else:
                            LOG.warning("Ignoring invalid USB worker message")
                if not stopping:
                    process.join(timeout=stop_timeout)
                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=stop_timeout)
                    if process.is_alive() and hasattr(process, "kill"):
                        process.kill()
                        process.join()
                    if process.exitcode == EXPECTED_UNAVAILABLE_EXIT:
                        if not worker_unavailable and not stop.is_set():
                            LOG.warning(
                                "USB worker reported expected device unavailability "
                                "(exit=%s); retrying", process.exitcode)
                    elif process.exitcode not in (0, None):
                        LOG.warning("USB worker exited unexpectedly (exit=%s); retrying",
                                    process.exitcode)
                    elif not worker_unavailable and connected and not stop.is_set():
                        LOG.warning("USB worker ended; retrying")
                    elif not worker_unavailable and not stop.is_set():
                        LOG.warning("USB worker ended before connecting; retrying")
            finally:
                parent.close()
                child.close()
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=stop_timeout)
                    if process.is_alive() and hasattr(process, "kill"):
                        process.kill()
                        process.join()
                process.close()
            if not stop.is_set():
                stop.wait(retry_seconds)

    def run(self, stop, *, session_factory=DeviceSession, retry_seconds=10,
            worker_config=None):
        if worker_config is not None:
            self._run_spawned(stop, worker_config, retry_seconds)
            return
        from StreamDeck.Transport.Transport import TransportError
        while not stop.is_set():
            try:
                with session_factory() as session:
                    LOG.info("Stream Deck connected")
                    self.connected(session, stop)
            except (DeviceUnavailable, TransportError, OSError):
                LOG.warning("Stream Deck unavailable; retrying")
                stop.wait(retry_seconds)
