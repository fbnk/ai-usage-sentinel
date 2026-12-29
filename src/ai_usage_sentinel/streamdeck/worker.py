"""One-connection Stream Deck worker. Imported by a fresh spawned interpreter."""
import logging
import time
from queue import Queue, Empty, Full

from .device import DeviceSession, DeviceUnavailable

LOG = logging.getLogger(__name__)
EXPECTED_UNAVAILABLE_EXIT = 75


def valid_state(value, page_count):
    return (
        isinstance(value, dict)
        and set(value) == {"page", "brightness", "awake"}
        and type(value["page"]) is int
        and 0 <= value["page"] < page_count
        and type(value["brightness"]) is int
        and value["brightness"] in (10, 35, 65, 100)
        and type(value["awake"]) is bool
    )


def _worker_main(channel, display_path, config_path, font, bold_font,
                stale_after, initial_state, session_factory=DeviceSession,
                renderer_factory=None, dashboard_fn=None, display_reader=None,
                page_color=None):
    """Own one HIDAPI lifetime; exit on disconnect so the parent can respawn."""
    from .config import load_config

    if (renderer_factory is None or dashboard_fn is None
            or display_reader is None or page_color is None):
        from .renderer import Renderer, LAVENDER
        from .layout import dashboard
        from ..display.reader import read_display
        renderer_factory = renderer_factory or Renderer
        dashboard_fn = dashboard_fn or dashboard
        display_reader = display_reader or read_display
        page_color = page_color or LAVENDER

    config = load_config(config_path)
    pages_config = config["pages"]
    if not valid_state(initial_state, len(pages_config)):
        raise ValueError("invalid initial display state")
    state = dict(initial_state)
    renderer = renderer_factory(font, bold_font)
    pages = []
    for layout in pages_config:
        def make_page(page_layout):
            return lambda brightness: dashboard_fn(
                renderer, display_reader(display_path), time.time(),
                brightness=brightness, stale_after=stale_after,
                layout=page_layout)
        pages.append(make_page(layout))

    events = Queue(maxsize=32)
    control_keys = {config["layout"]["power"] - 1,
                    config["layout"]["brightness"] - 1}
    if len(pages) > 1:
        control_keys.add(config["page_key"] - 1)

    with session_factory() as session:
        deck = session.deck
        deck.reset()

        def callback(_deck, key, pressed):
            if pressed and type(key) is int and key in control_keys:
                try:
                    events.put_nowait(key)
                except Full:
                    # Never block the HID callback or grow the IPC backlog.
                    pass

        deck.set_key_callback(callback)
        channel.send(("connected",))
        previous = {}
        last_brightness = None
        while True:
            session.check()
            brightness = state["brightness"] if state["awake"] else 0
            if brightness != last_brightness:
                deck.set_brightness(brightness)
                last_brightness = brightness
            images = ({i: renderer.blank() for i in range(15)}
                      if not state["awake"] else pages[state["page"]](state["brightness"]))
            if state["awake"] and len(pages) > 1:
                images[config["page_key"] - 1] = renderer.tile(
                    "page", "PAGE", f'{state["page"] + 1}/{len(pages)}',
                    "PRESS", page_color, label_y=31.5)
            for index, image in images.items():
                pixels = image.tobytes()
                if previous.get(index) != pixels:
                    deck.set_key_image(index, session.native(image))
                    previous[index] = pixels
            try:
                key = events.get(timeout=1.0)
            except Empty:
                key = None

            # Stop is checked after each bounded queue wait. If a native HID
            # call hangs, the supervisor's progress watchdog kills this worker.
            if channel.poll(0):
                message = channel.recv()
                if message == ("stop",):
                    return

            if key is not None:
                # The main thread is the only IPC sender for keys. One key
                # may be in flight; the parent must ACK before the next key.
                channel.send(("key", key))
                deadline = time.monotonic() + 2.0
                acknowledged = False
                while time.monotonic() < deadline:
                    remaining = deadline - time.monotonic()
                    if not channel.poll(min(0.1, remaining)):
                        continue
                    message = channel.recv()
                    if message == ("stop",):
                        return
                    if (isinstance(message, tuple) and len(message) == 2
                            and message[0] == "state"
                            and valid_state(message[1], len(pages))):
                        state = dict(message[1])
                        previous.clear()
                        acknowledged = True
                        break
                if not acknowledged:
                    raise RuntimeError("Supervisor did not acknowledge Stream Deck key")

            channel.send(("heartbeat",))



def worker_main(channel, display_path, config_path, font, bold_font,
                stale_after, initial_state, session_factory=DeviceSession,
                renderer_factory=None, dashboard_fn=None, display_reader=None,
                page_color=None):
    """Run one worker; report expected USB absence without a child traceback."""
    try:
        return _worker_main(
            channel, display_path, config_path, font, bold_font, stale_after,
            initial_state, session_factory=session_factory,
            renderer_factory=renderer_factory, dashboard_fn=dashboard_fn,
            display_reader=display_reader, page_color=page_color)
    except DeviceUnavailable as exc:
        # The reserved exit status survives a parent that misses the IPC event.
        reason = str(exc) or "Stream Deck unavailable"
        LOG.warning("Stream Deck unavailable: %s", reason)
        try:
            channel.send(("unavailable", reason))
        except (BrokenPipeError, EOFError, OSError):
            pass
        raise SystemExit(EXPECTED_UNAVAILABLE_EXIT)
