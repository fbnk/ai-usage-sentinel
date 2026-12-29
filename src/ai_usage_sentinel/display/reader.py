"""Bounded, read-only display payload reader."""
import json
import os
import stat
from ..models import balance


def validate(data):
    def require(condition):
        if not condition:
            raise ValueError("invalid display payload")

    def nullable_int(value, maximum):
        return value is None or type(value) is int and 0 <= value <= maximum

    def nullable_bool(value):
        return value is None or type(value) is bool

    require(isinstance(data, dict))
    require(set(data) == {"schema_version", "primary", "secondary", "credits",
                         "reset_credits", "ordinary_usage_allowed", "status",
                         "last_success", "failures"})
    require(type(data["schema_version"]) is int and data["schema_version"] == 1)
    for name in ("primary", "secondary"):
        window = data[name]
        require(isinstance(window, dict) and set(window) ==
                {"remaining_percent", "duration_minutes", "resets_at"})
        percent = window["remaining_percent"]
        require(percent is None or type(percent) in (int, float) and 0 <= percent <= 100)
        require(nullable_int(window["duration_minutes"], 253402300799))
        require(nullable_int(window["resets_at"], 253402300799))
    credits = data["credits"]
    require(isinstance(credits, dict) and set(credits) ==
            {"balance", "has_credits", "unlimited"})
    require(credits["balance"] is None or
            isinstance(credits["balance"], str) and balance(credits["balance"]) is not None)
    require(nullable_bool(credits["has_credits"]) and nullable_bool(credits["unlimited"]))
    require(nullable_int(data["reset_credits"], 253402300799))
    require(nullable_bool(data["ordinary_usage_allowed"]))
    require(data["status"] in (None, "ok", "error"))
    stamp = data["last_success"]
    require(stamp is None or type(stamp) in (int, float) and 0 <= stamp <= 253402300799)
    require(type(data["failures"]) is int and 0 <= data["failures"] <= 30)
    require(data["status"] != "ok" or stamp is not None and data["failures"] == 0)
    return data


def read_display(path):
    """Invalid or absent input becomes unavailable, never zero usage."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
                return {}
            raw = stream.read(65537)
        if len(raw) > 65536:
            return {}
        return validate(json.loads(raw))
    except (OSError, ValueError, TypeError, RecursionError):
        return {}
