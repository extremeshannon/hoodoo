"""Forge Monitor HTTP contract. Agents push reports. Staff only read them."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import session_user
from app.forge import service
from app.forge.errors import ForgeReject
from app.forge.models import ForgeAgent
from sqlalchemy import select

from app.mfg.deps import permission_codes, user_can
from app.mfg.models import MfgProductSizing
from app.models import User
from app.security import decode_token

router = APIRouter(prefix="/v1/forge", tags=["forge-monitor"])
page_router = APIRouter(tags=["forge-monitor-pages"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)
TPL = Path(__file__).resolve().parents[1] / "templates" / "forge"
NO_STORE = {"Cache-Control": "no-store"}


class AgentIn(BaseModel):
    agent_id: str
    name: str


class PrefIn(BaseModel):
    in_app: bool = True


def _bearer_user(db: Session, token: str | None) -> User | None:
    if not token or token.startswith("hfm_"):
        return None
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        user_id = UUID(payload["sub"])
    except (ValueError, TypeError):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active or payload.get("cv", 0) != user.credential_version:
        return None
    return user


def _staff(db: Session, request: Request, token: str | None, code: str) -> User:
    user = _bearer_user(db, token) or session_user(db, request.session)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if user.role not in ("staff", "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if not user_can(permission_codes(db, user.id), code):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return user


def reader(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User:
    return _staff(db, request, token, "mfg.view")


def editor(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User:
    return _staff(db, request, token, "mfg.admin")


def agent_credential(request: Request, db: Annotated[Session, Depends(get_db)]) -> ForgeAgent:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ForgeReject(401, "unauthorized", "An agent credential is required.")
    return service.agent_from_token(db, header[7:].strip())


def _body(request_body: dict) -> dict:
    if not isinstance(request_body, dict):
        raise ForgeReject(400, "invalid_document", "The body must be a JSON object.")
    return request_body


@router.api_route("", methods=["GET", "POST"])
@router.api_route("/", methods=["GET", "POST"])
def forge_base():
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")


def _audit_credential(event: str, user: User, agent_id: str) -> None:
    from app.forge import audit

    audit.record(event, actor=getattr(user, "email", None) or str(user.id), participant=agent_id)


@router.post("/agents")
def create_agent(body: AgentIn, db: Session = Depends(get_db), user: User = Depends(editor)):
    result = service.issue_token(db, user, body.agent_id, body.name)
    _audit_credential("credential_issued", user, body.agent_id)
    return result


@router.get("/agents")
def get_agents(db: Session = Depends(get_db), user: User = Depends(editor)):
    return service.list_agents(db)


@router.post("/agents/{agent_id}/rotate")
def rotate_agent(agent_id: str, db: Session = Depends(get_db), user: User = Depends(editor)):
    result = service.rotate_token(db, user, agent_id)
    _audit_credential("credential_rotated", user, agent_id)
    return result


@router.get("/agents/{agent_id}/verify")
def verify_agent(agent_id: str, db: Session = Depends(get_db), user: User = Depends(editor)):
    return service.verify_agent(db, agent_id)


@router.post("/agents/{agent_id}/revoke")
def revoke_agent(agent_id: str, db: Session = Depends(get_db), user: User = Depends(editor)):
    result = service.revoke_token(db, agent_id)
    _audit_credential("credential_revoked", user, agent_id)
    return result


@router.get("/monitor")
def monitor(db: Session = Depends(get_db), user: User = Depends(reader)):
    return service.dashboard(db, user)


def _infra_inputs(db: Session):
    from app.forge.command import _session_payload
    from app.forge.command_center import assignment_rows, assignment_view

    session = _session_payload(db)
    return session.get("developers") or [], [assignment_view(row) for row in assignment_rows(db)]


@router.get("/infrastructure")
def infrastructure_status(db: Session = Depends(get_db), user: User = Depends(reader)):
    """Read-only infrastructure status. Reader access only; nothing here accepts input."""
    from app.forge import infrastructure

    developers, assignments = _infra_inputs(db)
    return JSONResponse(infrastructure.build(db, developers, assignments), headers=NO_STORE)


@router.get("/infrastructure/computers/{name}")
def infrastructure_computer(
    name: str,
    q: str = "",
    event_type: str = "",
    page: int = 1,
    page_size: int = 20,
    shot_page: int = 1,
    shot_size: int = 12,
    db: Session = Depends(get_db),
    user: User = Depends(reader),
):
    from app.forge import infrastructure

    developers, assignments = _infra_inputs(db)
    body = infrastructure.detail(db, name[:40], developers, assignments, q=q[:80], event_type=event_type[:40], page=min(max(page, 1), 1000), page_size=page_size, shot_page=min(max(shot_page, 1), 1000), shot_size=shot_size)
    if body is None:
        raise HTTPException(status_code=404, detail="Unknown computer")
    return JSONResponse(body, headers=NO_STORE)


@router.get("/screenshots/{shot_id}")
def screenshot(shot_id: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    path, media = service.screenshot_file(db, shot_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type=media, headers=NO_STORE)


@router.post("/owner-actions/{client_id}/resolve")
def resolve_action(client_id: str, db: Session = Depends(get_db), user: User = Depends(editor)):
    return service.resolve_owner_action(db, user, client_id)


@router.get("/notifications/preferences")
def get_pref(db: Session = Depends(get_db), user: User = Depends(reader)):
    return service.pref_for(db, user)


@router.post("/notifications/preferences")
def set_pref(body: PrefIn, db: Session = Depends(get_db), user: User = Depends(reader)):
    return service.save_pref(db, user, body.in_app)


async def _json(request: Request) -> dict:
    return _body(await request.json())


@router.post("/agents/heartbeat")
async def heartbeat(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_heartbeat(db, agent, await _json(request))


@router.post("/status")
async def status_report(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_status(db, agent, await _json(request), request.headers.get("idempotency-key"))


@router.post("/events")
async def events(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_events(db, agent, await _json(request))


@router.post("/tests")
async def tests(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_events(db, agent, await _json(request), default_type="test")


@router.post("/milestones")
async def milestones(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_events(db, agent, await _json(request), default_type="milestone")


@router.post("/owner-actions")
async def owner_actions(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_events(db, agent, await _json(request), default_type="action")


@router.post("/alerts")
async def alerts(request: Request, db: Session = Depends(get_db), agent: ForgeAgent = Depends(agent_credential)):
    return service.accept_events(db, agent, await _json(request), default_type="alert")


@router.get("/commands")
def commands(agent: ForgeAgent = Depends(agent_credential)):
    return {"pull_enabled": False, "commands": [], "agent_id": agent.agent_id}


@router.post("/screenshots")
def screenshots(
    db: Annotated[Session, Depends(get_db)],
    agent: Annotated[ForgeAgent, Depends(agent_credential)],
    image: Annotated[UploadFile, File()],
    kind: Annotated[str, Form()],
    captured_at_utc: Annotated[str, Form()],
    sha256: Annotated[str, Form()],
    app: Annotated[str, Form()] = "",
    source: Annotated[str, Form()] = "",
):
    blob = image.file.read(service.MAX_IMAGE_BYTES + 1)
    return service.save_screenshot(
        db,
        agent,
        blob=blob,
        kind=kind,
        app_name=app,
        captured_at_utc=captured_at_utc,
        source=source,
        sha256=sha256,
    )


def _static(name: str, media: str):
    path = TPL / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type=media, headers=NO_STORE)


def _release_asset_version() -> str:
    commit_file = Path(__file__).resolve().parents[1] / "BUILD_COMMIT"
    try:
        token = commit_file.read_text(encoding="utf-8").strip().split()
    except OSError:
        return ""
    return token[0][:12] if token else ""


def _command_center_html() -> HTMLResponse:
    path = TPL / "command-center.html"
    html = path.read_text(encoding="utf-8")
    version = _release_asset_version()
    if version:
        for asset in (
            "/js/api.js",
            "/forge/shell.css",
            "/forge/command-center.css",
            "/forge/infrastructure.css",
            "/forge/shell.js",
            "/forge/infrastructure.js",
            "/forge/command-center-status.js",
            "/forge/command-center.js",
        ):
            html = html.replace(f'src="{asset}"', f'src="{asset}?v={version}"')
            html = html.replace(f'href="{asset}"', f'href="{asset}?v={version}"')
    return HTMLResponse(html, headers=NO_STORE)


@router.get("/home")
def forge_home(db: Annotated[Session, Depends(get_db)], user: Annotated[User, Depends(reader)]):
    return service.home_summary(db, user)


@router.get("/vault")
def forge_vault(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.vault_summary(db)


@router.get("/materials")
def forge_materials(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.materials_summary(db)


@router.get("/equipment")
def forge_equipment(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.equipment_summary(db)


@router.get("/config")
def forge_config(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.config_summary(db)


@router.get("/fit")
def forge_fit(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.fit_summary(db)


@router.get("/flow")
def forge_flow(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.flow_summary(db)


@router.get("/approve")
def forge_approve(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.approve_summary(db)


@router.get("/cost")
def forge_cost(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.cost_summary(db)


@router.get("/qc")
def forge_qc(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.qc_summary(db)


@router.get("/stitch")
def forge_stitch(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.stitch_summary(db)


@router.get("/connect")
def forge_connect(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.connect_summary(db)


@router.get("/patterns")
def forge_patterns(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.patterns_summary(db)


@router.get("/suppliers")
def forge_suppliers(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.suppliers_summary(db)


@router.get("/requirements")
def forge_requirements(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(reader)]):
    return service.requirements_summary(db)


@page_router.get("/forge/home.js")
def forge_home_script():
    return _static("home.js", "text/javascript")


@page_router.get("/forge/home.css")
def forge_home_style():
    return _static("home.css", "text/css")


@page_router.get("/forge/vault")
@page_router.get("/forge/equipment")
@page_router.get("/forge/config")
@page_router.get("/forge/fit")
@page_router.get("/forge/flow")
@page_router.get("/forge/approve")
@page_router.get("/forge/cost")
@page_router.get("/forge/qc")
@page_router.get("/forge/stitch")
@page_router.get("/forge/connect")
@page_router.get("/forge/patterns")
@page_router.get("/forge/suppliers")
@page_router.get("/forge/requirements")
def forge_library_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="library.html",
        active="documents",
        title="Library",
        page_css=["/forge/shell.css"],
        page_js=["/js/api.js", "/forge/shell.js", "/forge/library.js"],
    )


@page_router.get("/forge/library.js")
def forge_library_script():
    return _static("library.js", "text/javascript")


@page_router.get("/forge/shell.css")
def forge_shell_style():
    return _static("shell.css", "text/css")


@page_router.get("/forge/shell.js")
def forge_shell_script():
    return _static("shell.js", "text/javascript")


@page_router.get("/forge/preview/{permanent_id}")
def forge_sizing_preview_page(permanent_id: str, db: Session = Depends(get_db)):
    row = db.scalar(select(MfgProductSizing).where(MfgProductSizing.permanent_id == permanent_id.upper()))
    if row is None:
        raise HTTPException(status_code=404, detail="Preview not found")
    response = _static("sizing-preview.html", "text/html")
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@page_router.get("/forge/sizing-chart.js")
def forge_sizing_chart_js():
    return _static("sizing-chart.js", "text/javascript")


@page_router.get("/forge/sizing-chart.css")
def forge_sizing_chart_css():
    return _static("sizing-chart.css", "text/css")


@page_router.get("/forge/sizing-preview.js")
def forge_sizing_preview_js():
    return _static("sizing-preview.js", "text/javascript")


@page_router.get("/forge/sizing-preview.css")
def forge_sizing_preview_css():
    return _static("sizing-preview.css", "text/css")


@page_router.get("/forge/products.js")
def forge_products_script():
    return _static("products.js", "text/javascript")


@page_router.get("/forge/products.css")
def forge_products_style():
    return _static("products.css", "text/css")


@page_router.get("/forge/orders")
def forge_orders_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="orders.html",
        active="orders",
        title="Orders",
        page_css=["/forge/shell.css"],
        page_js=["/js/api.js", "/forge/shell.js", "/forge/orders.js"],
    )


@page_router.get("/forge/orders.js")
def forge_orders_script():
    return _static("orders.js", "text/javascript")


@page_router.get("/forge/production")
def forge_production_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="production.html",
        active="production",
        title="Production",
        page_css=["/forge/shell.css"],
        page_js=["/js/api.js", "/forge/shell.js", "/forge/production.js"],
    )


@page_router.get("/forge/production.js")
def forge_production_script():
    return _static("production.js", "text/javascript")


@page_router.get("/forge/command")
@page_router.get("/forge/command/agents")
@page_router.get("/forge/command/tasks/{key}")
@page_router.get("/forge/command/tasks")
@page_router.get("/forge/command/computers")
@page_router.get("/forge/command/computers/{name}")
@page_router.get("/forge/command/approvals")
@page_router.get("/forge/command/activity")
def forge_command_control_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="command-center.html",
        active="command",
        title="Command",
        page_css=["/forge/shell.css", "/forge/command-center.css", "/forge/infrastructure.css"],
        page_js=[
            "/js/api.js",
            "/forge/shell.js",
            "/forge/infrastructure.js",
            "/forge/command-center-status.js",
            "/forge/command-center.js",
        ],
    )


@page_router.get("/forge/infrastructure.js")
def forge_infrastructure_script():
    return _static("infrastructure.js", "text/javascript")


@page_router.get("/forge/infrastructure.css")
def forge_infrastructure_style():
    return _static("infrastructure.css", "text/css")


@page_router.get("/forge/command-center.js")
def forge_command_center_script():
    return _static("command-center.js", "text/javascript")


@page_router.get("/forge/command-center-status.js")
def forge_command_center_status_script():
    return _static("command-center-status.js", "text/javascript")


@page_router.get("/forge/command-center.css")
def forge_command_center_style():
    return _static("command-center.css", "text/css")


@page_router.get("/forge/command/app.js")
def forge_command_control_script():
    return _static("command.js", "text/javascript")


@page_router.get("/forge/command/app.css")
def forge_command_control_style():
    return _static("command.css", "text/css")


@page_router.get("/forge/agents")
def agent_credential_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="agents.html",
        active="settings",
        title="Agents",
        page_css=["/forge/agents/app.css"],
        page_js=["/js/api.js", "/forge/shell.js", "/forge/agents/app.js"],
    )


@page_router.get("/forge/agents/app.js")
def agent_credential_script():
    return _static("agents.js", "text/javascript")


@page_router.get("/forge/agents/app.css")
def agent_credential_style():
    return _static("agents.css", "text/css")


@page_router.get("/forge/monitor")
@page_router.get("/manufacturing/monitor")
def monitor_page(request: Request, _: User = Depends(reader)):
    from app.forge.north_legacy import legacy_template

    return legacy_template(
        request,
        filename="monitor.html",
        active="monitor",
        title="Monitor",
        page_css=["/forge/monitor/app.css"],
        page_js=["/js/api.js", "/forge/monitor/app.js"],
    )


@page_router.get("/forge/monitor/app.js")
def monitor_script():
    return _static("monitor.js", "text/javascript")


@page_router.get("/forge/monitor/app.css")
def monitor_style():
    return _static("monitor.css", "text/css")


@page_router.get("/forge/monitor/sw.js")
def monitor_worker():
    return _static("sw.js", "text/javascript")


@page_router.get("/forge/monitor/manifest.webmanifest")
def monitor_manifest():
    return _static("manifest.webmanifest", "application/manifest+json")
