"""Remove unchanged staged files; retain identities and journal."""
import argparse
import json
import re
import subprocess
import os
import stat
from pathlib import Path

from install import JOURNAL, TARGETS, UNITS, install_lock, run
from transaction import Journal, rollback_file

REMOVAL = JOURNAL.with_name('ai-usage-sentinel-streamdeck-removal.jsonl')
from staging import check_directory


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate journal field")
        result[key] = value
    return result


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
    records = [json.loads(line, object_pairs_hook=unique_fields) for line in raw.splitlines()]
    if (not records or records[0] != {"event": "begin", "schema": 1}
            or type(records[0]["schema"]) is not int):
        raise ValueError("Unsupported installation journal")
    if records[-1] != {"event": "staged"}:
        raise ValueError("Installation requires manual recovery")
    completed = []
    index = 1
    def take(event, keys):
        nonlocal index
        if index >= len(records):
            raise ValueError("Truncated journal")
        record = records[index]
        index += 1
        if not isinstance(record, dict) or set(record) != {"event", *keys} or record["event"] != event:
            raise ValueError("Unexpected journal event or fields")
        return record
    for position in range(len(TARGETS)):
        intent = take("file_intent", ("path", "sha256"))
        created = take("file_created", ("path", "device", "inode"))
        record = take("file_complete", ("path", "sha256", "mode"))
        target = intent["path"]
        digest = intent["sha256"]
        device, inode = created["device"], created["inode"]
        if (target not in TARGETS or target in [str(e[0]) for e in completed]
                or created["path"] != target or record["path"] != target
                or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                or record["sha256"] != digest or type(record["mode"]) is not int
                or record["mode"] != 0o644 or type(device) is not int or device < 0
                or type(inode) is not int or inode <= 0
                or (position == 0) != (target == TARGETS[-1])):
            raise ValueError("Invalid file ownership record")
        completed.append((Path(target), device, inode, digest, record["mode"]))
        if position == 0:
            take("accounts_intent", ())
            accounts = take("accounts_verified", ("uid", "usb_gid", "display_gid"))
            if any(type(accounts[k]) is not int or accounts[k] <= 0 for k in ("uid", "usb_gid", "display_gid")):
                raise ValueError("Invalid account record")
    take("reload_intent", ())
    take("staged", ())
    if index != len(records):
        raise ValueError("Trailing journal events")
    return list(reversed(completed))


def remove_staged(entries, journal=None):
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
        if not entry[0].exists() or not rollback_file(entry, inspect_only=True, require_present=True):
            raise ValueError(f"Missing or modified file requires manual review: {entry[0]}")
    removed = []
    try:
        for entry in entries:
            if journal:
                journal.record('remove_intent', path=str(entry[0]))
            if not entry[0].exists() or not rollback_file(entry, require_present=True):
                raise ValueError(f"Modified file requires manual review: {entry[0]}")
            removed.append(str(entry[0]))
            if journal:
                journal.record('removed', path=str(entry[0]))
            print(f"Removed: {entry[0]}", flush=True)
    except BaseException:
        if journal:
            journal.record("failed", phase="removal", removed=removed)
        print(f"PARTIAL REMOVAL: {removed!r}; retain journal for manual recovery", flush=True)
        raise
    try:
        if journal:
            journal.record("reload_intent")
        run("systemctl", "daemon-reload")
        run("udevadm", "control", "--reload-rules")
        if journal:
            journal.record("removed_all")
    except BaseException:
        if journal:
            journal.record("failed", phase="reload", removed=removed)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description="Conservative staged file removal")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if os.geteuid() != 0:
            raise ValueError("Root required")
        if args.apply:
            with install_lock():
                entries = removal_plan()
                journal = Journal(REMOVAL)
                try:
                    remove_staged(entries, journal)
                finally:
                    journal.close()
            print("Staged files removed; accounts, runtime data and journal retained.")
        else:
            for entry in removal_plan():
                print(f"Review removal candidate: {entry[0]}")
            print("Read-only plan; no files, accounts or services changed.")
    except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"RESULT: BLOCKED: {exc}")
        if args.apply:
            print(f"Inspect {JOURNAL} and {REMOVAL}; do not delete journals or retry automatically. Review remaining files and manager reload status manually.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
