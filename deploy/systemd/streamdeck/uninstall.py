"""Remove unchanged staged files; retain identities and journal."""
import argparse
import json
import re
import subprocess
import os
import stat
from pathlib import Path

from install import JOURNAL, TARGETS, UNITS, install_lock, run
from transaction import rollback_file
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
    pending = {}
    for record in records:
        event = record.get("event")
        if event in ("file_intent", "file_created"):
            target = record.get("path")
            if target not in TARGETS:
                raise ValueError("Unexpected installation target")
            fields = pending.setdefault(target, {})
            if event in fields:
                raise ValueError("Duplicate journal event")
            fields[event] = record
        if event == "file_complete":
            target = record.get("path")
            if target not in TARGETS or any(str(entry[0]) == target for entry in completed):
                raise ValueError("Unexpected or duplicate installation target")
            fields = pending.get(target, {})
            intent = fields.get("file_intent", {})
            created = fields.get("file_created", {})
            digest = record.get("sha256")
            mode = record.get("mode")
            device, inode = created.get("device"), created.get("inode")
            if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                    or intent.get("sha256") != digest or mode != 0o644
                    or type(device) is not int or device < 0
                    or type(inode) is not int or inode <= 0):
                raise ValueError("Invalid file ownership record")
            completed.append((Path(target), device, inode, digest, mode))
    if {str(entry[0]) for entry in completed} != set(TARGETS):
        raise ValueError("Incomplete installation targets")
    return list(reversed(completed))


def remove_staged(entries):
    # Only inactive, disabled units may be removed. Never stop an unrelated unit.
    for unit in UNITS:
        state = run("systemctl", "show", "-p", "ActiveState", "--value", unit,
                    capture=True).strip()
        if state != "inactive":
            raise ValueError(f"Unit must be inactive: {unit}")
        state = run("systemctl", "show", "-p", "UnitFileState", "--value", unit,
                    capture=True).strip()
        if state not in ("disabled", "static"):
            raise ValueError(f"Unit must be disabled: {unit}")
    for entry in entries:
        if not entry[0].exists() or not rollback_file(entry, inspect_only=True):
            raise ValueError(f"Missing or modified file requires manual review: {entry[0]}")
    removed = []
    try:
        for entry in entries:
            if not entry[0].exists() or not rollback_file(entry):
                raise ValueError(f"Modified file requires manual review: {entry[0]}")
            removed.append(str(entry[0]))
            print(f"Removed: {entry[0]}", flush=True)
    except BaseException:
        print(f"PARTIAL REMOVAL: {removed!r}; retain journal for manual recovery", flush=True)
        raise
    run("systemctl", "daemon-reload")
    run("udevadm", "control", "--reload-rules")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Conservative staged file removal")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if os.geteuid() != 0:
            raise ValueError("Root required")
        if args.apply:
            with install_lock():
                remove_staged(removal_plan())
            print("Staged files removed; accounts, runtime data and journal retained.")
        else:
            for entry in removal_plan():
                print(f"Review removal candidate: {entry[0]}")
            print("Read-only plan; no files, accounts or services changed.")
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"RESULT: BLOCKED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
