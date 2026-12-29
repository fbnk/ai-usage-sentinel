"""One-connection Stream Deck worker. Imported by a fresh spawned interpreter."""
import logging
import threading
import time

from .device import DeviceSession

LOG = logging.getLogger(__name__)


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


def worker_main(channel, display_path, config_path, font, bold_font,
                stale_after, initial_state, session_factory=DeviceSession):
    """Own one HIDAPI lifetime; exit on disconnect so the parent can respawn."""
    from .config import load_config
    from .renderer import Renderer, LAVENDER
    from .layout import dashboard
    from ..display.reader import read_display

    config = load_config(config_path)
    pages_config = config["pages"]
    if not valid_state(initial_state, len(pages_config)):
        raise ValueError("invalid initial display state")
    state = dict(initial_state)
    renderer = Renderer(font, bold_font)
    pages = []
    for layout in pages_config:
        def make_page(page_layout):
            return lambda brightness: dashboard(
                renderer, read_display(display_path), time.time(),
                brightness=brightness, stale_after=stale_after,
                layout=page_layout)
        pages.append(make_page(layout))

    send_lock = threading.Lock()
    awaiting_parent = threading.Event()
    control_keys = {config["layout"]["power"] - 1,
                    config["layout"]["brightness"] - 1}
    if len(pages) > 1:
        control_keys.add(config["page_key"] - 1)

    def receive_parent_state():
        nonlocal state
        while awaiting_parent.is_set():
            if not channel.poll(0.1):
                continue
            message = channel.recv()
            if message == ("stop",):
                return False
            if (isinstance(message, tuple) and len(message) == 2
                    and message[0] == "state"
                    and valid_state(message[1], len(pages))):
                state = dict(message[1])
                awaiting_parent.clear()
                return True
        return True

    with session_factory() as session:
        deck = session.deck
        deck.reset()

        def callback(_deck, key, pressed):
            if pressed and type(key) is int and key in control_keys:
                awaiting_parent.set()
                try:
                    with send_lock:
                        channel.send(("key", key))
                except (BrokenPipeError, EOFError, OSError):
                    awaiting_parent.clear()

        deck.set_key_callback(callback)
        with send_lock:
            channel.send(("connected",))
        previous = {}
        last_brightness = None
        while True:
            if not receive_parent_state():
                return
            session.check()
            if not receive_parent_state():
                return
            brightness = state["brightness"] if state["awake"] else 0
            if brightness != last_brightness:
                if not receive_parent_state():
                    return
                deck.set_brightness(brightness)
                last_brightness = brightness
            images = ({i: renderer.blank() for i in range(15)}
                      if not state["awake"] else pages[state["page"]](state["brightness"]))
            if state["awake"] and len(pages) > 1:
                images[config["page_key"] - 1] = renderer.tile(
                    "page", "PAGE", f'{state["page"] + 1}/{len(pages)}',
                    "PRESS", LAVENDER, label_y=31.5)
            for index, image in images.items():
                if not receive_parent_state():
                    return
                pixels = image.tobytes()
                if previous.get(index) != pixels:
                    deck.set_key_image(index, session.native(image))
                    previous[index] = pixels
            if channel.poll(1.0):
                message = channel.recv()
                if message == ("stop",):
                    return
                if (isinstance(message, tuple) and len(message) == 2
                        and message[0] == "state"
                        and valid_state(message[1], len(pages))):
                    state = dict(message[1])
                    awaiting_parent.clear()
                    previous.clear()
