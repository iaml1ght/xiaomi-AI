"""HyperOS CN Control & Privacy Guard (non-root via UID 2000)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from .adb_client import AdbClient


@dataclass(frozen=True)
class HyperSettingKnob:
    """Describes a human-friendly HyperOS setting or privacy toggle."""

    id: str
    title_vi: str
    title_en: str
    description_vi: str
    namespace: str  # system | secure | global
    key: str
    safe_off_value: str
    default_on_value: str


HYPEROS_KNOBS: List[HyperSettingKnob] = [
    HyperSettingKnob(
        id="power_long_press",
        title_vi="Bấm giữ nút nguồn 0.5s gọi XiaoAI",
        title_en="Power button 0.5s triggers XiaoAI",
        description_vi="Tắt để giữ nút nguồn hiện menu Tắt nguồn / Khởi động lại chuẩn thay vì bật AI tiếng Trung.",
        namespace="system",
        key="long_press_power_key",
        safe_off_value="none",
        default_on_value="launch_voice_assistant",
    ),
    HyperSettingKnob(
        id="gesture_line_wakeup",
        title_vi="Chạm đúp / giữ đáy màn hình gọi XiaoAI",
        title_en="Bottom gesture bar triggers XiaoAI",
        description_vi="Thủ phạm hay bấm nhầm nhất khi vuốt đáy màn hình (vẫn chạy ngầm dù đã ẩn vạch điều hướng).",
        namespace="secure",
        key="gesture_line_wake_up",
        safe_off_value="none",
        default_on_value="long_press_and_double_click_gesture_line_wake_up",
    ),
    HyperSettingKnob(
        id="two_finger_hold",
        title_vi="Giữ 2 ngón tay nhận diện màn hình (XiaoAI)",
        title_en="2-finger hold XiaoAI screen recognition",
        description_vi="Tắt nếu hay đụng nhầm khi chơi game hoặc đọc báo.",
        namespace="system",
        key="two_gesture_long_press",
        safe_off_value="none",
        default_on_value="launch_xiaoai_screen_identification",
    ),
    HyperSettingKnob(
        id="three_finger_up",
        title_vi="Vuốt 3 ngón lên mở AI Memory",
        title_en="3-finger swipe up launches AI Memory",
        description_vi="Tắt cử chỉ vuốt 3 ngón lên nếu không dùng AI Memory của XiaoAI.",
        namespace="system",
        key="three_gesture_up",
        safe_off_value="none",
        default_on_value="launch_ai_memory",
    ),
]

PRIVACY_GUARD_RULES: List[dict] = [
    {
        "id": "aicr_read_sms",
        "package": "com.xiaomi.aicr",
        "op": "READ_SMS",
        "title_vi": "Chặn HyperAI Engine (aicr) đọc SMS nền",
        "title_en": "Block com.xiaomi.aicr background SMS reads",
        "restricted_mode": "ignore",
        "default_mode": "allow",
    },
    {
        "id": "aicr_read_clipboard",
        "package": "com.xiaomi.aicr",
        "op": "READ_CLIPBOARD",
        "title_vi": "Chặn HyperAI Engine (aicr) đọc Clipboard ngầm",
        "title_en": "Block com.xiaomi.aicr background clipboard reads",
        "restricted_mode": "ignore",
        "default_mode": "allow",
    },
    {
        "id": "aicr_fine_location",
        "package": "com.xiaomi.aicr",
        "op": "FINE_LOCATION",
        "title_vi": "Chặn HyperAI Engine (aicr) lấy GPS chính xác liên tục",
        "title_en": "Block com.xiaomi.aicr continuous fine location",
        "restricted_mode": "ignore",
        "default_mode": "allow",
    },
    {
        "id": "voiceassist_read_call_log",
        "package": "com.miui.voiceassist",
        "op": "READ_CALL_LOG",
        "title_vi": "Chặn XiaoAI đọc lịch sử cuộc gọi",
        "title_en": "Block XiaoAI call log reads",
        "restricted_mode": "ignore",
        "default_mode": "allow",
    },
    {
        "id": "voiceassist_read_clipboard",
        "package": "com.miui.voiceassist",
        "op": "READ_CLIPBOARD",
        "title_vi": "Chặn XiaoAI đọc Clipboard ngầm",
        "title_en": "Block XiaoAI background clipboard reads",
        "restricted_mode": "ignore",
        "default_mode": "allow",
    },
]


class HyperOSControl:
    """Provides bilingual VI/EN controls and privacy hardening for HyperOS CN."""

    def __init__(self, adb: AdbClient, snapshot_dir: Optional[Path] = None) -> None:
        self.adb = adb
        self.snapshot_dir = snapshot_dir or (Path.home() / ".hyperpulse" / "snapshots")

    def inspect_state(self) -> dict:
        """Read current values of all HyperOS AI trigger knobs and privacy rules."""
        knobs_state = []
        for knob in HYPEROS_KNOBS:
            val = self.adb.shell(f"settings get {knob.namespace} {knob.key}").stdout.strip()
            knobs_state.append(
                {
                    "id": knob.id,
                    "title_vi": knob.title_vi,
                    "title_en": knob.title_en,
                    "description_vi": knob.description_vi,
                    "namespace": knob.namespace,
                    "key": knob.key,
                    "current_value": val,
                    "is_active": val not in ("none", "null", "0", ""),
                    "safe_off_value": knob.safe_off_value,
                    "default_on_value": knob.default_on_value,
                }
            )

        privacy_state = []
        ops_cache: Dict[str, str] = {}
        for rule in PRIVACY_GUARD_RULES:
            pkg = rule["package"]
            if pkg not in ops_cache:
                ops_cache[pkg] = self.adb.shell(f"appops get {pkg}").stdout
            mode = "unknown"
            for line in ops_cache[pkg].splitlines():
                if line.strip().startswith(f"{rule['op']}:"):
                    mode = line.split(":", 1)[1].split(";")[0].strip().lower()
                    break
            privacy_state.append(
                {
                    **rule,
                    "current_mode": mode,
                    "is_hardened": mode in ("ignore", "deny"),
                }
            )

        assistant_role = self.adb.shell("cmd role get-role-holders android.app.role.ASSISTANT").stdout.strip()
        return {
            "assistant_role_holder": assistant_role,
            "knobs": knobs_state,
            "privacy_rules": privacy_state,
        }

    def save_snapshot(self) -> Path:
        """Save current control & privacy state before making modifications."""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        state = self.inspect_state()
        state["timestamp"] = int(time.time())
        path = self.snapshot_dir / f"controls_{state['timestamp']}.json"
        path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def set_knob(self, knob_id: str, enable: bool, dry_run: bool = False) -> dict:
        """Enable or disable a known HyperOS trigger knob safely."""
        knob = next((k for k in HYPEROS_KNOBS if k.id == knob_id), None)
        if not knob:
            raise ValueError(f"Unknown knob id: {knob_id}")
        target = knob.default_on_value if enable else knob.safe_off_value
        cmd = f"settings put {knob.namespace} {knob.key} {target}"
        if dry_run:
            return {"knob_id": knob_id, "dry_run": True, "command": cmd}
        snap = str(self.save_snapshot())
        res = self.adb.shell(cmd)
        return {"knob_id": knob_id, "snapshot": snap, "ok": res.ok, "value": target, "stderr": res.stderr.strip()}

    def set_privacy_rule(self, rule_id: str, harden: bool, dry_run: bool = False) -> dict:
        """Restrict or restore a sensitive Xiaomi AI appops permission."""
        rule = next((r for r in PRIVACY_GUARD_RULES if r["id"] == rule_id), None)
        if not rule:
            raise ValueError(f"Unknown privacy rule id: {rule_id}")
        mode = rule["restricted_mode"] if harden else rule["default_mode"]
        cmd = f"appops set {rule['package']} {rule['op']} {mode}"
        if dry_run:
            return {"rule_id": rule_id, "dry_run": True, "command": cmd}
        snap = str(self.save_snapshot())
        res = self.adb.shell(cmd)
        return {"rule_id": rule_id, "snapshot": snap, "ok": res.ok, "mode": mode, "stderr": res.stderr.strip()}
