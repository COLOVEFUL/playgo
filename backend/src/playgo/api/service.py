"""状态、握手、WS 和本机退出。"""

from __future__ import annotations

import asyncio
import logging
import re

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    WebSocket,
)

from playgo import contracts as wire
from playgo import settings
from playgo.contracts import StateReply
from playgo.errors import err_detail
from playgo.inputs import (
    GameAction,
)
from playgo.lifecycle import finish_exit
from playgo.runtime import current_state
from playgo.sessions import SessionError

router = APIRouter()
log = logging.getLogger(__name__)


@router.get("/api/build", response_model=wire.BuildIdentity, response_model_exclude_unset=True)
async def build_identity() -> dict:
    return {"app": "PlayGo", "build": settings.BUILD_ID, "protocol": settings.PROTOCOL}


@router.get("/api/state", response_model=StateReply)
async def get_state() -> dict:
    local = current_state()
    return {
        "board_sizes": settings.BOARD_SIZES,
        **local.view(),
        "engine": local.engine.status(),
        "downloading": local.downloads.busy,
    }


@router.post("/api/app/exit", response_model=wire.ExitReply, response_model_exclude_unset=True)
async def exit_app(req: GameAction, request: Request) -> dict:
    """只有本机同源页面可以请求停止拥有当前应用的服务。"""
    local = current_state()
    host = request.headers.get("host", "")
    if (
        not request.client
        or request.client.host not in {"127.0.0.1", "::1"}
        or not re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?", host)
        or request.headers.get("origin") != f"{request.url.scheme}://{host}"
        or request.headers.get("content-type", "").split(";")[0].strip() != "application/json"
    ):
        raise HTTPException(403, err_detail("app.exit_forbidden"))
    if not local.request_exit:
        raise HTTPException(409, err_detail("app.exit_unavailable"))
    try:
        local.sessions.prepare_exit(req)
    except SessionError as exc:
        raise HTTPException(exc.status, exc.detail) from exc
    local.engine.begin_shutdown()
    local.exit_task = asyncio.create_task(finish_exit(local.request_exit))
    await asyncio.shield(local.exit_task)
    return {"exiting": True}


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    local = current_state()
    await local.events.connect(ws, local.view, local.engine.status)


@router.get(
    "/api/diagnostics", response_model=wire.DiagnosticView, response_model_exclude_unset=True
)
async def diagnostics():
    return current_state().diagnostics.view()


@router.post(
    "/api/diagnostics", response_model=wire.DiagnosticView, response_model_exclude_unset=True
)
async def configure_diagnostics(req: wire.DiagnosticRequest):
    local = current_state().diagnostics
    local.configure(req.seconds)
    return local.view()


@router.post("/api/diagnostics/render", response_model=wire.Ack)
async def report_render(req: wire.BrowserSample):
    return {"ok": current_state().diagnostics.render(req.id, req.accepted, req.paint)}
