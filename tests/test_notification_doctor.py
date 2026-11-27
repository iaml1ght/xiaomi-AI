"""Tests for NotificationDoctor 5-layer diagnostics, sanitization, and snapshot/fix logic."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from hyperpulse.adb_client import CmdResult
from hyperpulse.notification_doctor import NotificationDoctor, validate_package


class NotificationDoctorTests(unittest.TestCase):
    def test_validate_package_rejects_shell_injection(self) -> None:
        self.assertEqual(validate_package("com.zing.zalo"), "com.zing.zalo")
        for bad in ("com.zing.zalo; rm -rf /", "foo && id", "pkg name", "../etc"):
            with self.assertRaises(ValueError):
                validate_package(bad)

    def test_diagnose_parses_all_five_layers(self) -> None:
        adb = MagicMock()
        adb.get_device_info.return_value = {"serial": "dev1", "model": "24129RT7CC", "os": "OS4.0.4.0.XOJCNXM"}

        def fake_shell(cmd: str) -> CmdResult:
            if cmd == "pm list packages":
                return CmdResult(0, "package:com.zing.zalo\npackage:com.mbmobile\n", "")
            if cmd == "dumpsys deviceidle whitelist":
                return CmdResult(0, "user,com.zing.zalo,10309\n", "")
            if cmd == "dumpsys greezer":
                return CmdResult(
                    0,
                    "enable=true\n2026-11-27T20:32:57 - FZ uid = 10309 pid = [ 12534 ] reason : screen_on caller : 1\n",
                    "",
                )
            if cmd == "settings get global cached_apps_freezer":
                return CmdResult(0, "device_default\n", "")
            if "com.miui.powerkeeper" in cmd:
                return CmdResult(0, "package:com.zing.zalo scenario:2\n", "")
            if "GcmService" in cmd:
                return CmdResult(0, "connected=mtalk.google.com/173.194.174.188,port=5228\nheartbeat_interval: 890000,\n", "")
            if "com.zing.zalo" in cmd and "appId=" in cmd:
                return CmdResult(0, "appId=10309\n", "")
            if "com.mbmobile" in cmd and "appId=" in cmd:
                return CmdResult(0, "appId=10350\n", "")
            if cmd == "am get-standby-bucket com.zing.zalo":
                return CmdResult(0, "10\n", "")
            if cmd == "am get-standby-bucket com.mbmobile":
                return CmdResult(0, "40\n", "")
            if cmd == "appops get com.zing.zalo":
                return CmdResult(0, "RUN_IN_BACKGROUND: allow\nRUN_ANY_IN_BACKGROUND: allow\nMIUIOP(10008): ignore\nMIUIOP(10021): ignore\n", "")
            if cmd == "appops get com.mbmobile":
                return CmdResult(0, "RUN_IN_BACKGROUND: allow\nRUN_ANY_IN_BACKGROUND: ignore\nMIUIOP(10008): ignore\n", "")
            return CmdResult(0, "", "")

        adb.shell.side_effect = fake_shell
        with tempfile.TemporaryDirectory() as tmp:
            doc = NotificationDoctor(adb, snapshot_dir=Path(tmp))
            report = doc.diagnose({"com.zing.zalo": "Zalo", "com.mbmobile": "MB Bank"})

        self.assertTrue(report.fcm_connected)
        self.assertEqual(report.fcm_heartbeat_ms, 890000)
        self.assertTrue(report.greezer_enabled)

        zalo = report.apps[0]
        self.assertEqual(zalo.status, "YELLOW")
        self.assertEqual(zalo.greezer_recent_freezes, 1)
        self.assertEqual(zalo.autostart_10008, "ignore")

        mb = report.apps[1]
        self.assertEqual(mb.status, "RED")
        self.assertEqual(mb.standby_bucket_label, "RARE")

    def test_fix_package_dry_run_issues_zero_mutations(self) -> None:
        adb = MagicMock()
        doc = NotificationDoctor(adb)
        res = doc.fix_package("com.zing.zalo", dry_run=True)
        self.assertTrue(res["dry_run"])
        self.assertEqual(len(res["commands"]), 6)
        adb.shell.assert_not_called()


if __name__ == "__main__":
    unittest.main()
