"""Durable installation journal and conservative file rollback primitives."""
import hashlib
import json
import os
from pathlib import Path
import stat

from staging import check_directory


class Journal:
    """Exclusive append-only journal; caller holds the installer lock."""

    def __init__(self, path):
        self.path = Path(path)
        check_directory(self.path.parent)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | os.O_NOFOLLOW, 0o600)
        self.stream = os.fdopen(fd, "w", encoding="utf-8")
        try:
            self.record("begin", schema=1)
            sync_directory(self.path.parent)
        except BaseException:
            self.stream.close()
            raise

    def record(self, event, **fields):
        self.stream.write(json.dumps({"event": event, **fields},
                                     allow_nan=False) + "\n")
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def close(self):
        self.stream.close()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def install_file(journal, destination, content, mode=0o644):
    """Record intent, then ownership of the exclusive new inode before writing."""
    destination = Path(destination)
    if mode not in (0o600, 0o644):
        raise ValueError("Unsupported file mode")
    check_directory(destination.parent)
    digest = hashlib.sha256(content).hexdigest()
    journal.record("file_intent", path=str(destination), sha256=digest)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        info = os.fstat(stream.fileno())
        journal.record("file_created", path=str(destination),
                       device=info.st_dev, inode=info.st_ino)
        stream.write(content)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())
    sync_directory(destination.parent)
    journal.record("file_complete", path=str(destination), sha256=digest, mode=mode)
    return (destination, info.st_dev, info.st_ino, digest, mode)


def rollback_file(entry, *, inspect_only=False, require_present=False):
    """Remove only an unchanged, completed file from this live transaction.

    Partial files, ambiguous ownership and modified files require review.
    The caller must serialize operations and restrict entries to fixed targets.
    """
    path, device, inode, digest, mode = entry
    path = Path(path)
    check_directory(path.parent)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return not (require_present or inspect_only)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != mode
                or (info.st_dev, info.st_ino) != (device, inode)
                or info.st_size > 1024 * 1024):
            return False
        if hashlib.sha256(stream.read(1024 * 1024 + 1)).hexdigest() != digest:
            return False
    current = path.lstat()
    if ((current.st_dev, current.st_ino) != (device, inode)
            or current.st_uid != 0 or current.st_nlink != 1
            or stat.S_IMODE(current.st_mode) != mode):
        return False
    if inspect_only:
        return True
    path.unlink()
    sync_directory(path.parent)
    return True
