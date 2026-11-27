"""Command-line interface for HyperPulse."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

import uvicorn

from .adb_client import AdbClient
from .agent_engine import MobileAgentEngine, Workflow, WorkflowStep
from .hyperos_control import HyperOSControl
from .island_bridge import IslandBridge
from .notification_doctor import NotificationDoctor
from .screen_translator import ScreenTranslator
from .web_server import create_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hyperpulse",
        description="HyperPulse — Zero-Root HyperOS Survival Kit & Self-Healing Mobile AI Agent",
    )
    parser.add_argument("--serial", help="ADB device serial (e.g. 192.168.1.207:38705)", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Diagnose 5-layer HyperOS notification throttling")

    fix_p = sub.add_parser("fix", help="Fix non-root notification delays for one or more packages")
    fix_p.add_argument("packages", nargs="+", help="Android package names (e.g. com.zing.zalo)")
    fix_p.add_argument("--disable-cached-freezer", action="store_true")
    fix_p.add_argument("--dry-run", action="store_true")

    sub.add_parser("heartbeat", help="Send FCM GTALK/MCS heartbeat broadcast")
    sub.add_parser("controls", help="Inspect HyperOS CN AI triggers and privacy guard status")

    knob_p = sub.add_parser("set-knob", help="Enable/disable a HyperOS trigger knob")
    knob_p.add_argument("knob_id")
    knob_p.add_argument("--enable", action="store_true")
    knob_p.add_argument("--dry-run", action="store_true")

    priv_p = sub.add_parser("set-privacy", help="Harden or restore a Xiaomi AI appops permission")
    priv_p.add_argument("rule_id")
    priv_p.add_argument("--restore", action="store_true")
    priv_p.add_argument("--dry-run", action="store_true")

    tr_p = sub.add_parser("translate", help="Capture screen & extract/translate text bypassing XiaoAI blacklist")
    tr_p.add_argument("--lang", default="Vietnamese")
    tr_p.add_argument("--api-key", default=None)
    tr_p.add_argument("--base-url", default=None)
    tr_p.add_argument("--model", default=None)

    rep_p = sub.add_parser("replay", help="Replay a saved 0-token workflow JSON")
    rep_p.add_argument("workflow_file")
    rep_p.add_argument("--dry-run", action="store_true")

    ui_p = sub.add_parser("ui", help="Launch local HyperPulse Web Dashboard")
    ui_p.add_argument("--host", default="127.0.0.1")
    ui_p.add_argument("--port", type=int, default=8787)

    isl_p = sub.add_parser("island", help="Control the on-device Dynamic Island AI overlay")
    isl_sub = isl_p.add_subparsers(dest="island_action", required=True)
    isl_sub.add_parser("install", help="Install HyperPulse Island APK and grant permissions")
    isl_sub.add_parser("show", help="Show Dynamic Island pill")
    isl_sub.add_parser("hide", help="Hide Dynamic Island pill")
    push_p = isl_sub.add_parser("push", help="Push AI status/text onto Dynamic Island")
    push_p.add_argument("--title", required=True)
    push_p.add_argument("--body", default="")
    push_p.add_argument("--state", default="done", choices=["idle", "thinking", "running", "done", "error"])
    push_p.add_argument("--no-expand", action="store_true")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    adb = AdbClient(serial=args.serial)

    if args.command == "doctor":
        report = NotificationDoctor(adb).diagnose()
        print(json.dumps(asdict(report), indent=2, ensure_ascii=False))
        return 0

    if args.command == "fix":
        res = NotificationDoctor(adb).fix_all(
            args.packages,
            disable_cached_freezer=args.disable_cached_freezer,
            dry_run=args.dry_run,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "heartbeat":
        print(json.dumps(NotificationDoctor(adb).send_fcm_heartbeat(), indent=2))
        return 0

    if args.command == "controls":
        print(json.dumps(HyperOSControl(adb).inspect_state(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "set-knob":
        print(json.dumps(HyperOSControl(adb).set_knob(args.knob_id, args.enable, dry_run=args.dry_run), indent=2))
        return 0

    if args.command == "set-privacy":
        res = HyperOSControl(adb).set_privacy_rule(args.rule_id, harden=not args.restore, dry_run=args.dry_run)
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "translate":
        res = ScreenTranslator(adb).capture_and_translate(
            target_lang=args.lang,
            api_key=args.api_key,
            base_url=args.base_url,
            model=args.model,
        )
        res.pop("image_base64", None)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.command == "replay":
        data = json.loads(Path(args.workflow_file).read_text(encoding="utf-8"))
        wf = Workflow(
            name=data["name"],
            goal=data.get("goal", ""),
            steps=[WorkflowStep(**s) for s in data.get("steps", [])],
        )
        print(json.dumps(MobileAgentEngine(adb).replay_workflow(wf, dry_run=args.dry_run), indent=2))
        return 0

    if args.command == "ui":
        app = create_app(adb)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0

    if args.command == "island":
        bridge = IslandBridge(adb)
        if args.island_action == "install":
            print(json.dumps(bridge.install_and_grant(), indent=2, ensure_ascii=False))
        elif args.island_action == "show":
            print(json.dumps(bridge.show(), indent=2, ensure_ascii=False))
        elif args.island_action == "hide":
            print(json.dumps(bridge.hide(), indent=2, ensure_ascii=False))
        elif args.island_action == "push":
            print(
                json.dumps(
                    bridge.push(
                        title=args.title,
                        body=args.body,
                        state=args.state,
                        expand=not args.no_expand,
                    ),
                    indent=2,
                    ensure_ascii=False,
                )
            )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
