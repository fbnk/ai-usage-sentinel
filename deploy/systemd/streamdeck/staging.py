"""Exclusive file creation primitives for the future installer.

No service activation or account creation is performed here.
"""
import os
import stat
from pathlib import Path


def check_directory(path):
    """Reject symlinks and non-root-owned or writable directory ancestors."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Absolute normalized destination required")
    for directory in (*reversed(path.parents), path):
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022):
            raise ValueError(f"Unsafe destination directory: {directory}")


def create_file(destination, content, mode=0o644):
    """Create a new file without replacing an existing entry.

    Caller must serialize installer operations and supply trusted content.
    A failed write can leave a partial file for transaction recovery.
    """
    destination = Path(destination)
    if mode not in (0o644, 0o600):
        raise ValueError("Unsupported file mode")
    check_directory(destination.parent)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())


def deployment_payloads(source):
    """Read the fixed set of deployment templates from a trusted checkout."""
    source = Path(source)
    names = (
        "ai-usage-sentinel-display.service",
        "ai-usage-sentinel-display.timer",
        "ai-usage-sentinel-streamdeck.service",
    )
    pairs = [(source / name, Path("/etc/systemd/system") / name)
             for name in names]
    pairs.extend((
        (source / "70-ai-usage-sentinel-streamdeck.rules",
         Path("/etc/udev/rules.d/70-ai-usage-sentinel-streamdeck.rules")),
        (source / "accounts.conf",
         Path("/etc/sysusers.d/ai-usage-sentinel-streamdeck.conf")),
        (source.parents[2] / "integrations/streamdeck/config.example.toml",
         Path("/etc/ai-usage-sentinel/streamdeck.toml")),
    ))
    result = []
    for template, target in pairs:
        check_directory(template.parent)
        info = template.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_mode & 0o022 or info.st_size > 1024 * 1024):
            raise ValueError(f"Unsafe template: {template}")
        result.append((target, template.read_bytes()))
    return result


def trusted_link(path, root, *, interpreter=False):
    """Check every traversed component, including intermediate symlinks."""
    pending = list(path.relative_to(root).parts)
    current = root
    links = 0
    while pending:
        name = pending.pop(0)
        if name == ".":
            continue
        if name == "..":
            current = current.parent
            if not current.is_relative_to(root) and not (
                    interpreter and current == Path("/usr/bin")):
                raise ValueError(f"Runtime link escapes trusted tree: {path}")
            continue
        candidate = current / name
        info = candidate.lstat()
        if info.st_uid != 0:
            raise ValueError(f"Unsafe runtime owner: {candidate}")
        if stat.S_ISLNK(info.st_mode):
            links += 1
            if links > 40:
                raise ValueError(f"Runtime link loop: {path}")
            target = Path(os.readlink(candidate))
            if target.is_absolute():
                if target.is_relative_to(root):
                    current = root
                    parts = target.relative_to(root).parts
                elif (interpreter and target.parent == Path("/usr/bin")
                      and target.name in SYSTEM_PYTHONS):
                    check_directory(Path("/usr/bin"))
                    current = Path("/usr/bin")
                    parts = (target.name,)
                else:
                    raise ValueError(f"External runtime link: {candidate}")
            else:
                parts = target.parts
            pending = list(parts) + pending
            continue
        if info.st_mode & 0o022 or not (
                stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError(f"Unsafe runtime entry: {candidate}")
        if pending and not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Invalid runtime path: {candidate}")
        current = candidate
    if not current.is_relative_to(root):
        if not interpreter or current.parent != Path("/usr/bin") or current.name not in SYSTEM_PYTHONS:
            raise ValueError(f"External runtime link: {path}")
        if not current.is_file() or not os.access(current, os.X_OK):
            raise ValueError(f"Unsafe interpreter: {path}")
    return current


SYSTEM_PYTHONS = {"python", "python3", "python3.11", "python3.12",
                  "python3.13", "python3.14"}


def check_runtime(root):
    """Inspect the complete venv tree without executing its Python code."""
    root = Path(root)
    check_directory(root)
    for directory, dirs, files in os.walk(root, followlinks=False,
                                          onerror=lambda exc: (_ for _ in ()).throw(exc)):
        for name in dirs + files:
            path = Path(directory) / name
            info = path.lstat()
            if info.st_uid != 0:
                raise ValueError(f"Unsafe runtime owner: {path}")
            if stat.S_ISLNK(info.st_mode):
                trusted_link(path, root, interpreter=(
                    path.parent == root / "bin" and name in SYSTEM_PYTHONS))
                continue
            if (info.st_mode & 0o022
                    or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))):
                raise ValueError(f"Unsafe runtime entry: {path}")
    config = root / "pyvenv.cfg"
    if not config.is_file():
        raise ValueError("Missing pyvenv.cfg")
    # CPython also searches beside the executable, before the venv root.
    if os.path.lexists(root / "bin" / "pyvenv.cfg"):
        raise ValueError("Unexpected interpreter-side pyvenv.cfg")
    values = {}
    for line in config.read_text(encoding="utf-8").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        if key in values:
            raise ValueError(f"Duplicate pyvenv.cfg setting: {key}")
        values[key] = value.strip()
    if values.get("include-system-site-packages", "").lower() != "false":
        raise ValueError("System site-packages must be disabled")
    # The supported Ubuntu venv must use the trusted system Python base;
    # CPython can otherwise select a standard library outside the venv.
    if values.get("home") != "/usr/bin":
        raise ValueError("Python runtime home must be /usr/bin")
    check_directory(Path("/usr/bin"))
