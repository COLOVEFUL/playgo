"""管理生命周期、后台时钟、预热和退出。"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from playgo import runtime, settings
from playgo.game import (
    STATUS_ENDED,
)
from playgo.katago import EngineError, EngineManager
from playgo.local_access import exclusive
from playgo.rules import BLACK

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from fastapi import (
        FastAPI,
    )


from playgo.library import library_index
from playgo.runtime import current_state

log = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    with exclusive(runtime.records_dir()):
        await startup()
        try:
            yield
        finally:
            await shutdown()


async def _ticker():
    sessions = current_state().sessions
    while True:
        await asyncio.sleep(0.5)
        await sessions.tick()


async def startup() -> None:
    local = current_state()
    runtime.records_dir().mkdir(parents=True, exist_ok=True)
    if isinstance(local.engine, EngineManager):
        settings.prepare_engine_dirs()
    local.recovery.load(runtime.records_dir())
    local.trials.load(runtime.records_dir())
    if local.recovery.pending is not None:
        await local.sessions.finalize()
    library_index().start()
    local.ticker = asyncio.create_task(_ticker())

    async def _warm_engine() -> None:
        try:
            await local.engine.ensure_started()
            # 预热查询：触发模型加载/OpenCL 调优，并探测引擎实例是否卡死
            # （卡死会被 EngineManager 自动重启重试，避免对局中才暴露）
            await local.engine.analyze(
                [],
                to_move=BLACK,
                max_visits=5,
                size=settings.BOARD_SIZE,
                komi=settings.KOMI,
                timeout=300,
            )
            await local.broadcast({"type": "engine", "engine": local.engine.status()})
        except EngineError as e:
            log.warning("引擎不可用: %s", e)
            await local.broadcast({"type": "engine", "engine": local.engine.status()})

    local.warmup = asyncio.create_task(_warm_engine())


async def _stop_analysis() -> None:
    local = current_state()
    local.engine.begin_shutdown()
    tasks = [job["task"] for job in local.reviews.active.values() if job.get("task")]
    tasks.extend(local.notifications - {asyncio.current_task()})
    tasks.extend(t for t in (local.ticker, local.warmup, local.sessions.ai_task) if t)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    # 在协程第一次运行前取消的任务没有机会执行 finally。
    local.reviews.active.clear()
    local.reviews.recent.clear()
    await local.hints.cancel_all()
    await local.queries.close()
    await local.engine.shutdown()


async def finish_exit(stop: Callable[[], None]) -> None:
    """不依赖发起退出的标签页保持连接。先回收引擎，再通知页面和服务。"""
    try:
        await _stop_analysis()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(current_state().broadcast({"type": "exiting"}), timeout=1)
        await current_state().events.close()
    finally:
        stop()


async def shutdown() -> None:
    local = current_state()
    g = local.game
    if local.recovery.pending is not None:
        await local.sessions.finalize()
    elif g and g.cfg.takeover:
        local.sessions.save_trial(g)
    elif g and g.status != STATUS_ENDED:
        local.sessions.save(g)
    if local.exit_task:
        await asyncio.shield(local.exit_task)
    else:
        await _stop_analysis()
    await local.events.close()
    if local.library:
        await local.library.close(cancel_scan=True)
