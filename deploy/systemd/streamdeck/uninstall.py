"""Inspect staged installation files for conservative removal.

This is a read-only removal plan, not an uninstaller.
"""
import json
import os
import stat
from pathlib import Path

from install import JOURNAL, TARGETS
from staging import check_directory


def removal_plan(path=JOURNAL):
    path = Path(path)
    check_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o077 or info.st_nlink != 1
                or info.st_size > 1024 * 1024):
            raise ValueError("Unsafe installation journal")
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024 or not raw.endswith(b"\n"):
        raise ValueError("Incomplete installation journal")
    records = [json.loads(line) for line in raw.splitlines()]
    if not records or records[0] != {"event": "begin", "schema": 1}:
        raise ValueError("Unsupported installation journal")
    if records[-1] != {"event": "staged"}:
        raise ValueError("Installation requires manual recovery")
    completed = []
    for record in records:
        if record.get("event") == "file_complete":
            target = record.get("path")
            if target not in TARGETS or target in completed:
                raise ValueError("Unexpected or duplicate installation target")
            completed.append(target)
    if set(completed) != set(TARGETS):
        raise ValueError("Incomplete installation targets")
    return list(reversed(completed))


def main():
    try:
        for target in removal_plan():
            print(f"Review removal candidate: {target}")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"RESULT: BLOCKED: {exc}")
        return 1
    print("Read-only plan; no files, accounts or services changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
