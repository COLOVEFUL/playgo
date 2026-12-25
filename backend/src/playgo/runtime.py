"""绑定当前 ASGI 应用，后台任务和 asyncio.to_thread 继承同一上下文。"""

from __future__ import annotations

from contextvars import ContextVar
from typing import TYPE_CHECKING

from starlette.responses import JSONResponse

from playgo import settings
from playgo.game_options import clock, now  # noqa: F401
from playgo.local_access import trusted

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from playgo.application import AppState

active: ContextVar[AppState | None] = ContextVar("playgo_app", default=None)


fallback: Callable[[], AppState] | None = None


def current_state() -> AppState:
    current = active.get()
    if current is not None:
        return current
    if fallback:
        return fallback()
    msg = "尚未装配应用"
    raise RuntimeError(msg)


def records_dir() -> Path:
    local = active.get()
    return local.records if local and local.records is not None else settings.RECORDS_DIR


class ApplicationScope:
    def __init__(self, app, resolve):
        self.app = app
        self.resolve = resolve

    async def __call__(self, scope, receive, send):
        ws = scope["type"] == "websocket"
        if (ws or scope.get("method") in {"POST", "PUT", "PATCH", "DELETE"}) and not trusted(scope):
            if ws:
                await send({"type": "websocket.close", "code": 1008})
            else:
                code = (
                    "app.exit_forbidden"
                    if scope["path"] == "/api/app/exit"
                    else "app.origin_forbidden"
                )
                await JSONResponse({"detail": {"code": code, "args": {}}}, status_code=403)(
                    scope, receive, send
                )
            return
        local = self.resolve()
        token = active.set(local)
        tick = clock.set(local.clock)
        try:
            await self.app(scope, receive, send)
        finally:
            clock.reset(tick)
            active.reset(token)
