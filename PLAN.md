# HyperPulse Master Plan & Architecture Roadmap

## 1. Problem Statement & Product Positioning
Users of Xiaomi / Redmi / POCO devices running **HyperOS China ROM** outside China (especially in Vietnam) face 4 recurring pain points:
1. **Severe Notification Delays**: HyperOS enforces 5 separate background throttling layers (`greezer`/Millet freezer, `MIUIOP(10008)` AutoStart blocks, `PowerKeeper` Hide Mode, Android Standby Buckets + Doze, and long FCM heartbeat intervals on NAT networks).
2. **Language Barrier & Restricted AI**: System menus and XiaoAI (`com.miui.voiceassist`) are Chinese-only, while `xiaoai_recognize_appblacklist` blocks Xiaomi's built-in screen recognition on apps like Zalo, SystemUI, Home, and Camera.
3. **Background AI Telemetry & Accidental Triggers**: `com.xiaomi.aicr` and `com.miui.voiceassist` hold privileged permissions (`READ_SMS`, `READ_CLIPBOARD_IN_BACKGROUND`, `FINE_LOCATION`, `CAPTURE_SECURE_VIDEO_OUTPUT`) and bind multiple accidental triggers (power button 0.5s, hidden gesture-line double/long press, 2-finger hold, 3-finger swipe up).
4. **Main-Phone Constraint (Non-Root, Bank & VNeID Safe)**: Users cannot root or enable `AccessibilityService` on their primary phone because Vietnamese banking apps (MB Bank, Techcombank, Agribank, VCB) and VNeID block or flag rooted / accessibility-controlled environments.

## 2. Core Design Principles
- **100% Non-Root**: Uses `UID 2000` (ADB / Shizuku shell) and standard Android interfaces — zero bootloader unlock, zero root, zero `AccessibilityService`.
- **Bank & VNeID Guardrail**: Hard-coded blocklist prevents the AI UI Agent from inspecting or injecting input into banking, e-wallet, and national ID packages.
- **Snapshot & 1-Click Undo**: Every system setting or `appops` mutation snapshots prior state to disk before applying changes.
- **Compile-Once, Replay-Zero-Token Agent**: Uses lightweight `uiautomator` XML trees first and saves verified runs as local JSON workflows (0 LLM tokens on replay; LLM invoked only for self-healing on unexpected UI changes).

## 3. Execution Phases

### Phase 1 — Desktop/ADB Companion Tool + Local Web Dashboard (Current Release `v0.1.0`)
- [x] **Module 1: 5-Layer Notification Doctor**
  - Live diagnostic across `greezer`, `appops` (`10008`, `10021`, `RUN_IN_BACKGROUND`, `RUN_ANY_IN_BACKGROUND`), `deviceidle whitelist`, `am get-standby-bucket`, `PowerKeeper` hide mode, and `GcmService` FCM heartbeat interval.
  - Safe 1-click non-root fixer (`appops allow`, `deviceidle whitelist +`, `standby-bucket active`, `cached_apps_freezer`, FCM heartbeat trigger, plus deep-link launch to exact MIUI AutoStart/Battery UI when needed).
- [x] **Module 2: HyperOS CN Control & Privacy Guard**
  - Bilingual VI/EN dashboard for power button (`long_press_power_key`), gesture line wake-up (`gesture_line_wake_up`), 2-finger/3-finger XiaoAI triggers, and `appops` restriction toggles for `com.xiaomi.aicr` & `com.miui.voiceassist` with snapshot restore.
- [x] **Module 3: Instant Screen Translator (Blacklist Bypass)**
  - Extracts screen text via `uiautomator dump` (exact UTF-8 Chinese/VI/EN + bounding boxes) with screenshot fallback (`screencap` + Tesseract OCR / BYOK Vision LLM) — completely bypassing `xiaoai_recognize_appblacklist`.
- [x] **Module 4: Self-Healing Mobile AI Agent**
  - Natural language -> XML/Screenshot perception -> ADB `input` actions -> JSON workflow recording & 0-token replay, guarded by Bank/VNeID blocklist.
- [x] **Packaging & CI**: CLI (`hyperpulse`), FastAPI Web UI, unit/API tests, MIT license, GitHub Actions CI.

### Phase 2 — Standalone Android App (Shizuku + `VoiceInteractionService`)
- [ ] **Android Core (No PC needed)**:
  - `VoiceInteractionService` replacing XiaoAI on 0.5s power-button hold.
  - On-device ML Kit / PaddleOCR screen translation overlay.
  - `NotificationListenerService` for passive bank balance -> personal expense tracker & Zalo/Telegram digest.
- [ ] **Shizuku Pro Module**:
  - Run Phase 1's exact verified `UID 2000` commands directly on-device via `moe.shizuku.privileged.api` without a laptop.
  - Background FCM heartbeat keeper + post-reboot/OTA drift detector.
