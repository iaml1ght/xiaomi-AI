# ⚡ HyperPulse

**Zero-Root HyperOS Survival Kit · 5-Layer Notification Doctor · Instant Screen Translator · Self-Healing Mobile AI Agent**

[![CI](https://github.com/iaml1ght/hyperpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/iaml1ght/hyperpulse/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Zero Root](https://img.shields.io/badge/Root-Not%20Required-22c55e.svg)
![Bank Safe](https://img.shields.io/badge/AccessibilityService-Zero%20(Bank%2FVNeID%20Safe)-38bdf8.svg)

HyperPulse is built for **primary phones** running Xiaomi **HyperOS China ROM** (and Android devices in general) where unlocking the bootloader, rooting, or enabling `AccessibilityService` is unacceptable because of **banking apps and digital ID (e.g., VNeID)**.

---

## Why HyperPulse? (Vấn đề thực tế giải quyết)

1. **Delayed Notifications on HyperOS CN (Cay nhất trên máy nội địa)**
   HyperOS throttles background notifications across **5 separate layers** — fixing only Battery Saver is never enough:
   - **Layer 1 (`greezer` / Millet Freezer):** Freezes app `NET_SOCKET` seconds after screen-off (even Google Play Services / FCM!).
   - **Layer 2 (`MIUIOP(10008)` AutoStart & `10021`):** Blocks apps from waking up when FCM push arrives.
   - **Layer 3 (`PowerKeeper` Hide Mode):** Applies hidden power scenarios per package.
   - **Layer 4 (Android Doze & Standby Buckets):** Pushes apps like Banking/Mail down to `bucket=40 (RARE)`.
   - **Layer 5 (Long FCM Heartbeat):** Default `mtalk.google.com:5228` heartbeat (~14.8 min) exceeds home/mobile NAT timeouts.
2. **Language Barrier & XiaoAI Blacklist**
   XiaoAI (`com.miui.voiceassist`) is Chinese-only and blocks screen recognition on apps listed in `xiaoai_recognize_appblacklist` (e.g., Zalo, SystemUI, Home, Camera). HyperPulse extracts exact UTF-8 UI trees + screenshots via ADB (`UID 2000`) and translates with your own BYOK key.
3. **Accidental XiaoAI Triggers & Background AI Telemetry**
   Bilingual VI/EN controls to disable accidental triggers (0.5s power button, hidden gesture-line wake-up, 2-finger hold, 3-finger swipe) and restrict `com.xiaomi.aicr` / `com.miui.voiceassist` background `READ_SMS` / `READ_CLIPBOARD` / `FINE_LOCATION` permissions — with automatic **snapshot before every change**.
4. **Self-Healing Mobile AI Agent (Compile-Once, Replay-Zero-Token)**
   Compile repetitive tasks once with your LLM (BYOK: OpenAI / Gemini / DeepSeek / Ollama), save as a deterministic JSON workflow, and **replay at 0 token cost**. Hard-coded guardrails block automated interaction with banking, wallet, and VNeID packages.

---

## Architecture

```text
+-----------------------------------------------------------------------+
|                    HyperPulse Web UI / CLI (Python)                   |
|  [Notification Doctor] [HyperOS Controls] [Translator] [AI Agent]     |
+-----------------------------------+-----------------------------------+
                                    | ADB (USB / Wireless Debugging, UID 2000)
                                    v
+-----------------------------------------------------------------------+
|               Non-Root HyperOS / Android Device (No Accessibility)    |
|  - appops (10008, 10021, READ_SMS, READ_CLIPBOARD, FINE_LOCATION)     |
|  - dumpsys greezer / deviceidle whitelist / powerkeeper / GcmService  |
|  - uiautomator dump (XML) + screencap -p + input tap/swipe/text       |
|  - Hard Guardrail: Banking & VNeID packages blocked from UI automation|
+-----------------------------------------------------------------------+
```

---

## Quickstart

### 1. Prerequisites
- Python `>= 3.10`
- `adb` (`android-tools`) installed on your machine
- Optional: `tesseract` (`tesseract-ocr`) for offline image-canvas OCR
- Enable **Developer Options → USB Debugging** or **Wireless Debugging** on your phone

### 2. Install & Run
```bash
git clone https://github.com/iaml1ght/xiaomi-AI.git
cd hyperpulse
pip install -e .

# Launch the bilingual Web Dashboard (http://127.0.0.1:8787)
hyperpulse ui
```

### 3. CLI Usage
```bash
# 1. Scan all 5 notification throttling layers
hyperpulse doctor

# 2. Fix delayed notifications for Zalo, Messenger, Telegram, Gmail (snapshots automatically)
hyperpulse fix com.zing.zalo com.facebook.orca org.telegram.messenger com.google.android.gm

# 3. Send FCM heartbeat keep-alive
hyperpulse heartbeat

# 4. Inspect & harden XiaoAI / HyperAI triggers and privacy appops
hyperpulse controls
hyperpulse set-knob gesture_line_wakeup          # Disable bottom-bar XiaoAI trigger
hyperpulse set-privacy aicr_read_sms             # Block com.xiaomi.aicr background SMS reads

# 5. Capture & translate current screen (BYOK optional)
export HYPERPULSE_LLM_API_KEY="sk-..."
hyperpulse translate --lang Vietnamese

# 6. Replay a saved 0-token workflow (dry-run supported)
hyperpulse replay workflows/sample_daily_check.json --dry-run

# 7. Build & install the on-device Dynamic Island AI APK (Zero-Root, Zero-Accessibility)
./android-island/build.sh
hyperpulse island install
hyperpulse island push --title "HyperPulse AI" --body "Ready on Dynamic Island!" --state done
```

---

## Security & Privacy Guarantees
- **Zero Root & Zero `AccessibilityService`**: Never triggers banking/VNeID accessibility tamper checks.
- **Hard Banking & ID Guardrail**: `agent_engine.py` refuses to dump UI or inject input whenever a protected banking, e-wallet, or `com.vnid` package is in the foreground.
- **Snapshot First**: Every mutation writes a timestamped JSON snapshot to `~/.hyperpulse/snapshots/` so changes can be audited or rolled back.

## Roadmap
See [PLAN.md](PLAN.md) for Phase 2 (Standalone Android APK powered by Shizuku + `VoiceInteractionService`).

## Support & Donate
If HyperPulse saved you from missed messages or Chinese menus, consider giving the repo a ⭐ **Star**!
- GitHub Sponsors / BuyMeACoffee: *(add your link)*
- VietQR / MoMo (VN Community): *(add your QR / account)*

## License
[MIT](LICENSE)
