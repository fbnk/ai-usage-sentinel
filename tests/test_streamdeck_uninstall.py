import sys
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
            self.assertTrue(all(call.kwargs == {"inspect_only": True} for call in check.call_args_list))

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
