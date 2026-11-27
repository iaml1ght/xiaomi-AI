"""Local FastAPI server and REST API for the HyperPulse Web Dashboard."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .adb_client import AdbClient, AdbError
from .agent_engine import GuardrailViolation, MobileAgentEngine, Workflow, WorkflowStep
from .hyperos_control import HyperOSControl
from .island_bridge import IslandBridge
from .notification_doctor import NotificationDoctor
from .screen_translator import ScreenTranslator

STATIC_DIR = Path(__file__).parent / "static"


class IslandPushRequest(BaseModel):
    title: str
    body: str = ""
    state: str = "done"
    expand: bool = True


class FixRequest(BaseModel):
    packages: List[str]
    disable_cached_freezer: bool = False
    dry_run: bool = False


class KnobToggleRequest(BaseModel):
    knob_id: str
    enable: bool
    dry_run: bool = False


class PrivacyToggleRequest(BaseModel):
    rule_id: str
    harden: bool
    dry_run: bool = False


class TranslateRequest(BaseModel):
    target_lang: str = "Vietnamese"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class WorkflowReplayRequest(BaseModel):
    name: str
    goal: str = ""
    steps: List[dict]
    dry_run: bool = False


class CompileGoalRequest(BaseModel):
    goal: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    save: bool = True


def create_app(adb: Optional[AdbClient] = None) -> FastAPI:
    """Create FastAPI app wired to the given or default AdbClient."""
    client = adb or AdbClient()
    doctor = NotificationDoctor(client)
    controls = HyperOSControl(client)
    translator = ScreenTranslator(client)
    agent = MobileAgentEngine(client)
    island = IslandBridge(client)

    app = FastAPI(title="HyperPulse", version="0.1.0")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/api/devices")
    def api_devices() -> dict:
        try:
            devices = [asdict(d) for d in client.list_devices()]
            return {"ok": True, "devices": devices}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/doctor")
    def api_doctor() -> dict:
        try:
            report = doctor.diagnose()
            return {"ok": True, "report": asdict(report)}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/doctor/fix")
    def api_doctor_fix(req: FixRequest) -> dict:
        try:
            result = doctor.fix_all(
                req.packages,
                disable_cached_freezer=req.disable_cached_freezer,
                dry_run=req.dry_run,
            )
            return {"ok": True, **result}
        except (AdbError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/doctor/heartbeat")
    def api_doctor_heartbeat() -> dict:
        try:
            return {"ok": True, **doctor.send_fcm_heartbeat()}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/doctor/open-autostart")
    def api_open_autostart() -> dict:
        try:
            return {"ok": True, **doctor.open_autostart_settings()}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/controls")
    def api_controls() -> dict:
        try:
            return {"ok": True, **controls.inspect_state()}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/controls/knob")
    def api_controls_knob(req: KnobToggleRequest) -> dict:
        try:
            return {"ok": True, **controls.set_knob(req.knob_id, req.enable, dry_run=req.dry_run)}
        except (AdbError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/controls/privacy")
    def api_controls_privacy(req: PrivacyToggleRequest) -> dict:
        try:
            return {"ok": True, **controls.set_privacy_rule(req.rule_id, req.harden, dry_run=req.dry_run)}
        except (AdbError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/translate")
    def api_translate(req: TranslateRequest) -> dict:
        try:
            res = translator.capture_and_translate(
                target_lang=req.target_lang,
                api_key=req.api_key,
                base_url=req.base_url,
                model=req.model,
            )
            return {"ok": True, **res}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/api/agent/workflows")
    def api_agent_workflows() -> dict:
        return {"ok": True, "workflows": agent.list_workflows()}

    @app.post("/api/agent/replay")
    def api_agent_replay(req: WorkflowReplayRequest) -> dict:
        try:
            wf = Workflow(
                name=req.name,
                goal=req.goal,
                steps=[WorkflowStep(**s) for s in req.steps],
            )
            return {"ok": True, **agent.replay_workflow(wf, dry_run=req.dry_run)}
        except GuardrailViolation as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (AdbError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/agent/compile")
    def api_agent_compile(req: CompileGoalRequest) -> dict:
        try:
            wf = agent.compile_goal_with_llm(
                req.goal,
                api_key=req.api_key,
                base_url=req.base_url,
                model=req.model,
            )
            saved_path = str(agent.save_workflow(wf)) if req.save else None
            return {"ok": True, "workflow": asdict(wf), "saved_to": saved_path}
        except GuardrailViolation as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/island/install")
    def api_island_install() -> dict:
        try:
            return island.install_and_grant()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/island/show")
    def api_island_show() -> dict:
        try:
            return {"ok": True, **island.show()}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/island/hide")
    def api_island_hide() -> dict:
        try:
            return {"ok": True, **island.hide()}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/island/push")
    def api_island_push(req: IslandPushRequest) -> dict:
        try:
            return {"ok": True, **island.push(req.title, req.body, state=req.state, expand=req.expand)}
        except AdbError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return app
