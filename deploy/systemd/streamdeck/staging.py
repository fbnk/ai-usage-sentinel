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
