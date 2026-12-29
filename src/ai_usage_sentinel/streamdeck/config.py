"""Strict, dependency-free Stream Deck configuration."""
import tomllib
from pathlib import Path

DEFAULT_LAYOUT = {
    "five_hour": 1, "weekly": 2, "credits": 3,
    "reset_credits": 4, "data_status": 5,
    "brightness": 14, "power": 15,
}
BRIGHTNESS_LEVELS = (10, 35, 65, 100)


def parse_config(document):
    if not isinstance(document, dict) or set(document) - {"streamdeck"}:
        raise ValueError("Unknown configuration section")
    section = document.get("streamdeck", {})
    if not isinstance(section, dict) or set(section) - {
        "brightness", "stale_after_seconds", "layout", "pages", "page_key"
    }:
        raise ValueError("Invalid streamdeck section")
    brightness = section.get("brightness", 35)
    stale = section.get("stale_after_seconds", 180)
    if type(brightness) is not int or brightness not in BRIGHTNESS_LEVELS:
        raise ValueError("Invalid brightness")
    if type(stale) is not int or not 1 <= stale <= 86400:
        raise ValueError("Invalid stale_after_seconds")
    overrides = section.get("layout", {})
    if not isinstance(overrides, dict) or set(overrides) - DEFAULT_LAYOUT.keys():
        raise ValueError("Unknown layout tile")
    layout = DEFAULT_LAYOUT | overrides
    if any(type(key) is not int or not 1 <= key <= 15 for key in layout.values()):
        raise ValueError("Layout keys must be integers from 1 to 15")
    if len(set(layout.values())) != len(layout):
        raise ValueError("Duplicate layout key")
    page_key = section.get("page_key", 11)
    if type(page_key) is not int or not 1 <= page_key <= 15:
        raise ValueError("Invalid page key")
    pages = section.get("pages")
    if pages is None:
        pages = [layout.copy()]
    else:
        if not isinstance(pages, list) or not 1 <= len(pages) <= 16:
            raise ValueError("Expected 1 to 16 pages")
        controls = {name: layout[name] for name in ("brightness", "power")}
        validated = []
        for page in pages:
            if not isinstance(page, dict) or set(page) - (DEFAULT_LAYOUT.keys() - controls.keys()):
                raise ValueError("Invalid page tiles")
            positions = page | controls
            if any(type(key) is not int or not 1 <= key <= 15 for key in positions.values()):
                raise ValueError("Invalid page position")
            if len(set(positions.values())) != len(positions):
                raise ValueError("Duplicate page position")
            if len(pages) > 1 and page_key in positions.values():
                raise ValueError("Navigation key conflicts with page")
            validated.append(positions)
        pages = validated
    return {"brightness": brightness, "stale_after_seconds": stale,
            "layout": layout, "pages": pages, "page_key": page_key}


def load_config(path=None):
    if path is None:
        return parse_config({})
    with Path(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Configuration too large")
    return parse_config(tomllib.loads(raw.decode("utf-8")))
