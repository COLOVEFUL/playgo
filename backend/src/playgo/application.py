"""应用资源、对外只读视图和异步任务生命周期。"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import TYPE_CHECKING

from playgo import settings
from playgo.analysis_queue import SharedQueries, on_engine
from playgo.diagnostics import Diagnostics
from playgo.downloader import DownloadManager
from playgo.events import EventHub
from playgo.hints import HintService
from playgo.katago import Analysis, EngineManager
from playgo.recovery import RecoveryStore
from playgo.review.jobs import ReviewJobs
from playgo.review_quick import ReviewQuickCache
from playgo.sessions import SessionCoordinator
from playgo.trials import TrialStore

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from playgo.game import (
        GameSession,
    )
    from playgo.library import RecordIndex


log = logging.getLogger(__name__)


class AppState:
    def __init__(
        self,
        *,
        records: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        engine: EngineManager | None = None,
        recovery: RecoveryStore | None = None,
        trials: TrialStore | None = None,
        record_writer=None,
    ) -> None:
        self.records = records
        self.clock = clock
        self.record_writer = record_writer
        self.sessions = SessionCoordinator(self)
        self.recovery = recovery if recovery is not None else RecoveryStore()
        self.trials = trials if trials is not None else TrialStore()
        self.notifications: set[asyncio.Task] = set()
        self.saved_id: str | None = None
        self.saved_file: str | None = None
        self.engine = engine if engine is not None else EngineManager()
        self.hints = HintService()
        self.queries = SharedQueries()
        self.diagnostics = Diagnostics()
        if isinstance(self.engine, EngineManager):
            self.engine.on_change = self.engine_changed
            self.engine.diagnostics = self.diagnostics
        self.downloads = DownloadManager()
        self.events = EventHub()
        self.instance_id = uuid.uuid4().hex
        self.state_seq = 0
        self.request_exit: Callable[[], None] | None = None
        self.exit_task: asyncio.Task | None = None
        self.warmup: asyncio.Task | None = None
        self.ticker: asyncio.Task | None = None
        # 缓存键为完整着法序列（悔棋重下同手数也会失效），值为分析结果
        self._hint_cache: tuple[tuple, Analysis] | None = None
        self._terr_cache: tuple[tuple, Analysis] | None = None
        self.quick_cache = ReviewQuickCache()
        self.reviews = ReviewJobs(self)
        self.library: RecordIndex | None = None

    async def engine_changed(self):
        """自动重试、切换和安装共享同一条失效通知，不中止引发重试的实战应答。"""
        self.invalidate_position()
        self.quick_cache.clear()
        self.hints.cache.clear()
        await self.hints.cancel_stale()
        await self.broadcast({"type": "engine_restarted", "engine": self.engine.status()})

    @property
    def game(self) -> GameSession | None:
        return self.sessions.game

    @property
    def revision(self) -> str:
        return self.sessions.revision

    def invalidate_position(self):
        self._hint_cache = None
        self._terr_cache = None

    def refresh_records(self) -> None:
        if self.library:
            self.library.start(force=True)

    async def broadcast(self, event: dict) -> None:
        await self.events.broadcast(event)

    def stamp(self) -> dict:
        return {"instance_id": self.instance_id, "state_seq": self.state_seq}

    def session_info(self) -> dict:
        return {
            "revision": self.revision,
            "paused": self.recovery.paused.summary() if self.recovery.paused else None,
            "recovered": self.recovery.recovered,
            "finishing": self.recovery.finishing,
            "error": self.recovery.error,
            "trials": [g.summary() for g in self.trials.games],
            "trial_error": self.trials.error,
        }

    def view(self) -> dict:
        g = self.game
        return {
            **self.stamp(),
            "game": g.snapshot()
            | {
                "clocks": g.clock_view(),
                "saved_file": self.saved_file
                if g.id == self.saved_id and not self.recovery.finishing
                else None,
            }
            if g
            else None,
            "session": self.session_info(),
        }

    def spawn(self, coro):
        """所有由当前应用发起的短期工作在关闭时一起收回。"""
        task = asyncio.create_task(coro)
        self.notifications.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task):
        self.notifications.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("后台任务中止", exc_info=error)

    def notify(self, event: dict) -> None:
        self.spawn(self.broadcast(event))

    def emit_state(self, *, clocks_only: bool = False) -> None:
        """构造并广播状态事件（fire-and-forget 任务）。"""
        g = self.game
        self.state_seq += 1
        if clocks_only and g:
            event = {
                **self.stamp(),
                "type": "clocks",
                "revision": self.revision,
                "clocks": g.clock_view(),
                "to_play": g.to_play,
                "status": g.status,
            }
        else:
            event = {"type": "state", **self.view()}
        self.notify(event)

    # ── AI 行棋编排 ─────────────────────────────────────

    async def analyze_current(
        self, *, visits: int | None = None, territory: bool = False
    ) -> Analysis | None:
        """分析当前局面（按完整着法序列缓存）。visits=None 时按用途取默认。"""
        g = self.game
        if not g:
            return None
        position = g.position_id()
        sig = tuple((m.color, m.point) for m in g.moves)
        to_move = g.to_play
        pinned = self.engine.engine
        engine = await self.engine.ensure_started()
        if pinned is not None and engine is not pinned:
            return None
        gpu = engine.is_gpu
        if territory:
            v = visits or (settings.TERRITORY_VISITS if gpu else settings.TERRITORY_VISITS_CPU)
            cache = self._terr_cache
        else:
            v = visits or (settings.HINT_VISITS if gpu else settings.HINT_VISITS_CPU)
            cache = self._hint_cache
        key = (engine, position, v, territory)

        def current() -> bool:
            return self.game is g and g.position_id() == position and self.engine.engine is engine

        if not current():
            return None
        if cache and cache[0] == key:
            return cache[1]
        moves = list(sig)
        ana = await self.queries.get(
            ("game", id(engine), position, v, territory),
            lambda: on_engine(
                self.engine,
                engine,
                moves,
                to_move=to_move,
                max_visits=v,
                size=g.board.size,
                komi=g.cfg.komi,
                initial_stones=g.cfg.initial_stones,
            ),
        )
        # 接管/悔棋期间完成的旧查询不能污染新对局（尺寸、贴目可能不同）。
        if not current():
            return None
        if territory:
            self._terr_cache = (key, ana)
        else:
            self._hint_cache = (key, ana)
        return ana
