import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/systemd/streamdeck"))
from staging import check_runtime


@unittest.skipUnless(sys.platform == "linux", "Linux deployment")
class RuntimeTrustTests(unittest.TestCase):
    def test_writable_package_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "lib" / "site-packages"
            package.mkdir(parents=True)
            module = package / "example.py"
            module.write_text("pass")
            (root / "pyvenv.cfg").write_text("include-system-site-packages = false")
            original = Path.lstat
            def owned(path):
                info = original(path)
                fields = list(info)
                fields[4] = 0
                return os.stat_result(fields)
            with patch("staging.check_directory"), patch.object(Path, "lstat", owned):
                check_runtime(root)
                for path, mode in ((package, 0o777), (module, 0o666)):
                    before = path.stat().st_mode & 0o777
                    path.chmod(mode)
                    try:
                        with self.assertRaisesRegex(ValueError, "Unsafe runtime entry"):
                            check_runtime(root)
                    finally:
                        path.chmod(before)
