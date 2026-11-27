"""Tests for MobileAgentEngine banking/VNeID guardrails, XML compaction, and 0-token replay."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from hyperpulse.adb_client import CmdResult
from hyperpulse.agent_engine import (
    GuardrailViolation,
    MobileAgentEngine,
    Workflow,
    WorkflowStep,
    compact_ui_tree,
    is_sensitive_package,
)
from hyperpulse.screen_translator import parse_ui_xml_blocks

SAMPLE_XML = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<hierarchy rotation="0">
  <node index="0" text="通知与控制中心" resource-id="com.android.settings:id/title" class="android.widget.TextView" clickable="true" bounds="[48,200][600,280]" />
  <node index="1" text="" content-desc="返回" resource-id="com.android.settings:id/back" class="android.widget.ImageButton" clickable="true" bounds="[0,80][120,180]" />
</hierarchy>"""


class AgentGuardrailsTests(unittest.TestCase):
    def test_sensitive_packages_blocked(self) -> None:
        for pkg in ("com.vnid", "com.mbmobile", "vn.com.techcombank.bb.app", "com.mservice.momotransfer"):
            self.assertTrue(is_sensitive_package(pkg), f"Expected {pkg} to be blocked")
        self.assertFalse(is_sensitive_package("com.android.settings"))

    def test_agent_refuses_to_dump_or_tap_inside_bank_app(self) -> None:
        adb = MagicMock()
        adb.get_foreground_package.return_value = "com.mbmobile"
        engine = MobileAgentEngine(adb)
        with self.assertRaises(GuardrailViolation):
            engine.dump_elements()
        with self.assertRaises(GuardrailViolation):
            engine.execute_step(WorkflowStep(action="launch", value="com.vnid"))

    def test_compact_ui_tree_and_translator_xml_parser(self) -> None:
        els = compact_ui_tree(SAMPLE_XML)
        self.assertEqual(len(els), 2)
        self.assertEqual(els[0].text, "通知与控制中心")
        self.assertEqual((els[0].center_x, els[0].center_y), (324, 240))

        blocks = parse_ui_xml_blocks(SAMPLE_XML)
        self.assertEqual([b.text for b in blocks], ["通知与控制中心", "返回"])

    def test_zero_token_replay_executes_selector_tap(self) -> None:
        adb = MagicMock()
        adb.get_foreground_package.return_value = "com.android.settings"

        def fake_shell(cmd: str) -> CmdResult:
            if "uiautomator dump" in cmd:
                return CmdResult(0, SAMPLE_XML, "")
            if cmd.startswith("input tap"):
                return CmdResult(0, "", "")
            return CmdResult(0, "", "")

        adb.shell.side_effect = fake_shell
        engine = MobileAgentEngine(adb)
        wf = Workflow(
            name="tap_control_center",
            goal="Tap control center item",
            steps=[WorkflowStep(action="tap_selector", selector_text="通知与控制中心")],
        )
        res = engine.replay_workflow(wf)
        self.assertTrue(res["completed"])
        self.assertEqual(res["tokens_used"], 0)
        adb.shell.assert_any_call("input tap 324 240")


if __name__ == "__main__":
    unittest.main()
