"""Default AI dashboard, independent of physical devices."""
import math
from decimal import Decimal
from ..models import balance
from .config import DEFAULT_LAYOUT
from .renderer import GRAY, GREEN, AMBER, RED


def countdown(timestamp, now):
    if type(timestamp) not in (int, float) or not 0 <= timestamp <= 253402300799:
        return "--"
    if timestamp <= now:
        return "WAIT"
    minutes = math.ceil((timestamp-now)/60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h" if days else f"{hours}h {minutes:02d}m"


def freshness(data, now, stale_after=180):
    stamp = data.get("last_success")
    if type(stamp) not in (int, float) or not 0 <= stamp <= 253402300799:
        return "NO DATA", GRAY, "--"
    age = now-stamp
    footer = f"{max(0, int(age))}s AGO"
    if age < -5:
        return "CHECK", AMBER, "--"
    if age > stale_after:
        return "STALE", AMBER, footer
    if data.get("status") != "ok" or data.get("failures") != 0:
        return "CHECK", AMBER, footer
    if data.get("ordinary_usage_allowed") is False:
        return "LIMIT", AMBER, footer
    if data.get("ordinary_usage_allowed") is not True:
        return "CHECK", AMBER, footer
    return "FRESH", GREEN, footer


def dashboard(renderer, data, now, *, brightness=35, stale_after=180, layout=None):
    """Return images for a validated 15-key layout."""
    layout = DEFAULT_LAYOUT if layout is None else layout
    status, color, footer = freshness(data, now, stale_after)
    images = {i: renderer.blank() for i in range(15)}
    usable = status in ("FRESH", "LIMIT") or (
        status == "CHECK" and data.get("status") == "ok"
        and data.get("failures") == 0 and footer != "--")
    for index, name, label, duration in (
        (0, "primary", "5 HOUR", 300),
        (1, "secondary", "WEEKLY", 10080),
    ):
        window = data.get(name) or {}
        valid = usable and window.get("duration_minutes") == duration
        images[index] = renderer.usage(
            label, window.get("remaining_percent") if valid else None,
            countdown(window.get("resets_at"), now) if valid else "NO DATA",
            weekly=index == 1)
    credits = data.get("credits") or {}
    value, credit_color = "--", GRAY
    if usable:
        if credits.get("unlimited") is True:
            value, credit_color = "UNLIM", AMBER
        elif balance(credits.get("balance")) is not None:
            number = Decimal(credits["balance"])
            value = format(number, ".0f")
            credit_color = AMBER if number > 0 else GRAY
    images[2] = renderer.tile("credits", "CREDITS", value, "BALANCE",
                              credit_color, value_size=22)
    count = data.get("reset_credits")
    known = usable and type(count) is int and 0 <= count <= 253402300799
    images[3] = renderer.tile("reset", "RESETS", count if known else "--",
                              "AVAILABLE", AMBER if known and count > 0 else GRAY,
                              value_size=22)
    images[4] = renderer.tile("activity", "AI DATA", status, footer, color)
    images[13] = renderer.tile("sun", "LIGHT", f"{brightness}%", "PRESS", AMBER)
    images[14] = renderer.power()
    result = {i: renderer.blank() for i in range(15)}
    for name, position in DEFAULT_LAYOUT.items():
        if name in layout:
            result[layout[name]-1] = images[position-1]
    return result
