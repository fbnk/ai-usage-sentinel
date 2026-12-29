"""Offline deployment safety tests; no system account or service is changed."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

MODULES = Path(__file__).resolve().parents[1] / "deploy/systemd/streamdeck"
if sys.platform == "linux":
    sys.path.insert(0, str(MODULES))
    import install as installer
    import staging
    import transaction
    sys.path.pop(0)


@unittest.skipUnless(sys.platform == "linux", "Linux systemd installer")
class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Exercise real file operations in an isolated, unprivileged directory.
        self.addCleanup(patch.stopall)
        patch.object(transaction, "check_directory").start()
        self.journal = transaction.Journal(self.root / "journal")
        self.addCleanup(self.journal.close)

    def test_journal_and_exclusive_write(self):
        dest = self.root / "unit"
        transaction.install_file(self.journal, dest, b"unit")
        self.assertEqual(dest.read_bytes(), b"unit")
        self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o644)
        with self.assertRaises(FileExistsError):
            transaction.install_file(self.journal, dest, b"other")
        self.assertEqual(dest.read_bytes(), b"unit")
        records = [json.loads(line) for line in self.journal.path.read_text().splitlines()]
        self.assertEqual([r["event"] for r in records], [
            "begin", "file_intent", "file_created", "file_complete", "file_intent"
        ])
        self.assertEqual(records[3]["mode"], 0o644)

    def test_journal_exclusive(self):
        with self.assertRaises(FileExistsError):
            transaction.Journal(self.journal.path)

    def test_existing_symlink_is_not_followed(self):
        original = self.root / "original"
        original.write_bytes(b"keep")
        alias = self.root / "alias"
        alias.symlink_to(original)
        with self.assertRaises(FileExistsError):
            transaction.install_file(self.journal, alias, b"new")
        self.assertEqual(original.read_bytes(), b"keep")

    @contextlib.contextmanager
    def as_root_owned(self):
        # Only the ownership predicate is simulated; inode, mode, link count,
        # file contents and paths remain real.
        real_fstat = os.fstat
        def root_fstat(fd):
            result = list(real_fstat(fd))
            result[4] = 0
            return os.stat_result(result)
        real_lstat = Path.lstat
        def root_lstat(path):
            result = list(real_lstat(path))
            result[4] = 0
            return os.stat_result(result)
        with patch.object(transaction.os, "fstat", side_effect=root_fstat), patch.object(Path, "lstat", root_lstat):
            yield

    def test_rollback_refuses_changed_owner(self):
        dest = self.root / "unit"
        entry = transaction.install_file(self.journal, dest, b"unit")
        info = list(dest.lstat())
        info[4] = 12345
        with self.as_root_owned(), patch.object(Path, "lstat", return_value=os.stat_result(info)):
            self.assertFalse(transaction.rollback_file(entry))
        self.assertTrue(dest.exists())

    def test_rollback_unchanged(self):
        dest = self.root / "unit"
        entry = transaction.install_file(self.journal, dest, b"unit")
        with self.as_root_owned():
            self.assertTrue(transaction.rollback_file(entry))
            self.assertTrue(transaction.rollback_file(entry))
        self.assertFalse(dest.exists())

    def test_rollback_refuses_changed_content_mode_or_links(self):
        for name, change in (
            ("content", lambda p: p.write_bytes(b"changed")),
            ("mode", lambda p: p.chmod(0o600)),
            ("link", lambda p: os.link(p, self.root / "other")),
        ):
            with self.subTest(name=name):
                dest = self.root / name
                entry = transaction.install_file(self.journal, dest, b"unit")
                change(dest)
                with self.as_root_owned():
                    self.assertFalse(transaction.rollback_file(entry))
                self.assertTrue(dest.exists())

    def test_rollback_refuses_replaced_inode(self):
        dest = self.root / "unit"
        entry = transaction.install_file(self.journal, dest, b"unit")
        dest.rename(self.root / "old")
        dest.write_bytes(b"unit")
        with self.as_root_owned():
            self.assertFalse(transaction.rollback_file(entry))
        self.assertTrue(dest.exists())

    def test_non_normalized_source_refused(self):
        for path in (Path("relative"), Path("/a/../b")):
            with self.assertRaises(ValueError):
                staging.check_directory(path)


@unittest.skipUnless(sys.platform == "linux", "Linux systemd installer")
class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        self.patches = {
            name: patch.object(installer, name).start()
            for name in ("preflight", "install_lock", "trusted_payloads",
                         "Journal", "stage")
        }
        self.patches["preflight"].return_value = []
        self.patches["install_lock"].side_effect = contextlib.nullcontext

    def execute(self, args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return installer.main(args)

    def test_dry_run_never_writes(self):
        for args in ([], ["--dry-run"]):
            self.assertEqual(self.execute(args), 0)
        for name in ("install_lock", "trusted_payloads", "Journal", "stage"):
            self.patches[name].assert_not_called()

    def test_conflict_blocks_apply(self):
        self.patches["preflight"].return_value = ["conflict"]
        self.assertEqual(self.execute(["--apply"]), 1)
        self.patches["install_lock"].assert_not_called()
        self.patches["Journal"].assert_not_called()

    def test_preflight_rechecked_under_lock(self):
        self.patches["preflight"].side_effect = [[], ["appeared"]]
        self.assertEqual(self.execute(["--apply"]), 1)
        self.patches["Journal"].assert_not_called()

    def test_apply_stages_and_closes_journal(self):
        self.assertEqual(self.execute(["--apply"]), 0)
        self.patches["stage"].assert_called_once()
        self.patches["Journal"].return_value.close.assert_called_once()

    def test_failed_stage_closes_journal(self):
        self.patches["stage"].side_effect = OSError("failure")
        self.assertEqual(self.execute(["--apply"]), 1)
        self.patches["Journal"].return_value.close.assert_called_once()


@unittest.skipUnless(sys.platform == "linux", "Linux systemd installer")
class StageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        self.journal = Mock()
        self.run = patch.object(installer, "run").start()
        self.verify = patch.object(installer, "verify_accounts").start()
        self.write = patch.object(installer, "install_file").start()
        self.write.side_effect = lambda j, path, content: (path, 1, 2, "digest", 0o644)
        self.rollback = patch.object(installer, "rollback_file", return_value=True).start()
        patch.object(installer.pwd, "getpwnam", return_value=Mock(pw_uid=100)).start()
        patch.object(installer.grp, "getgrnam", return_value=Mock(gr_gid=101)).start()
        self.payload = [(Path(p), b"content") for p in installer.TARGETS]

    def test_stage_orders_accounts_and_never_activates(self):
        installer.stage(self.payload, self.journal)
        self.assertEqual(self.write.call_args_list[0].args[1], Path(installer.TARGETS[-1]))
        self.verify.assert_called_once()
        commands = [c.args for c in self.run.call_args_list]
        self.assertEqual([c[0] for c in commands],
                         ["systemd-sysusers", "systemd-analyze", "systemctl", "udevadm"])
        self.assertEqual(commands[2], ("systemctl", "daemon-reload"))
        self.assertEqual(commands[3], ("udevadm", "control", "--reload-rules"))
        self.journal.record.assert_any_call("staged")
        self.rollback.assert_not_called()

    def test_account_failure_rolls_back_only_created_template(self):
        self.verify.side_effect = ValueError("account conflict")
        with self.assertRaises(ValueError):
            installer.stage(self.payload, self.journal)
        self.assertEqual(self.write.call_count, 1)
        self.assertEqual(self.rollback.call_count, 1)
        self.assertEqual(self.run.call_count, 1)
        self.journal.record.assert_any_call("failed")

    def test_reload_failure_rolls_back_in_reverse(self):
        self.run.side_effect = [None, None, subprocess.CalledProcessError(1, "systemctl"), None, None]
        with self.assertRaises(subprocess.CalledProcessError):
            installer.stage(self.payload, self.journal)
        expected = [c.args[1] for c in reversed(self.write.call_args_list)]
        self.assertEqual([c.args[0][0] for c in self.rollback.call_args_list], expected)
        self.journal.record.assert_any_call("failed")
