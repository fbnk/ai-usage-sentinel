"""Export a minimal display snapshot without contacting the provider."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from ..storage import Storage
from .models import project


def export(source, target, *, shared=False):
    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve():
        raise ValueError("source and target must differ")
    payload = project(Storage(source).load())
    # The caller provisions the destination directory and group ownership.
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=".display-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fchmod(stream.fileno(), 0o640 if shared else 0o600)
            os.fsync(stream.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--shared", action="store_true",
                        help="Allow the destination file group to read the export")
    args = parser.parse_args()
    try:
        export(args.source, args.target, shared=args.shared)
    except (OSError, ValueError, TypeError, RecursionError):
        parser.exit(1, "Display export failed\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
