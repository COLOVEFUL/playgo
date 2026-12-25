"""绑定当前 ASGI 应用，后台任务和 asyncio.to_thread 继承同一上下文。"""

from __future__ import annotations

import time
from contextvars import ContextVar
from typing import TYPE_CHECKING

from playgo import settings

if TYPE_CHECKING:
    from pathlib import Path

    from playgo.main import AppState

active: ContextVar[AppState | None] = ContextVar("playgo_app", default=None)


def records_dir() -> Path:
    local = active.get()
    return local.records if local and local.records is not None else settings.RECORDS_DIR


def now() -> float:
    local = active.get()
    return local.clock() if local else time.monotonic()


class ApplicationScope:
    def __init__(self, app, resolve):
        self.app = app
        self.resolve = resolve

    async def __call__(self, scope, receive, send):
        token = active.set(self.resolve())
        try:
            await self.app(scope, receive, send)
        finally:
            active.reset(token)
