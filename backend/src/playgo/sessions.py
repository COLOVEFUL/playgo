"""把校验、同步写盘和活动棋交接保留在一次串行决策中。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import HTTPException

from playgo import runtime
from playgo.errors import err_detail
from playgo.game import STATUS_ENDED
from playgo.sgf import save_record

if TYPE_CHECKING:
    from playgo.game import GameSession
    from playgo.recovery import Checkpoint

log = logging.getLogger(__name__)


class SessionCoordinator:
    def __init__(self, state):
        self.state = state

    def _guard_switch(self, req, target: GameSession, *, restoring: bool) -> Checkpoint | None:
        """只有正式棋需要用户决定保存或放弃。旧客户端的退出试下决定不删除试下。"""
        old = self.state.game
        trial = old is not None and old.cfg.takeover
        formal = old is not None and not trial and old.status != STATUS_ENDED
        replacing = (
            not restoring and not target.cfg.takeover and self.state.recovery.paused is not None
        )
        rotating = target.cfg.takeover and bool(self.state.trials.games)
        self.state.check(
            req.revision, required=req.decision is not None or restoring or trial or rotating
        )
        if self.state.recovery.finishing:
            raise HTTPException(409, err_detail("recovery.result_pending"))
        if formal and old and target.cfg.takeover:
            if req.decision != "suspend":
                raise HTTPException(409, err_detail("game.conflict"))
            return self.state.save(old, required=True)
        if formal or replacing:
            if req.decision != "discard":
                raise HTTPException(409, err_detail("game.conflict"))
        elif req.decision is not None and not (trial and req.decision == "discard"):
            raise HTTPException(409, err_detail("game.stale"))
        return None

    async def switch(self, req, target: GameSession, *, restoring: bool = False) -> dict:
        """新旧试下一次写入。持久化成功前不改暂停状态、不取消 AI、不切换活动棋局。"""
        paused = self._guard_switch(req, target, restoring=restoring)
        old = self.state.game if self.state.game and self.state.game.cfg.takeover else None
        if target.cfg.takeover:
            self.state.save_trial(target, old, required=True)
            if paused:
                self.state.recovery.paused = paused
                self.state.recovery.recovered = False
        else:
            if old:
                self.state.save_trial(old, required=True)
            self.state.save(target, required=True)
            self.state.recovery.paused = None
            self.state.recovery.recovered = False
        return await self.state.activate(target)

    async def suspend(self, req) -> dict:
        self.state.check(req.revision, required=True)
        g = self.state.game
        if g is None:
            raise HTTPException(400, err_detail("game.not_started"))
        if g.cfg.takeover or g.status == STATUS_ENDED or self.state.recovery.paused is not None:
            raise HTTPException(409, err_detail("game.conflict"))
        self.state.recovery.paused = self.state.save(g, required=True)
        self.state.recovery.recovered = False
        return await self.state.activate(None)

    async def restore(self, req) -> dict:
        self.state.check(req.revision, required=True)
        saved = self.state.recovery.paused
        if saved is None:
            raise HTTPException(409, err_detail("game.stale"))
        return await self.switch(req, saved.restore(), restoring=True)

    async def finalize(self) -> None:
        """先固化终局，再存谱和清理。重启时可以没有活动会话。"""
        g = self.state.game
        store = self.state.recovery
        if store.pending is None and (
            not g or g.status != STATUS_ENDED or g.cfg.takeover or self.state.saved_id == g.id
        ):
            return
        try:
            pending = store.prepare_result(g, runtime.records_dir())
            path = (self.state.record_writer or save_record)(pending.record, runtime.records_dir())
            if self.state.saved_id != pending.game_id:
                self.state.saved_id = pending.game_id
                self.state.saved_file = path.relative_to(runtime.records_dir()).as_posix()
                self.state.notify(
                    {"type": "saved", "path": str(Path("records") / self.state.saved_file)}
                )
                log.info("棋谱已保存: %s", path)
            store.complete_result()
            self.state.refresh_records()
        except (OSError, ValueError):
            log.exception("终局存谱或清理恢复记录失败")
            store.error = "recovery.save_failed"
