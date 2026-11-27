"""Tests for HyperOSControl trigger knobs and privacy rules."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from hyperpulse.adb_client import CmdResult
from hyperpulse.hyperos_control import HyperOSControl


class HyperOSControlTests(unittest.TestCase):
    def _mock_adb(self) -> MagicMock:
        adb = MagicMock()

        def fake_shell(cmd: str) -> CmdResult:
            if "settings get system long_press_power_key" in cmd:
                return CmdResult(0, "launch_voice_assistant\n", "")
            if "settings get secure gesture_line_wake_up" in cmd:
                return CmdResult(0, "long_press_and_double_click_gesture_line_wake_up\n", "")
            if "settings get system two_gesture_long_press" in cmd:
                return CmdResult(0, "none\n", "")
            if "settings get system three_gesture_up" in cmd:
                return CmdResult(0, "launch_ai_memory\n", "")
            if cmd == "appops get com.xiaomi.aicr":
                return CmdResult(0, "READ_SMS: allow; time=+7m\nREAD_CLIPBOARD: allow\nFINE_LOCATION: allow\n", "")
            if cmd == "appops get com.miui.voiceassist":
                return CmdResult(0, "READ_CALL_LOG: allow\nREAD_CLIPBOARD: ignore\n", "")
            if "get-role-holders" in cmd:
                return CmdResult(0, "com.miui.voiceassist\n", "")
            return CmdResult(0, "", "")

        adb.shell.side_effect = fake_shell
        return adb

    def test_inspect_state_reports_active_knobs_and_privacy(self) -> None:
        adb = self._mock_adb()
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = HyperOSControl(adb, snapshot_dir=Path(tmp))
            state = ctrl.inspect_state()

        self.assertEqual(state["assistant_role_holder"], "com.miui.voiceassist")
        knobs = {k["id"]: k for k in state["knobs"]}
        self.assertTrue(knobs["gesture_line_wakeup"]["is_active"])
        self.assertFalse(knobs["two_finger_hold"]["is_active"])

        rules = {r["id"]: r for r in state["privacy_rules"]}
        self.assertFalse(rules["aicr_read_sms"]["is_hardened"])
        self.assertTrue(rules["voiceassist_read_clipboard"]["is_hardened"])

    def test_set_knob_saves_snapshot_before_mutating(self) -> None:
        adb = self._mock_adb()
        with tempfile.TemporaryDirectory() as tmp:
            ctrl = HyperOSControl(adb, snapshot_dir=Path(tmp))
            res = ctrl.set_knob("gesture_line_wakeup", enable=False)
            self.assertTrue(res["ok"])
            self.assertTrue(Path(res["snapshot"]).exists())
            adb.shell.assert_any_call("settings put secure gesture_line_wake_up none")


if __name__ == "__main__":
    unittest.main()
