"""FastAPI Web UI and REST API endpoint tests."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from hyperpulse.adb_client import AdbDevice, CmdResult
from hyperpulse.web_server import create_app


class WebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adb = MagicMock()
        self.adb.list_devices.return_value = [AdbDevice(serial="127.0.0.1:5555", state="device", model="24129RT7CC")]
        self.adb.get_foreground_package.return_value = "com.mbmobile"
        self.adb.shell.return_value = CmdResult(0, "", "")
        self.client = TestClient(create_app(self.adb))

    def test_index_serves_html(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("HyperPulse", resp.text)

    def test_devices_endpoint(self) -> None:
        resp = self.client.get("/api/devices")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["devices"][0]["model"], "24129RT7CC")

    def test_agent_replay_returns_403_on_bank_app(self) -> None:
        resp = self.client.post(
            "/api/agent/replay",
            json={
                "name": "blocked",
                "steps": [{"action": "tap_xy", "x": 100, "y": 100}],
            },
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("guardrail", resp.json()["detail"].lower())

    def test_island_push_endpoint(self) -> None:
        resp = self.client.post(
            "/api/island/push",
            json={"title": "HyperPulse AI", "body": "Ready", "state": "done", "expand": True},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])


if __name__ == "__main__":
    unittest.main()
