"""IfGo 单服务装配入口。显式导出已有 Python 调用接口。"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
)
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.requests import HTTPConnection  # noqa: TC002

from ifgo import contracts as wire
from ifgo import runtime, settings
from ifgo.errors import err_detail
from ifgo.library import RecordIndex
from ifgo.review.routes import ReviewAPI

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from ifgo.katago import EngineManager
    from ifgo.recovery import RecoveryStore
    from ifgo.trials import TrialStore


from ifgo.api import analysis, engine, game, service
from ifgo.api import records as records_api
from ifgo.api.analysis import hint, hint_stream, hint_variation, territory
from ifgo.api.engine import engine_download, engine_select, engine_status
from ifgo.api.game import (
    confirm_score,
    guarded_new_game,
    guarded_takeover,
    new_game,
    pass_move,
    play_move,
    request_score,
    resign,
    restore_game,
    restore_trial,
    resume_game,
    retry_save,
    review_takeover,
    set_dead_stones,
    suspend_game,
    undo,
)
from ifgo.api.records import import_record, record_detail, records, remember_cursor
from ifgo.api.service import build_identity, exit_app, get_state, ws_endpoint
from ifgo.application import AppState
from ifgo.inputs import (
    CursorReq,
    DeadStonesReq,
    DownloadReq,
    GameAction,
    MoveReq,
    NewGameReq,
    ResignReq,
    RestoreTrialReq,
    SelectReq,
    SwitchReq,
    TakeoverReq,
    VariationReq,
)
from ifgo.lifecycle import lifespan, shutdown, startup
from ifgo.runtime import current_state

__all__ = [
    "AppState",
    "CursorReq",
    "DeadStonesReq",
    "DownloadReq",
    "GameAction",
    "MoveReq",
    "NewGameReq",
    "RecordIndex",
    "ResignReq",
    "RestoreTrialReq",
    "SelectReq",
    "SwitchReq",
    "TakeoverReq",
    "VariationReq",
    "app",
    "build_identity",
    "confirm_score",
    "create_app",
    "engine_download",
    "engine_select",
    "engine_status",
    "exit_app",
    "finalize_game",
    "get_state",
    "guarded_new_game",
    "guarded_takeover",
    "hint",
    "hint_stream",
    "hint_variation",
    "import_record",
    "new_game",
    "pass_move",
    "play_move",
    "record_detail",
    "records",
    "remember_cursor",
    "request_score",
    "resign",
    "restore_game",
    "restore_trial",
    "resume_game",
    "retry_save",
    "review",
    "review_takeover",
    "set_dead_stones",
    "shutdown",
    "startup",
    "state",
    "suspend_game",
    "territory",
    "undo",
    "ws_endpoint",
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("ifgo.main")


async def _require_running(conn: HTTPConnection) -> None:
    if conn.scope.get("method") == "POST":
        versions = conn.headers.getlist("x-ifgo-build")
        # 源码允许无版本的本机脚本，旧页面的写入不能被当成无头请求。
        expected = f"{settings.BUILD_ID}/{settings.PROTOCOL}"
        if "x-playgo-build" in conn.headers or (
            versions != [expected] and (versions or settings.BUILD_ID != "source")
        ):
            raise HTTPException(409, err_detail("app.version_mismatch"))
    # FastAPI 读取请求体之后再检查，阻止已建立连接上的迟到请求。
    if current_state().exit_task is not None:
        raise HTTPException(503, err_detail("app.exiting"))


state = AppState()


def _standalone_state():
    return state


runtime.fallback = _standalone_state
router = APIRouter()
for section in (game, analysis, records_api, engine, service):
    router.include_router(section.router)
review = ReviewAPI(current_state, review_takeover)
router.include_router(review.router)


async def finalize_game() -> None:
    await current_state().sessions.finalize()


async def http_exc_handler(_req, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


def create_app(
    *,
    records: Path | None = None,
    clock: Callable[[], float] = time.monotonic,
    engine: EngineManager | None = None,
    recovery: RecoveryStore | None = None,
    trials: TrialStore | None = None,
    record_writer=None,
    _default: bool = False,
) -> FastAPI:
    local = (
        state
        if _default
        else AppState(
            records=records,
            clock=clock,
            engine=engine,
            recovery=recovery,
            trials=trials,
            record_writer=record_writer,
        )
    )
    api = FastAPI(
        title="如弈 · IfGo",
        version=str(settings.PROTOCOL),
        dependencies=[Depends(_require_running)],
        lifespan=lifespan,
    )
    api.state.ifgo = local
    api.add_middleware(runtime.ApplicationScope, resolve=lambda: state if _default else local)
    api.exception_handler(HTTPException)(http_exc_handler)
    api.include_router(router, responses=wire.ERRORS)
    static = settings.FRONTEND_DIST
    if (static / "assets").is_dir() and (static / "index.html").is_file():
        api.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @api.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-store"})

    return api


app = create_app(_default=True)
