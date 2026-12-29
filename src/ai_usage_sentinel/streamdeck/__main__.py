"""Linux Stream Deck command-line entry point."""
import argparse
import logging
import signal
import sys
import threading
import time

from ..display.reader import read_display


def main():
    parser = argparse.ArgumentParser(description="Local AI usage Stream Deck display")
    parser.add_argument("--display", required=True, help="Path to exported display JSON")
    parser.add_argument("--brightness", type=int, choices=(10, 35, 65, 100), default=35)
    parser.add_argument("--stale-after", type=int, default=180)
    parser.add_argument("--font", default="DejaVuSans.ttf")
    parser.add_argument("--bold-font", default="DejaVuSans-Bold.ttf")
    args = parser.parse_args()
    if args.stale_after <= 0:
        parser.error("--stale-after must be positive")
    if not sys.platform.startswith("linux"):
        parser.error("Stream Deck integration currently requires Linux")
    try:
        from StreamDeck.DeviceManager import DeviceManager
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
    def page(brightness):
        return dashboard(renderer, read_display(args.display), time.time(),
                         brightness=brightness, stale_after=args.stale_after)
    Controller(renderer, [page], brightness=args.brightness).run(stop)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
