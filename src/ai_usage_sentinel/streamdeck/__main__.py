"""Linux Stream Deck command-line entry point."""
import argparse
import logging
import signal
import sys
import threading
import time

from ..display.reader import read_display
from .config import load_config


def main():
    parser = argparse.ArgumentParser(description="Local AI usage Stream Deck display")
    parser.add_argument("--display", required=True, help="Path to exported display JSON")
    parser.add_argument("--config", help="Path to Stream Deck TOML configuration")
    parser.add_argument("--brightness", type=int, choices=(10, 35, 65, 100), default=None)
    parser.add_argument("--stale-after", type=int, default=None)
    parser.add_argument("--font", default="DejaVuSans.ttf")
    parser.add_argument("--bold-font", default="DejaVuSans-Bold.ttf")
    args = parser.parse_args()
    try:
        config = load_config(args.config)
    except (OSError, ValueError, RecursionError):
        parser.error("Invalid Stream Deck configuration")
    brightness = config["brightness"] if args.brightness is None else args.brightness
    stale_after = config["stale_after_seconds"] if args.stale_after is None else args.stale_after
    if stale_after <= 0:
        parser.error("--stale-after must be positive")
    if not sys.platform.startswith("linux"):
        parser.error("--Stream Deck integration currently requires Linux")
    try:
        from .renderer import Renderer
        from .layout import dashboard
        from .controller import Controller
        renderer = Renderer(args.font, args.bold_font)
    except ImportError:
        parser.exit(2, "Install ai-usage-sentinel[streamdeck] first\n")
    except OSError:
        parser.exit(2, "Unable to initialize display fonts or USB dependencies\n")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stop = threading.Event()

    def halt(_signum, _frame):
        stop.set()

    signal.signal(signal.SIGTERM, halt)
    signal.signal(signal.SIGINT, halt)

    def make_page(layout):
        def page(page_brightness):
            return dashboard(renderer, read_display(args.display), time.time(),
                             brightness=page_brightness, stale_after=stale_after,
                             layout=layout)
        return page

    pages = [make_page(layout) for layout in config["pages"]]
    Controller(renderer, pages, brightness=brightness, layout=config["layout"],
               page_key=config["page_key"], page_layouts=config["pages"]).run(
        stop,
        worker_config=(args.display, args.config, args.font, args.bold_font,
                       stale_after),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
