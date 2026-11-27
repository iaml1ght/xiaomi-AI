"""5-layer HyperOS notification delay diagnostic and non-root fixer."""

from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .adb_client import AdbClient

PKG_RE = re.compile(r"^[a-zA-Z0-9_.]+$")

DEFAULT_TARGET_APPS: Dict[str, str] = {
    "com.google.android.gms": "Google Play Services (FCM)",
    "com.zing.zalo": "Zalo",
    "com.facebook.orca": "Messenger",
    "org.telegram.messenger": "Telegram",
    "com.google.android.gm": "Gmail",
    "com.mbmobile": "MB Bank",
    "vn.com.techcombank.bb.app": "Techcombank",
    "vn.com.vng.zalopay": "ZaloPay",
    "com.mservice.momotransfer": "MoMo",
}

BUCKET_LABELS = {
    5: "EXEMPTED",
    10: "ACTIVE",
    20: "WORKING_SET",
    30: "FREQUENT",
    40: "RARE",
    45: "RESTRICTED",
    50: "NEVER",
}


def validate_package(package: str) -> str:
    """Ensure package name is safe for shell interpolation."""
    if not PKG_RE.match(package):
        raise ValueError(f"Invalid Android package name: {package!r}")
    return package


@dataclass
class AppNotificationHealth:
    """Diagnostic report across all 5 HyperOS throttling layers for one package."""

    package: str
    label: str
    installed: bool = False
    uid: Optional[int] = None
    doze_whitelisted: bool = False
    standby_bucket: Optional[int] = None
    standby_bucket_label: str = "UNKNOWN"
    autostart_10008: str = "unknown"
    bg_start_10021: str = "unknown"
    run_in_background: str = "unknown"
    run_any_in_background: str = "unknown"
    powerkeeper_scenario: Optional[int] = None
    greezer_recent_freezes: int = 0
    greezer_last_reason: str = ""
    score: int = 0
    status: str = "RED"
    issues: List[str] = field(default_factory=list)


@dataclass
class SystemNotificationReport:
    """Full device notification diagnostic snapshot."""

    device: dict
    fcm_connected: bool
    fcm_endpoint: str
    fcm_heartbeat_ms: Optional[int]
    greezer_enabled: bool
    cached_apps_freezer: str
    apps: List[AppNotificationHealth]


def _parse_appops_mode(output: str, op_name: str) -> str:
    pattern = re.compile(rf"(?:^|\s){re.escape(op_name)}:\s*([a-zA-Z_]+)", re.MULTILINE)
    m = pattern.search(output)
    return m.group(1).lower() if m else "unknown"


def _parse_fcm_heartbeat(gcm_output: str) -> tuple[bool, str, Optional[int]]:
    connected = False
    endpoint = ""
    heartbeat_ms: Optional[int] = None
    for line in gcm_output.splitlines():
        if "connected=" in line:
            endpoint = line.split("connected=", 1)[1].strip()
            connected = bool(endpoint) and "null" not in endpoint.lower()
        if "heartbeat_interval:" in line:
            m = re.search(r"heartbeat_interval:\s*(\d+)", line)
            if m:
                heartbeat_ms = int(m.group(1))
    return connected, endpoint, heartbeat_ms


class NotificationDoctor:
    """Diagnoses and safely remediates HyperOS non-root notification delays."""

    def __init__(self, adb: AdbClient, snapshot_dir: Optional[Path] = None) -> None:
        self.adb = adb
        self.snapshot_dir = snapshot_dir or (Path.home() / ".hyperpulse" / "snapshots")

    def diagnose(self, packages: Optional[Dict[str, str]] = None) -> SystemNotificationReport:
        """Inspect all 5 HyperOS background/notification layers on the connected device."""
        targets = packages or DEFAULT_TARGET_APPS
        device_info = self.adb.get_device_info()

        installed_raw = self.adb.shell("pm list packages").stdout
        installed_set = {
            line.replace("package:", "").strip()
            for line in installed_raw.splitlines()
            if line.startswith("package:")
        }

        whitelist_raw = self.adb.shell("dumpsys deviceidle whitelist").stdout
        whitelisted_pkgs = set()
        for line in whitelist_raw.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                whitelisted_pkgs.add(parts[1])

        greezer_raw = self.adb.shell("dumpsys greezer").stdout
        greezer_enabled = "enable=true" in greezer_raw
        cached_freezer = self.adb.shell("settings get global cached_apps_freezer").stdout.strip()

        pk_raw = self.adb.shell("dumpsys activity service com.miui.powerkeeper").stdout
        pk_scenarios: Dict[str, int] = {}
        for m in re.finditer(r"package:([a-zA-Z0-9_.]+)\s+scenario:(\d+)", pk_raw):
            pk_scenarios[m.group(1)] = int(m.group(2))

        gcm_raw = self.adb.shell("dumpsys activity service com.google.android.gms/.gcm.GcmService").stdout
        fcm_connected, fcm_endpoint, fcm_heartbeat_ms = _parse_fcm_heartbeat(gcm_raw)

        # Map uid -> freeze events in greezer history
        uid_freezes: Dict[int, List[str]] = {}
        for line in greezer_raw.splitlines():
            m = re.search(r"FZ uid = (\d+).*?reason : ([^\s]+)", line)
            if m:
                uid = int(m.group(1))
                uid_freezes.setdefault(uid, []).append(m.group(2))

        results: List[AppNotificationHealth] = []
        for pkg, label in targets.items():
            validate_package(pkg)
            health = AppNotificationHealth(package=pkg, label=label)
            if pkg not in installed_set:
                health.installed = False
                health.status = "NOT_INSTALLED"
                results.append(health)
                continue

            health.installed = True
            health.doze_whitelisted = pkg in whitelisted_pkgs
            health.powerkeeper_scenario = pk_scenarios.get(pkg)

            uid_res = self.adb.shell(f"dumpsys package {pkg} | grep -m1 appId=").stdout
            uid_m = re.search(r"appId=(\d+)", uid_res)
            if uid_m:
                health.uid = int(uid_m.group(1))
                fz_events = uid_freezes.get(health.uid, [])
                health.greezer_recent_freezes = len(fz_events)
                if fz_events:
                    health.greezer_last_reason = fz_events[-1]

            bucket_out = self.adb.shell(f"am get-standby-bucket {pkg}").stdout.strip()
            if bucket_out.isdigit():
                health.standby_bucket = int(bucket_out)
                health.standby_bucket_label = BUCKET_LABELS.get(health.standby_bucket, str(health.standby_bucket))

            ops_out = self.adb.shell(f"appops get {pkg}").stdout
            health.autostart_10008 = _parse_appops_mode(ops_out, "MIUIOP(10008)")
            health.bg_start_10021 = _parse_appops_mode(ops_out, "MIUIOP(10021)")
            health.run_in_background = _parse_appops_mode(ops_out, "RUN_IN_BACKGROUND")
            health.run_any_in_background = _parse_appops_mode(ops_out, "RUN_ANY_IN_BACKGROUND")

            score = 100
            issues: List[str] = []
            if not health.doze_whitelisted:
                score -= 20
                issues.append("Not in Doze battery whitelist")
            if health.standby_bucket is not None and health.standby_bucket > 20:
                score -= 20
                issues.append(f"Throttled standby bucket ({health.standby_bucket_label})")
            if health.autostart_10008 in ("ignore", "deny"):
                score -= 25
                issues.append(f"HyperOS AutoStart MIUIOP(10008)={health.autostart_10008}")
            if health.run_any_in_background in ("ignore", "deny") or health.run_in_background in ("ignore", "deny"):
                score -= 20
                issues.append("Background execution restricted in appops")
            if health.greezer_recent_freezes > 0:
                score -= 15
                issues.append(
                    f"Frozen {health.greezer_recent_freezes}x by greezer/Millet (last: {health.greezer_last_reason})"
                )
            if health.powerkeeper_scenario == 2:
                issues.append("PowerKeeper Hide Mode scenario=2 (set Battery Saver -> No restrictions in UI)")

            health.score = max(0, score)
            health.issues = issues
            health.status = "GREEN" if health.score >= 85 else ("YELLOW" if health.score >= 60 else "RED")
            results.append(health)

        return SystemNotificationReport(
            device=device_info,
            fcm_connected=fcm_connected,
            fcm_endpoint=fcm_endpoint,
            fcm_heartbeat_ms=fcm_heartbeat_ms,
            greezer_enabled=greezer_enabled,
            cached_apps_freezer=cached_freezer,
            apps=results,
        )

    def save_snapshot(self, packages: List[str]) -> Path:
        """Persist current notification-related settings before mutating."""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        report = self.diagnose({p: p for p in packages})
        payload = {
            "timestamp": int(time.time()),
            "cached_apps_freezer": report.cached_apps_freezer,
            "apps": [asdict(a) for a in report.apps],
        }
        snap_path = self.snapshot_dir / f"notif_{payload['timestamp']}.json"
        snap_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return snap_path

    def fix_package(self, package: str, dry_run: bool = False) -> dict:
        """Apply safe non-root UID 2000 notification fixes for a single package."""
        validate_package(package)
        commands = [
            f"appops set {package} RUN_IN_BACKGROUND allow",
            f"appops set {package} RUN_ANY_IN_BACKGROUND allow",
            f"appops set {package} 10008 allow",
            f"appops set {package} 10021 allow",
            f"dumpsys deviceidle whitelist +{package}",
            f"am set-standby-bucket {package} active",
        ]
        if dry_run:
            return {"package": package, "dry_run": True, "commands": commands, "results": []}

        results = []
        for cmd in commands:
            res = self.adb.shell(cmd)
            results.append({"command": cmd, "ok": res.ok, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()})
        return {"package": package, "dry_run": False, "results": results}

    def fix_all(self, packages: List[str], disable_cached_freezer: bool = False, dry_run: bool = False) -> dict:
        """Snapshot state, fix all requested packages, and optionally disable AOSP cached freezer."""
        clean_pkgs = [validate_package(p) for p in packages]
        snapshot = None if dry_run else str(self.save_snapshot(clean_pkgs))
        pkg_results = [self.fix_package(p, dry_run=dry_run) for p in clean_pkgs]
        global_actions = []
        if disable_cached_freezer:
            cmd = "settings put global cached_apps_freezer disabled"
            if dry_run:
                global_actions.append({"command": cmd, "dry_run": True})
            else:
                res = self.adb.shell(cmd)
                global_actions.append({"command": cmd, "ok": res.ok, "stderr": res.stderr.strip()})
        return {
            "snapshot": snapshot,
            "packages": pkg_results,
            "global_actions": global_actions,
        }

    def send_fcm_heartbeat(self) -> dict:
        """Broadcast GTALK/MCS heartbeat intents to keep Google FCM TCP socket alive across NATs."""
        out = []
        for action in (
            "com.google.android.intent.action.GTALK_HEARTBEAT",
            "com.google.android.intent.action.MCS_HEARTBEAT",
        ):
            res = self.adb.shell(f"am broadcast -a {action}")
            out.append({"action": action, "ok": res.ok, "stdout": res.stdout.strip()})
        return {"heartbeats": out}

    def open_autostart_settings(self) -> dict:
        """Open HyperOS AutoStart management screen on the phone for manual verification."""
        res = self.adb.shell(
            "am start -n com.miui.securitycenter/com.miui.permcenter.autostart.AutoStartManagementActivity"
        )
        return {"ok": res.ok, "stdout": res.stdout.strip(), "stderr": res.stderr.strip()}

    def restore_snapshot(self, snapshot_path: Path) -> dict:
        """Restore package bucket/whitelist/appops from a saved snapshot JSON."""
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        restored = []
        freezer = data.get("cached_apps_freezer")
        if freezer and freezer != "null":
            self.adb.shell(f"settings put global cached_apps_freezer {freezer}")
        for app in data.get("apps", []):
            if not app.get("installed"):
                continue
            pkg = validate_package(app["package"])
            if not app.get("doze_whitelisted"):
                self.adb.shell(f"dumpsys deviceidle whitelist -{pkg}")
            op10008 = app.get("autostart_10008")
            if op10008 in ("allow", "ignore", "deny", "default"):
                self.adb.shell(f"appops set {pkg} 10008 {op10008}")
            op10021 = app.get("bg_start_10021")
            if op10021 in ("allow", "ignore", "deny", "default"):
                self.adb.shell(f"appops set {pkg} 10021 {op10021}")
            bucket_label = (app.get("standby_bucket_label") or "").lower()
            if bucket_label in ("active", "working_set", "frequent", "rare", "restricted"):
                self.adb.shell(f"am set-standby-bucket {pkg} {bucket_label}")
            restored.append(pkg)
        return {"restored_packages": restored, "snapshot": str(snapshot_path)}
