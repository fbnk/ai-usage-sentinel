"""Generate a documentation contact sheet using synthetic data, without USB."""
import argparse
from pathlib import Path

from PIL import Image
from ai_usage_sentinel.streamdeck.layout import dashboard
from ai_usage_sentinel.streamdeck.config import load_config
from ai_usage_sentinel.streamdeck.controller import Controller
from ai_usage_sentinel.streamdeck.renderer import Renderer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument('--config', type=Path)
    args = parser.parse_args()
    now = 1800000000
    data = {
        "primary": {"remaining_percent": 78, "duration_minutes": 300,
                    "resets_at": now + 8100},
        "secondary": {"remaining_percent": 64, "duration_minutes": 10080,
                      "resets_at": now + 388800},
        "credits": {"balance": "120", "unlimited": False},
        "reset_credits": 2,
        "last_success": now - 12,
        "status": "ok",
        "failures": 0,
        "ordinary_usage_allowed": True,
    }
    config = load_config(args.config)
    renderer = Renderer()
    pages = [
        lambda brightness, layout=layout: dashboard(
            renderer, data, now, brightness=brightness,
            stale_after=config["stale_after_seconds"], layout=layout)
        for layout in config["pages"]
    ]
    controller = Controller(
        renderer, pages, brightness=config["brightness"],
        layout=config["layout"], page_key=config["page_key"],
        page_layouts=config["pages"])
    for page in range(len(pages)):
        images = controller.images()
        sheet = Image.new("RGB", (432, 272), (30, 30, 32))
        for index in range(15):
            sheet.paste(images[index], (12 + index % 5 * 84, 16 + index // 5 * 84))
        output = args.output if len(pages) == 1 else args.output.with_name(
            f"{args.output.stem}-{page + 1}.png")
        sheet.save(output, format="PNG")
        controller.event(config["page_key"] - 1)


if __name__ == "__main__":
    main()
