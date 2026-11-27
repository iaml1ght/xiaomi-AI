"""Tests for IslandBridge ADB command generation and sanitization."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from hyperpulse.adb_client import CmdResult
from hyperpulse.island_bridge import IslandBridge


class IslandBridgeTests(unittest.TestCase):
    def test_push_escapes_quotes_and_sets_state(self) -> None:
        adb = MagicMock()
        adb.shell.return_value = CmdResult(0, "Broadcast completed: result=0", "")
        bridge = IslandBridge(adb)
        res = bridge.push('AI "Status"', "Step 1/3 done", state="running", expand=False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["state"], "running")
        called_cmd = adb.shell.call_args[0][0]
        self.assertIn("com.hyperpulse.island.UPDATE", called_cmd)
        self.assertIn('\\"Status\\"', called_cmd)
        self.assertIn("--ez expand false", called_cmd)

    def test_show_and_hide_broadcasts(self) -> None:
        adb = MagicMock()
        adb.shell.return_value = CmdResult(0, "Broadcast completed: result=0", "")
        bridge = IslandBridge(adb)
        self.assertTrue(bridge.show()["ok"])
        self.assertTrue(bridge.hide()["ok"])


if __name__ == "__main__":
    unittest.main()
