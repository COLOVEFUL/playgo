"""引擎选择和下载。"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import (
    APIRouter,
    HTTPException,
)

from playgo import contracts as wire
from playgo import settings
from playgo.downloader import DownloadError, installed, item_ids
from playgo.errors import err_detail
from playgo.inputs import (
    DownloadReq,
    SelectReq,
)
from playgo.katago import EngineError, package_installed
from playgo.runtime import current_state

router = APIRouter()
log = logging.getLogger(__name__)


@router.get(
    "/api/engines/status", response_model=wire.EngineReply, response_model_exclude_unset=True
)
async def engine_status() -> dict:
    local = current_state()
    st = local.engine.status()
    st["downloading"] = local.downloads.busy
    st["installed"] = {i: installed(i) for i in item_ids()}
    return st


@router.post("/api/engines/download", response_model=wire.Ack, response_model_exclude_unset=True)
async def engine_download(req: DownloadReq) -> dict:
    local = current_state()
    if local.downloads.busy:
        raise HTTPException(409, err_detail("download.busy"))

    loop = asyncio.get_running_loop()

    def on_progress(ev: dict) -> None:
        # 下载回调来自工作线程，只能回到主循环后创建广播任务。
        loop.call_soon_threadsafe(lambda: local.notify({"type": "download", **ev}))

    try:
        local.downloads.start(req.ids, on_progress)
    except DownloadError as e:
        raise HTTPException(409, err_detail(e.code, e.params)) from e

    # 仅成功下载后才重启以拾取新文件。保留显式选择，未选择时按安装状态推导。
    download_task = local.downloads.task
    assert download_task is not None

    async def _after() -> None:
        try:
            await download_task
        except Exception:
            log.exception("引擎下载未完成，保留当前进程")
            await local.broadcast({"type": "engine", "engine": local.engine.status()})
            return
        with contextlib.suppress(Exception):
            await local.hints.cancel_all(replaced=True)
            await local.engine.restart()
        # 引擎重启会杀死在途查询，AI 回合可能无人再驱动——清缓存并补排一次
        local.sessions.schedule_ai()

    local.spawn(_after())
    return {"ok": True}


@router.post("/api/engines/select", response_model=wire.Ack, response_model_exclude_unset=True)
async def engine_select(req: SelectReq) -> dict:
    local = current_state()
    pkg = settings.PACKAGES.get(req.id)
    if pkg is None:
        raise HTTPException(400, err_detail("engine.bad_package", {"id": req.id}))
    if not package_installed(pkg):
        raise HTTPException(400, err_detail("engine.package_not_installed", {"id": req.id}))
    try:
        await local.hints.cancel_all(replaced=True)
        await local.engine.select(req.id)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    # 新引擎的判断与旧缓存无关；若正值 AI 回合，重启后需要重新驱动
    local.sessions.schedule_ai()
    return {"ok": True}


# ── WebSocket ────────────────────────────────────────────
