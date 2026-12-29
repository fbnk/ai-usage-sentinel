#!/usr/bin/env python3
"""Stage or inspect the optional system-wide Stream Deck deployment."""
import argparse
import grp
import subprocess
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import pwd
import shutil
import stat
import sys

from staging import check_directory, deployment_payloads, check_runtime
from transaction import Journal, install_file, rollback_file

JOURNAL = Path("/var/lib/ai-usage-sentinel-streamdeck-install.jsonl")
LOCK = Path("/run/ai-usage-sentinel-streamdeck-install.lock")
RUNTIME = Path("/run/ai-usage-sentinel-display")
SOURCE = Path(__file__).resolve().parent

SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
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
        if shutil.which(command, path=SYSTEM_PATH) is None:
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
    for name in (*TARGETS, JOURNAL, RUNTIME):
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
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                    or info.st_mode & 0o022 or not os.access(path, os.X_OK)):
                errors.append(f"Unsafe executable: {path}")
        except OSError:
            errors.append(f"Missing executable: {path}")
    for path in (ROOT, ROOT / "venv", ROOT / "venv/bin"):
        try:
            info = path.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                    or info.st_mode & 0o022):
                errors.append(f"Unsafe installation directory: {path}")
        except OSError:
            errors.append(f"Unavailable installation directory: {path}")
    try:
        check_runtime(ROOT / "venv")
    except (OSError, ValueError, RuntimeError) as exc:
        errors.append(f"Unsafe Python runtime: {exc}")
    for path in {Path(name).parent for name in TARGETS} | {JOURNAL.parent, LOCK.parent, ROOT.parent}:
        try:
            check_directory(path)
        except (OSError, ValueError):
            errors.append(f"Unsafe or missing destination directory: {path}")
    for directory in ("/etc/udev/rules.d", "/run/udev/rules.d",
                      "/usr/local/lib/udev/rules.d", "/usr/lib/udev/rules.d"):
        for path in Path(directory).glob("*.rules"):
            try:
                content = path.read_text(errors="replace").lower()
            except OSError:
                errors.append(f"Cannot inspect udev rule: {path}")
                continue
            if "0fd9" in content or "ai-usage-streamdeck" in content:
                errors.append(f"Potential competing udev rule: {path}")
    try:
        trusted_payloads()
    except (OSError, ValueError) as exc:
        errors.append(f"Unsafe or unavailable deployment source: {exc}")
    if not errors:
        for unit in UNITS:
            try:
                state = run("systemctl", "show", "-p", "LoadState", "--value", unit,
                            capture=True).strip()
                if state != "not-found":
                    errors.append(f"Existing effective unit: {unit} ({state})")
            except (OSError, subprocess.SubprocessError):
                errors.append(f"Cannot inspect effective unit: {unit}")
    return sorted(set(errors))


def run(*args, capture=False):
    result = subprocess.run(args, check=True, timeout=60, text=True,
                            stdout=subprocess.PIPE if capture else None,
                            env={"PATH": SYSTEM_PATH, "LC_ALL": "C"})
    return result.stdout


@contextmanager
def install_lock():
    check_directory(LOCK.parent)
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise ValueError("Unsafe installer lock")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def trusted_payloads():
    # The root operator must execute from a trusted root-owned checkout.
    check_directory(SOURCE)
    payloads = deployment_payloads(SOURCE)
    if len(payloads) != len(TARGETS) or {str(path) for path, _ in payloads} != set(TARGETS):
        raise ValueError("Unexpected deployment targets")
    return payloads


def verify_accounts():
    user = pwd.getpwnam("ai-streamdeck")
    usb = grp.getgrnam("ai-usage-streamdeck")
    display = grp.getgrnam("ai-usage-display")
    if (user.pw_uid == 0 or user.pw_gid != usb.gr_gid
            or user.pw_dir != "/nonexistent" or user.pw_shell != "/usr/sbin/nologin"
            or usb.gr_gid == 0 or display.gr_gid == 0 or usb.gr_gid == display.gr_gid
            or set(os.getgrouplist(user.pw_name, user.pw_gid)) != {usb.gr_gid, display.gr_gid}
            or set(usb.gr_mem) - {user.pw_name} or set(display.gr_mem) != {user.pw_name}
            or any(p.pw_gid in (usb.gr_gid, display.gr_gid) and p.pw_name != user.pw_name
                   for p in pwd.getpwall())):
        raise ValueError("Unexpected renderer identity or group membership")


def stage(payloads, journal):
    completed = []
    reload_attempted = False
    try:
        # Provision identities using only our installed template.
        accounts = Path(TARGETS[-1])
        ordered = sorted(payloads, key=lambda pair: pair[0] != accounts)
        for target, content in ordered:
            completed.append(install_file(journal, target, content))
            if target == accounts:
                journal.record("accounts_intent")
                run("systemd-sysusers", str(accounts))
                verify_accounts()
                journal.record("accounts_verified",
                               uid=pwd.getpwnam("ai-streamdeck").pw_uid,
                               usb_gid=grp.getgrnam("ai-usage-streamdeck").gr_gid,
                               display_gid=grp.getgrnam("ai-usage-display").gr_gid)
        run("systemd-analyze", "verify", *[str(Path("/etc/systemd/system") / u) for u in UNITS])
        # Do not enable or start anything before the operator verifies USB.
        journal.record("reload_intent")
        reload_attempted = True
        run("systemctl", "daemon-reload")
        run("udevadm", "control", "--reload-rules")
        journal.record("staged")
    except BaseException:
        # Never delete accounts or guess ownership of an unfinished write.
        for entry in reversed(completed):
            try:
                removed = rollback_file(entry)
                journal.record("rollback_file", path=str(entry[0]), removed=removed)
                if not removed:
                    print(f"Manual review required: {entry[0]}", file=sys.stderr)
            except Exception:
                print(f"Manual review required: {entry[0]}", file=sys.stderr)
        if reload_attempted:
            for args in (("systemctl", "daemon-reload"),
                         ("udevadm", "control", "--reload-rules")):
                try:
                    run(*args)
                except Exception:
                    print(f"Manual reload required: {args[0]}", file=sys.stderr)
        try:
            journal.record("failed")
        except Exception:
            print("Cannot update journal; manual review required", file=sys.stderr)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="Read-only checks (default)")
    modes.add_argument("--apply", action="store_true", help="Stage files and accounts; do not activate services")
    args = parser.parse_args(argv)
    errors = preflight()
    print("Stream Deck deployment preflight (read-only)")
    for target in TARGETS:
        print(f"Planned destination: {target}")
    for error in errors:
        print(f"BLOCKED: {error}", file=sys.stderr)
    print("RESULT: BLOCKED" if errors else "RESULT: PREFLIGHT PASS")
    if errors:
        return 1
    if not args.apply:
        print("No changes made.")
        return 0
    try:
        with install_lock():
            if preflight():
                raise ValueError("Preflight changed; refusing installation")
            payloads = trusted_payloads()
            journal = Journal(JOURNAL)
            try:
                stage(payloads, journal)
            finally:
                journal.close()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print(f"RESULT: FAILED: {exc}; inspect {JOURNAL} and residual resources",
              file=sys.stderr)
        return 1
    print(f"RESULT: STAGED; services not started. Journal: {JOURNAL}")
    print("Reconnect the device and verify permissions before enabling services.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
