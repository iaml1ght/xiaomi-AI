"""ADB subprocess wrapper for non-root device inspection and control."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import List, Optional


class AdbError(RuntimeError):
    """Raised when an ADB command fails or no target device is available."""


@dataclass
class AdbDevice:
    """Represents a connected ADB device."""

    serial: str
    state: str
    model: str = ""
    product: str = ""
    device: str = ""


@dataclass
class CmdResult:
    """Captures stdout, stderr, and return code from an ADB command."""

    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class AdbClient:
    """Thin, testable ADB client operating via standard `adb` binary."""

    def __init__(self, serial: Optional[str] = None, adb_bin: str = "adb", timeout: int = 15) -> None:
        self.serial = serial
        self.adb_bin = adb_bin
        self.timeout = timeout

    def _base_cmd(self, serial: Optional[str] = None) -> List[str]:
        target = serial or self.serial
        if target:
            return [self.adb_bin, "-s", target]
        return [self.adb_bin]

    def list_devices(self) -> List[AdbDevice]:
        """Return all devices reported by `adb devices -l`."""
        proc = subprocess.run(
            [self.adb_bin, "devices", "-l"],
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        if proc.returncode != 0:
            raise AdbError(proc.stderr.strip() or "Failed to run `adb devices -l`")

        devices: List[AdbDevice] = []
        for line in proc.stdout.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            kv = dict(item.split(":", 1) for item in parts[2:] if ":" in item)
            devices.append(
                AdbDevice(
                    serial=serial,
                    state=state,
                    model=kv.get("model", ""),
                    product=kv.get("product", ""),
                    device=kv.get("device", ""),
                )
            )
        return devices

    def resolve_serial(self) -> str:
        """Return explicit serial or the single connected `device` serial."""
        if self.serial:
            return self.serial
        ready = [d for d in self.list_devices() if d.state == "device"]
        if not ready:
            raise AdbError("No authorized ADB device connected. Enable USB/Wireless Debugging first.")
        if len(ready) > 1:
            serials = ", ".join(d.serial for d in ready)
            raise AdbError(f"Multiple ADB devices connected ({serials}); specify --serial.")
        self.serial = ready[0].serial
        return self.serial

    def connect(self, host_port: str) -> CmdResult:
        """Connect to a wireless ADB endpoint (ip:port)."""
        proc = subprocess.run(
            [self.adb_bin, "connect", host_port],
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        return CmdResult(proc.returncode, proc.stdout.strip(), proc.stderr.strip())

    def shell(self, command: str, timeout: Optional[int] = None) -> CmdResult:
        """Execute a shell command on the target device."""
        serial = self.resolve_serial()
        proc = subprocess.run(
            self._base_cmd(serial) + ["shell", command],
            capture_output=True,
            text=True,
            timeout=timeout or self.timeout,
        )
        return CmdResult(proc.returncode, proc.stdout, proc.stderr)

    def exec_out_bytes(self, args: List[str], timeout: Optional[int] = None) -> bytes:
        """Run `adb exec-out ...` and return raw stdout bytes (e.g., PNG screencap)."""
        serial = self.resolve_serial()
        proc = subprocess.run(
            self._base_cmd(serial) + ["exec-out"] + args,
            capture_output=True,
            timeout=timeout or self.timeout,
        )
        if proc.returncode != 0:
            raise AdbError(proc.stderr.decode("utf-8", errors="replace").strip() or "exec-out failed")
        return proc.stdout

    def get_device_info(self) -> dict:
        """Fetch key device properties (model, HyperOS version, Android version, region)."""
        script = (
            "echo model=$(getprop ro.product.model); "
            "echo market=$(getprop ro.product.marketname); "
            "echo os=$(getprop ro.build.version.incremental); "
            "echo android=$(getprop ro.build.version.release); "
            "echo region=$(getprop ro.miui.region); "
            "echo locale=$(getprop ro.product.locale)"
        )
        res = self.shell(script)
        info: dict = {"serial": self.resolve_serial()}
        for line in res.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
        return info

    def get_foreground_package(self) -> str:
        """Detect the current foreground app package name safely."""
        res = self.shell("dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | head -n 5")
        for line in res.stdout.splitlines():
            m = re.search(r"([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)/", line)
            if m:
                return m.group(1)
        return ""
