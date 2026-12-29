#!/usr/bin/env python3
"""Read-only preflight for the optional system-wide Stream Deck deployment."""
import argparse
import grp
import os
from pathlib import Path
import pwd
import shutil
import stat
import sys

ROOT = Path("/opt/ai-usage-sentinel")
HOME = Path("/var/lib/ai-usage-sentinel")
TARGETS = (
    "/etc/systemd/system/ai-usage-sentinel-display.service",
    "/etc/systemd/system/ai-usage-sentinel-display.timer",
    "/etc/systemd/system/ai-usage-sentinel-streamdeck.service",
    "/etc/udev/rules.d/70-ai-usage-sentinel-streamdeck.rules",
    "/etc/ai-usage-sentinel/streamdeck.toml",
    "/etc/sysusers.d/ai-usage-sentinel-streamdeck.conf",
)
UNITS = (
    "ai-usage-sentinel-display.service",
    "ai-usage-sentinel-display.timer",
    "ai-usage-sentinel-streamdeck.service",
)


def preflight():
    errors = []
    if sys.platform != "linux":
        return ["Linux is required"]
    if os.geteuid() != 0:
        errors.append("Run preflight as root for complete filesystem checks")
    for command in ("systemctl", "systemd-sysusers", "systemd-analyze", "udevadm"):
        if shutil.which(command) is None:
            errors.append(f"Missing command: {command}")
    if not Path("/run/systemd/system").is_dir():
        errors.append("systemd is not running")
    try:
        collector = pwd.getpwnam("ai-sentinel")
        if collector.pw_uid == 0 or collector.pw_dir != str(HOME):
            errors.append("Incompatible collector identity")
    except KeyError:
        errors.append("Dedicated collector account is missing")
    for name in ("ai-usage-display", "ai-usage-streamdeck"):
        try:
            grp.getgrnam(name)
        except KeyError:
            continue
        errors.append(f"Existing group requires migration review: {name}")
    try:
        pwd.getpwnam("ai-streamdeck")
    except KeyError:
        pass
    else:
        errors.append("Existing renderer account requires migration review")
    for name in TARGETS:
        if os.path.lexists(name):
            errors.append(f"Existing destination: {name}")
    for directory in ("/etc/systemd/system", "/run/systemd/system",
                      "/usr/local/lib/systemd/system", "/usr/lib/systemd/system",
                      "/lib/systemd/system"):
        for unit in UNITS:
            for suffix in ("", ".d"):
                path = Path(directory) / (unit + suffix)
                if os.path.lexists(path):
                    errors.append(f"Existing unit or drop-in: {path}")
    for name in ("ai-usage-sentinel-display-export", "ai-usage-sentinel-streamdeck"):
        path = ROOT / "venv/bin" / name
        if not path.is_file() or not os.access(path, os.X_OK):
            errors.append(f"Missing executable: {path}")
    for path in (ROOT, ROOT / "venv", ROOT / "venv/bin"):
        try:
            info = path.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                    or info.st_mode & 0o022):
                errors.append(f"Unsafe installation directory: {path}")
        except OSError:
            errors.append(f"Unavailable installation directory: {path}")
    return sorted(set(errors))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Check prerequisites without changing the system (default)")
    parser.add_argument("--apply", action="store_true",
                        help="Reserved until transaction recovery is implemented")
    args = parser.parse_args(argv)
    if args.apply:
        parser.error("Installation is not enabled until transaction recovery is implemented")
    errors = preflight()
    print("Stream Deck deployment preflight (read-only)")
    for target in TARGETS:
        print(f"Planned destination: {target}")
    for error in errors:
        print(f"BLOCKED: {error}", file=sys.stderr)
    print("RESULT: BLOCKED" if errors else "RESULT: PREFLIGHT PASS")
    print("No changes made. Installation is not implemented yet.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
