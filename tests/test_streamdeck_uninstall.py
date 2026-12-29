import sys
import json
import tempfile
import hashlib
import os
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy/systemd/streamdeck"))
import uninstall


@unittest.skipUnless(sys.platform == "linux", "Linux deployment")
class RemovalTests(unittest.TestCase):
    def test_preflight_conflict_prevents_all_removal(self):
        entries = [(Path("/first"),), (Path("/second"),)]
        with patch.object(uninstall, "run", side_effect=["inactive", "disabled"] * 3), patch.object(Path, "exists", return_value=True), patch.object(uninstall, "rollback_file", side_effect=[True, False]) as check:
            with self.assertRaises(ValueError):
                uninstall.remove_staged(entries)
            self.assertEqual(check.call_count, 2)
            self.assertTrue(all(call.kwargs == {"inspect_only": True, "require_present": True} for call in check.call_args_list))

    def test_active_or_enabled_refused(self):
        for states in (["active"], ["inactive", "enabled"]):
            with patch.object(uninstall, "run", side_effect=states), patch.object(uninstall, "rollback_file") as remove:
                with self.assertRaises(ValueError):
                    uninstall.remove_staged([])
                remove.assert_not_called()

    def test_late_conflict_aborts_remaining_removal(self):
        entries = [(Path("/first"),), (Path("/second"),), (Path("/third"),)]
        with patch.object(uninstall, "run", side_effect=["inactive", "disabled"] * 3), patch.object(Path, "exists", return_value=True), patch.object(uninstall, "rollback_file", side_effect=[True, True, True, True, False]) as remove:
            with self.assertRaises(ValueError):
                uninstall.remove_staged(entries)
            self.assertEqual(remove.call_count, 5)

    def test_strict_journal_records(self):
        targets = tuple("/fixture/" + str(i) for i in range(6))
        digest = hashlib.sha256(b"fixture").hexdigest()
        records = [{"event": "begin", "schema": 1}]
        for i, target in enumerate((targets[-1], *targets[:-1])):
            records.extend([
                {"event": "file_intent", "path": target, "sha256": digest},
                {"event": "file_created", "path": target, "device": 1, "inode": i+1},
                {"event": "file_complete", "path": target, "sha256": digest, "mode": 420},
            ])
            if i == 0:
                records.extend([{"event": "accounts_intent"}, {"event": "accounts_verified", "uid": 1, "usb_gid": 2, "display_gid": 3}])
        records.extend([{"event": "reload_intent"}, {"event": "staged"}])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal"
            path.touch(mode=0o600)
            def write(items):
                path.write_text("".join(json.dumps(r) + "\n" for r in items))
            # Non-root offline runner: mock only the journal ownership check.
            original = os.fstat
            def owned(fd):
                info = original(fd)
                fields = list(info)
                fields[4] = 0
                return os.stat_result(fields)
            with patch.object(uninstall, "TARGETS", targets), patch.object(uninstall, "check_directory"), patch.object(uninstall.os, "fstat", side_effect=owned):
                write(records)
                self.assertEqual(len(uninstall.removal_plan(path)), 6)
                for invalid in ([dict(records[0], schema=True), *records[1:]], [dict(records[0], schema=1.0), *records[1:]], records[:-1], [records[0], records[2], records[1], *records[3:]], [records[0], dict(records[1], path="/foreign"), *records[2:]]):
                    write(invalid)
                    with self.assertRaises(ValueError):
                        uninstall.removal_plan(path)
                path.write_text('{"event":"begin","event":"begin","schema":1}\n')
                with self.assertRaises(ValueError):
                    uninstall.removal_plan(path)

    def test_reload_failure_recorded(self):
        from unittest.mock import Mock
        import subprocess
        for failure_index in (0, 1):
            journal = Mock()
            reloads = [None] * failure_index + [subprocess.CalledProcessError(1, "reload")]
            with patch.object(uninstall, "run", side_effect=["inactive", "disabled"] * 3 + reloads), patch.object(Path, "exists", return_value=True), patch.object(uninstall, "rollback_file", return_value=True):
                with self.assertRaises(subprocess.CalledProcessError):
                    uninstall.remove_staged([(Path("/fixture"),)], journal)
            journal.record.assert_any_call("removed", path="/fixture")
            journal.record.assert_any_call("failed", phase="reload", removed=["/fixture"])
            self.assertNotIn(unittest.mock.call("removed_all"), journal.record.call_args_list)

    def test_partial_removal_recorded(self):
        from unittest.mock import Mock
        journal = Mock()
        entries = [(Path("/first"),), (Path("/second"),)]
        with patch.object(uninstall, "run", side_effect=["inactive", "disabled"] * 3), patch.object(Path, "exists", return_value=True), patch.object(uninstall, "rollback_file", side_effect=[True, True, True, False]):
            with self.assertRaises(ValueError):
                uninstall.remove_staged(entries, journal)
        journal.record.assert_any_call("remove_intent", path="/second")
        journal.record.assert_any_call("failed", phase="removal", removed=["/first"])

    def test_durable_failure_journal_and_retry_refusal(self):
        import subprocess
        from transaction import Journal
        for phase in ("removal", "reload"):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "removal.jsonl"
                with patch("transaction.check_directory"):
                    journal = Journal(path)
                    try:
                        checks = [True, False] if phase == "removal" else [True, True]
                        commands = ["inactive", "disabled"] * 3
                        if phase == "reload":
                            commands.append(subprocess.CalledProcessError(1, "reload"))
                        with patch.object(uninstall, "run", side_effect=commands), patch.object(Path, "exists", return_value=True), patch.object(uninstall, "rollback_file", side_effect=checks):
                            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                                uninstall.remove_staged([(Path("/fixture"),)], journal)
                    finally:
                        journal.close()
                    records = [json.loads(line) for line in path.read_text().splitlines()]
                    self.assertEqual(records[-1]["event"], "failed")
                    self.assertEqual(records[-1]["phase"], phase)
                    self.assertEqual(records[-1]["removed"], [] if phase == "removal" else ["/fixture"])
                    self.assertEqual(records[1], {"event": "remove_intent", "path": "/fixture"})
                    before = path.read_bytes()
                    with self.assertRaises(FileExistsError):
                        Journal(path)
                    self.assertEqual(path.read_bytes(), before)

    def test_missing_file_is_not_successful_removal(self):
        from transaction import rollback_file
        with tempfile.TemporaryDirectory() as directory:
            entry = (Path(directory) / "missing", 1, 1, "0" * 64, 0o644)
            with patch("transaction.check_directory"):
                self.assertTrue(rollback_file(entry))
                self.assertFalse(rollback_file(entry, require_present=True))
                self.assertFalse(rollback_file(entry, inspect_only=True))
