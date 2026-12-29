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

    def test_link_chains(self):
        from staging import trusted_link
        with tempfile.TemporaryDirectory() as directory:
            outer = Path(directory)
            root = outer / "venv"
            root.mkdir()
            (root / "lib").mkdir()
            (root / "bin").mkdir()
            safe = root / "lib" / "module.py"
            safe.write_text("pass")
            external = outer / "external"
            external.mkdir(mode=0o777)
            external.chmod(0o777)
            intermediate = external / "redirect"
            intermediate.symlink_to(safe)
            link = root / "lib" / "alias"
            link.symlink_to(intermediate)
            original = Path.lstat
            def owned(path):
                info = original(path)
                fields = list(info)
                fields[4] = 0
                return os.stat_result(fields)
            with patch.object(Path, "lstat", owned):
                self.assertEqual(link.resolve(), safe)
                with self.assertRaises(ValueError):
                    trusted_link(link, root)
                link.unlink()
                link.symlink_to("module.py")
                self.assertEqual(trusted_link(link, root), safe)
                lib64 = root / "lib64"
                lib64.symlink_to("lib")
                self.assertEqual(trusted_link(lib64, root), root / "lib")
                link.unlink()
                link.symlink_to("missing")
                with self.assertRaises(FileNotFoundError):
                    trusted_link(link, root)
                link.unlink()
                link.symlink_to("alias")
                with self.assertRaisesRegex(ValueError, "loop"):
                    trusted_link(link, root)
                link.unlink()
                link.symlink_to(external)
                with self.assertRaises(ValueError):
                    trusted_link(link, root)
                if Path("/usr/bin/python3").is_file():
                    python = root / "bin" / "python"
                    python.symlink_to("/usr/bin/python3")
                    self.assertTrue(trusted_link(python, root, interpreter=True).is_file())
