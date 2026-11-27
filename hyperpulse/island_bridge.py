"""Bridge between HyperPulse PC/CLI/Agent and the on-device HyperPulse Dynamic Island APK."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .adb_client import AdbClient

ISLAND_PKG = "com.hyperpulse.island"
ISLAND_RECEIVER = f"{ISLAND_PKG}/.IslandCommandReceiver"


def _shell_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'


class IslandBridge:
    """Controls and pushes live AI states onto the on-device Dynamic Island overlay."""

    def __init__(self, adb: AdbClient) -> None:
        self.adb = adb

    def install_and_grant(self, apk_path: Optional[Path] = None) -> dict:
        """Install HyperPulse Island APK and grant overlay/notification permissions via ADB."""
        apk = apk_path or (Path(__file__).resolve().parent.parent / "android-island" / "build" / "hyperpulse-island.apk")
        if not apk.exists():
            raise FileNotFoundError(f"APK not found at {apk}. Run ./android-island/build.sh first.")

        import subprocess

        serial = self.adb.resolve_serial()
        proc = subprocess.run(
            [self.adb.adb_bin, "-s", serial, "install", "-r", str(apk)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}

        grants = [
            f"appops set {ISLAND_PKG} SYSTEM_ALERT_WINDOW allow",
            f"pm grant {ISLAND_PKG} android.permission.POST_NOTIFICATIONS",
            f"appops set {ISLAND_PKG} RUN_IN_BACKGROUND allow",
            f"appops set {ISLAND_PKG} RUN_ANY_IN_BACKGROUND allow",
            f"dumpsys deviceidle whitelist +{ISLAND_PKG}",
        ]
        grant_results = []
        for cmd in grants:
            res = self.adb.shell(cmd)
            grant_results.append({"command": cmd, "ok": res.ok})

        return {"ok": True, "apk": str(apk), "grants": grant_results}

    def show(self) -> dict:
        """Show the Dynamic Island pill on the device."""
        res = self.adb.shell(f"am broadcast -n {ISLAND_RECEIVER} -a {ISLAND_PKG}.SHOW")
        return {"ok": res.ok, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}

    def hide(self) -> dict:
        """Hide the Dynamic Island pill on the device."""
        res = self.adb.shell(f"am broadcast -n {ISLAND_RECEIVER} -a {ISLAND_PKG}.HIDE")
        return {"ok": res.ok, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}

    def push(self, title: str, body: str = "", state: str = "done", expand: bool = True) -> dict:
        """Push an AI status update or response onto the Dynamic Island."""
        valid_states = {"idle", "thinking", "running", "done", "error"}
        st = state if state in valid_states else "done"
        exp_flag = "true" if expand else "false"
        cmd = (
            f"am broadcast -n {ISLAND_RECEIVER} -a {ISLAND_PKG}.UPDATE "
            f"--es title {_shell_quote(title)} "
            f"--es body {_shell_quote(body)} "
            f"--es state {st} "
            f"--ez expand {exp_flag}"
        )
        res = self.adb.shell(cmd)
        return {"ok": res.ok, "state": st, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}
