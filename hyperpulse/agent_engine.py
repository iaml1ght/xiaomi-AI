"""Self-Healing Mobile AI Agent (Compile-Once, Replay-Zero-Token) with strict Bank/VNeID guardrails."""

from __future__ import annotations

import json
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

import requests

from .adb_client import AdbClient

BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")

# Hard safety boundary: never inspect UI or inject input inside banking, e-wallet, or national ID apps.
SENSITIVE_PACKAGE_PREFIXES = (
    "com.vnid",
    "com.mbmobile",
    "vn.com.techcombank",
    "com.VCB",
    "com.vnpay",
    "com.mservice.momotransfer",
    "vn.com.vng.zalopay",
    "com.tpb",
    "com.acb",
    "com.bidv",
    "com.vietinbank",
    "com.sacombank",
    "vn.com.vpbank",
    "com.vib",
    "com.hdbank",
    "com.ocb",
)


class GuardrailViolation(PermissionError):
    """Raised when the AI agent attempts to interact with a protected banking/ID package."""


@dataclass
class UiElement:
    """Compact representation of a clickable/readable Android node (token-efficient)."""

    index: int
    text: str
    desc: str
    res_id: str
    cls: str
    clickable: bool
    center_x: int
    center_y: int


@dataclass
class WorkflowStep:
    """A deterministic replayable action with optional semantic fallback target."""

    action: str  # launch | tap_selector | tap_xy | swipe | input_text | keyevent | wait
    value: str = ""
    selector_text: str = ""
    selector_id: str = ""
    x: int = 0
    y: int = 0
    x2: int = 0
    y2: int = 0
    duration_ms: int = 300
    description: str = ""


@dataclass
class Workflow:
    """Saved compile-once / replay-0-token workflow."""

    name: str
    goal: str
    steps: List[WorkflowStep] = field(default_factory=list)
    created_at: int = field(default_factory=lambda: int(time.time()))


def is_sensitive_package(package: str) -> bool:
    """Return True if the package belongs to a protected banking, wallet, or national ID app."""
    pkg = (package or "").strip()
    return any(pkg == p or pkg.startswith(p + ".") or pkg.startswith(p) for p in SENSITIVE_PACKAGE_PREFIXES)


def compact_ui_tree(xml_text: str, max_nodes: int = 80) -> List[UiElement]:
    """Parse Android uiautomator XML into compact, token-efficient interactive elements."""
    root = ET.fromstring(xml_text)
    elements: List[UiElement] = []
    for node in root.iter("node"):
        text = (node.attrib.get("text") or "").strip()
        desc = (node.attrib.get("content-desc") or "").strip()
        res_id = (node.attrib.get("resource-id") or "").strip()
        clickable = node.attrib.get("clickable") == "true"
        if not (text or desc or clickable):
            continue
        m = BOUNDS_RE.match(node.attrib.get("bounds", ""))
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        if x2 <= x1 or y2 <= y1:
            continue
        elements.append(
            UiElement(
                index=len(elements),
                text=text,
                desc=desc,
                res_id=res_id,
                cls=(node.attrib.get("class") or "").split(".")[-1],
                clickable=clickable,
                center_x=(x1 + x2) // 2,
                center_y=(y1 + y2) // 2,
            )
        )
        if len(elements) >= max_nodes:
            break
    return elements


def find_matching_element(elements: List[UiElement], text: str = "", res_id: str = "") -> Optional[UiElement]:
    """Locate an element in the live UI tree by resource-id or text/content-desc."""
    if res_id:
        for el in elements:
            if el.res_id == res_id or el.res_id.endswith("/" + res_id):
                return el
    if text:
        low = text.lower()
        for el in elements:
            if el.text.lower() == low or el.desc.lower() == low:
                return el
        for el in elements:
            if low in el.text.lower() or low in el.desc.lower():
                return el
    return None


class MobileAgentEngine:
    """Executes and replays non-root UI automation via ADB shell UID 2000."""

    def __init__(self, adb: AdbClient, workflow_dir: Optional[Path] = None) -> None:
        self.adb = adb
        self.workflow_dir = workflow_dir or Path("workflows")

    def assert_safe_foreground(self) -> str:
        """Abort immediately if the foreground app is a protected bank/wallet/VNeID app."""
        fg = self.adb.get_foreground_package()
        if is_sensitive_package(fg):
            raise GuardrailViolation(f"Blocked by guardrail: {fg} is a protected banking/ID app.")
        return fg

    def dump_elements(self) -> List[UiElement]:
        """Fetch live UI tree elements after checking foreground safety."""
        self.assert_safe_foreground()
        res = self.adb.shell(
            "uiautomator dump /data/local/tmp/hp_agent.xml >/dev/null 2>&1 && cat /data/local/tmp/hp_agent.xml && rm -f /data/local/tmp/hp_agent.xml"
        )
        if not res.ok or "<hierarchy" not in res.stdout:
            return []
        idx = res.stdout.find("<hierarchy")
        return compact_ui_tree(res.stdout[idx:])

    def execute_step(self, step: WorkflowStep, dry_run: bool = False) -> dict:
        """Execute a single deterministic workflow step, resolving selectors dynamically."""
        if step.action == "launch":
            if is_sensitive_package(step.value):
                raise GuardrailViolation(f"Blocked by guardrail: cannot launch protected app {step.value}")
            cmd = f"monkey -p {step.value} -c android.intent.category.LAUNCHER 1"
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok, "detail": step.value}

        self.assert_safe_foreground()

        if step.action == "tap_selector":
            elements = self.dump_elements()
            match = find_matching_element(elements, text=step.selector_text, res_id=step.selector_id)
            if not match:
                return {
                    "action": step.action,
                    "ok": False,
                    "needs_heal": True,
                    "error": f"Selector not found: text={step.selector_text!r} id={step.selector_id!r}",
                }
            cmd = f"input tap {match.center_x} {match.center_y}"
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok, "tapped": [match.center_x, match.center_y]}

        if step.action == "tap_xy":
            cmd = f"input tap {step.x} {step.y}"
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok, "tapped": [step.x, step.y]}

        if step.action == "swipe":
            cmd = f"input swipe {step.x} {step.y} {step.x2} {step.y2} {step.duration_ms}"
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok}

        if step.action == "input_text":
            safe_txt = step.value.replace(" ", "%s").replace('"', '\\"')
            cmd = f'input text "{safe_txt}"'
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok}

        if step.action == "keyevent":
            cmd = f"input keyevent {step.value}"
            if dry_run:
                return {"action": step.action, "dry_run": True, "command": cmd}
            res = self.adb.shell(cmd)
            return {"action": step.action, "ok": res.ok}

        if step.action == "wait":
            secs = float(step.value or "1")
            if not dry_run:
                time.sleep(min(secs, 10.0))
            return {"action": step.action, "ok": True, "waited": secs}

        raise ValueError(f"Unsupported workflow action: {step.action}")

    def replay_workflow(self, workflow: Workflow, dry_run: bool = False) -> dict:
        """Replay a saved workflow with ZERO LLM tokens unless self-healing is triggered."""
        logs = []
        for idx, step in enumerate(workflow.steps):
            outcome = self.execute_step(step, dry_run=dry_run)
            logs.append({"step": idx + 1, **outcome})
            if not outcome.get("ok", True) and not dry_run:
                return {"workflow": workflow.name, "completed": False, "tokens_used": 0, "logs": logs}
        return {"workflow": workflow.name, "completed": True, "tokens_used": 0, "logs": logs}

    def compile_goal_with_llm(
        self,
        goal: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Workflow:
        """Compile a natural-language goal + current UI tree into a deterministic Workflow JSON."""
        key = api_key or os.getenv("HYPERPULSE_LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        if not key:
            raise RuntimeError("Missing API key (BYOK). Set HYPERPULSE_LLM_API_KEY or pass api_key.")
        elements = self.dump_elements()
        fg = self.adb.get_foreground_package()
        endpoint = (base_url or os.getenv("HYPERPULSE_LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        mdl = model or os.getenv("HYPERPULSE_LLM_MODEL") or "gpt-4o-mini"

        ui_json = json.dumps([asdict(e) for e in elements], ensure_ascii=False)
        prompt = (
            "Convert the user goal into a JSON array of Android ADB workflow steps.\n"
            "Allowed actions: launch(value=pkg), tap_selector(selector_text, selector_id), "
            "tap_xy(x, y), swipe(x, y, x2, y2, duration_ms), input_text(value), keyevent(value), wait(value).\n"
            "Never target banking apps or VNeID. Output ONLY valid JSON: {\"name\": \"...\", \"steps\": [...]}.\n"
            f"Foreground package: {fg}\nUser goal: {goal}\nVisible UI elements:\n{ui_json}"
        )
        resp = requests.post(
            f"{endpoint}/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": mdl, "temperature": 0.1, "messages": [{"role": "user", "content": prompt}]},
            timeout=30,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        parsed = json.loads(match.group(0) if match else raw)
        steps = [WorkflowStep(**s) for s in parsed.get("steps", [])]
        return Workflow(name=parsed.get("name", "custom_workflow"), goal=goal, steps=steps)

    def list_workflows(self) -> List[dict]:
        """List saved JSON workflows on disk."""
        if not self.workflow_dir.exists():
            return []
        items = []
        for path in sorted(self.workflow_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                items.append({"file": path.name, "name": data.get("name", path.stem), "goal": data.get("goal", ""), "steps": data.get("steps", [])})
            except Exception:
                continue
        return items

    def save_workflow(self, workflow: Workflow) -> Path:
        """Persist a Workflow object as JSON for 0-token future replay."""
        self.workflow_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", workflow.name).strip("_") or "workflow"
        path = self.workflow_dir / f"{slug}.json"
        path.write_text(json.dumps(asdict(workflow), indent=2, ensure_ascii=False), encoding="utf-8")
        return path
