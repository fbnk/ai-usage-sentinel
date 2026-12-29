"""Generate a documentation contact sheet using synthetic data, without USB."""
import argparse
from pathlib import Path

from PIL import Image
from ai_usage_sentinel.streamdeck.layout import dashboard
from ai_usage_sentinel.streamdeck.renderer import Renderer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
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
    images = dashboard(Renderer(), data, now)
    sheet = Image.new("RGB", (432, 272), (30, 30, 32))
    for index in range(15):
        sheet.paste(images[index], (12 + index % 5 * 84, 16 + index // 5 * 84))
    sheet.save(args.output, format="PNG")


if __name__ == "__main__":
    main()
