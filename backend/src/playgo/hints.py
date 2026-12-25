"""可取消的连续推荐流：持续搜索到 visits 上限，按实际搜索进展监测超时。"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from playgo import settings
from playgo.analysis_queue import SharedQueries, short_analysis
from playgo.contracts import hint_line
from playgo.errors import RecordError, payload_of
from playgo.katago import Analysis, EngineError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from playgo.katago import EngineManager, KataGoEngine
    from playgo.records.identity import RecordStamp
    from playgo.rules import InitialStones


@dataclass
class _HintSearch:
    engine: KataGoEngine
    moves: list[tuple[int, int | None]]
    to_move: int
    size: int
    komi: float
    deadline: float
    initial_stones: InitialStones
    listeners: set[asyncio.Queue[dict]] = field(default_factory=set)
    latest: dict | None = None
    task: asyncio.Task | None = None
    best: Analysis | None = None
    replaced: bool = False

    def publish(self, ana: Analysis, *, done: bool = False) -> None:
        if not done and ana.visits <= 0:
            return
        # 重复报告相同 visits 不算进展，不能让卡住的查询永久刷新超时。
        if ana.visits > (self.best.visits if self.best else 0):
            self.deadline = asyncio.get_running_loop().time() + settings.HINT_IDLE_SECONDS
        if self.best and ana.visits < self.best.visits:
            return
        self.best = ana
        ai_visits = max(
            p["visits"] if self.engine.is_gpu else p["cpu_visits"]
            for p in settings.DIFFICULTY_PRESETS.values()
        )
        identity = getattr(self.engine, "instance_id", None)
        if not isinstance(identity, str) or not identity.strip():
            raise EngineError(code="review.invalid_result")
        self.enqueue(
            {
                "engine_id": identity,
                "to_play": self.to_move,
                "move_count": len(self.moves),
                "winrate_black": ana.winrate_black,
                "score_lead_black": ana.score_lead_black,
                # 同一次搜索已经包含归属，双开时不必等另一项查询结束。
                "ownership": [round(value, 3) for value in ana.ownership],
                "moves": ana.best_moves[: settings.HINT_MOVE_COUNT],
                "recommend_pass": ana.top_is_pass,
                "pass_winrate_black": ana.pass_winrate_black,
                "pass_score_lead_black": ana.pass_score_lead_black,
                **({"trace_id": ana.trace_id} if getattr(ana, "trace_id", None) else {}),
                "visits": ana.visits,
                "budget_visits": settings.ENGINE_MAX_VISITS,
                "ai_visits": ai_visits,
                "thinking": not done,
                "stop_reason": "visits" if done else None,
            }
        )

    def enqueue(self, data: dict) -> None:
        self.latest = data
        for updates in self.listeners:
            if updates.full():
                updates.get_nowait()
            updates.put_nowait(data)

    def subscribe(self, updates: asyncio.Queue[dict]) -> None:
        self.listeners.add(updates)
        if self.latest is not None:
            updates.put_nowait(self.latest)

    async def run(self) -> None:
        ana = await self.engine.analyze(
            self.moves,
            to_move=self.to_move,
            size=self.size,
            komi=self.komi,
            initial_stones=self.initial_stones,
            max_visits=settings.ENGINE_MAX_VISITS,
            # 使用 KataGo 默认的无实际时长约束值，避免用户自定义 cfg 的 maxTime 截断。
            # 上层按 visits 进展监测超时；这里只保留 visits 硬上限。
            max_time=1e20,
            timeout=None,
            on_update=self.publish,
        )
        self.publish(ana, done=True)

    def finished(self, task: asyncio.Task) -> None:
        if task.cancelled():
            self.enqueue({"cancelled": True})
            return
        error = task.exception()
        if error is not None:
            self.enqueue({"failure": error})

    async def next_update(self, updates: asyncio.Queue[dict]) -> dict:
        remaining = self.deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError
        # 定期唤醒校验当前局面，同时严格按最近一次 visits 增长计算截止时间。
        return await asyncio.wait_for(updates.get(), min(remaining, settings.HINT_REPORT_SECONDS))


def _failure(latest: dict | None, exc: TimeoutError | EngineError) -> dict:
    if latest:
        return {
            **latest,
            "thinking": False,
            "stop_reason": "idle" if isinstance(exc, TimeoutError) else "error",
        }
    error = (
        exc
        if isinstance(exc, EngineError)
        else EngineError(
            "推荐等待超时",
            code="engine.analyze_timeout",
            params={"timeout": settings.HINT_FIRST_RESULT_SECONDS},
        )
    )
    return {"error": payload_of(error)}


class SourceExpired(EngineError):
    """实例已更换，此时不能把旧首报包装成终态。"""


def _require_engine(manager, engine, search=None, latest=None):
    if latest and not latest["thinking"]:
        return
    if manager.engine is not engine or (search and search.replaced):
        raise SourceExpired(code="engine.exited")


def _line(frame: dict, stamp: RecordStamp | None) -> str:
    tagged = stamp.tag(frame) if stamp else frame
    hint_line.validate_python(tagged, strict=True)
    return json.dumps(tagged, allow_nan=False) + "\n"


async def start_bound(manager, pinned):
    if pinned is not None and manager.engine is not pinned:
        raise EngineError(code="engine.exited")
    engine = await manager.ensure_started()
    if pinned is not None and engine is not pinned:
        raise EngineError(code="engine.exited")
    return engine


async def _check_source(stamp):
    if stamp:
        await stamp.check()


async def _checked_line(frame, stamp, current, budget):
    if stamp:
        await stamp.check()
    if not current() or budget != settings.ENGINE_MAX_VISITS:
        raise EngineError(code="engine.exited")
    return _line(frame, stamp)


async def _interrupted(data, stamp, current, budget):
    try:
        return await _checked_line(data, stamp, current, budget)
    except (RecordError, EngineError) as exc:
        return _line({"error": payload_of(exc)}, None)


class HintService:
    def __init__(self) -> None:
        self.cache: OrderedDict[tuple, dict] = OrderedDict()
        self._active: dict[asyncio.Task, Callable[[], bool]] = {}
        self._running: dict[tuple, _HintSearch] = {}

    def remember(self, key: tuple, data: dict) -> None:
        self.cache[key] = data
        if len(self.cache) > 64:
            self.cache.popitem(last=False)

    async def previous(
        self,
        manager: EngineManager,
        moves: list[tuple[int, int | None]],
        *,
        size: int,
        komi: float,
        initial_stones: InitialStones,
        is_current: Callable[[], bool],
        queries: SharedQueries | None = None,
        position: str | None = None,
    ) -> Analysis | None:
        """只补算上一手落子前的局面。换局或走棋时与当前推荐一同终止。"""
        engine = await start_bound(manager, manager.engine)

        def current() -> bool:
            return is_current() and manager.engine is engine

        if not current():
            return None
        # 不经自愈重试，避免辅助查询超时导致当前局面的搜索被重启。
        task = asyncio.create_task(
            short_analysis(
                engine,
                moves[:-1],
                queries=queries,
                scope=("previous", position),
                to_move=moves[-1][0],
                max_visits=settings.HINT_VISITS if engine.is_gpu else settings.HINT_VISITS_CPU,
                size=size,
                komi=komi,
                initial_stones=initial_stones,
                timeout=settings.HINT_FIRST_RESULT_SECONDS,
            )
        )
        self._active[task] = current
        try:
            result = await task
        except asyncio.CancelledError:
            # 主动取消过期查询时返回空结果。调用者本身被取消时继续向上传播。
            caller = asyncio.current_task()
            if caller and caller.cancelling():
                raise
            return None
        finally:
            self._active.pop(task, None)
        return result if current() else None

    async def cancel_stale(self) -> None:
        tasks = [task for task, current in self._active.items() if not current()]
        await self._cancel(tasks)

    async def cancel_all(self, *, replaced: bool = False) -> None:
        for work in self._running.values():
            work.replaced = replaced
        await self._cancel(list(self._active))
        self.cache.clear()

    @staticmethod
    async def _cancel(tasks: list[asyncio.Task]) -> None:
        for task in tasks:
            task.cancel()
        # 只等 Python 查询清理并写出 terminate，不等待引擎返回终止确认。
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _updates(
        self, search: _HintSearch, updates: asyncio.Queue[dict], is_current: Callable[[], bool]
    ) -> AsyncIterator[dict]:
        while is_current():
            try:
                data = await search.next_update(updates)
            except TimeoutError:
                if asyncio.get_running_loop().time() >= search.deadline:
                    raise
                continue
            if not is_current() or data.get("cancelled"):
                return
            if "failure" in data:
                raise data["failure"]
            yield data
            if not data["thinking"]:
                return

    def _join(self, key, work, current):
        search = self._running.get(key)
        if search is None:
            search = work
            search.task = asyncio.create_task(search.run())
            search.task.add_done_callback(search.finished)
            self._active[search.task] = current
            self._running[key] = search
        return search

    async def stream(
        self,
        manager: EngineManager,
        moves: list[tuple[int, int | None]],
        *,
        to_move: int,
        size: int,
        komi: float,
        initial_stones: InitialStones = (),
        source: tuple,
        is_current: Callable[[], bool],
        stamp: RecordStamp | None = None,
        pinned: KataGoEngine | None = None,
    ) -> AsyncIterator[str]:
        latest: dict | None = None
        search: _HintSearch | None = None
        updates: asyncio.Queue[dict] = asyncio.Queue(maxsize=1)
        deadline = asyncio.get_running_loop().time() + settings.HINT_FIRST_RESULT_SECONDS
        try:
            engine = await asyncio.wait_for(
                start_bound(manager, pinned), settings.HINT_FIRST_RESULT_SECONDS
            )

            def current() -> bool:
                return is_current() and manager.engine is engine

            await _check_source(stamp)
            _require_engine(manager, engine)
            if not current():
                return
            budget = settings.ENGINE_MAX_VISITS
            key = (engine, source, tuple(moves), to_move, size, komi, initial_stones, budget)
            if key in self.cache:
                self.cache.move_to_end(key)
                yield _line(self.cache[key], stamp)
                return
            search = self._join(
                key,
                _HintSearch(engine, moves, to_move, size, komi, deadline, initial_stones),
                current,
            )
            search.subscribe(updates)
            async for latest in self._updates(search, updates, current):
                line = await _checked_line(latest, stamp, current, budget)
                if not latest["thinking"]:
                    self.remember(key, latest)
                yield line
            _require_engine(manager, engine, search, latest)
        except (RecordError, SourceExpired) as exc:
            yield _line({"error": payload_of(exc)}, None)
        except (TimeoutError, EngineError) as exc:
            data = _failure(latest, exc)
            if not latest:
                yield _line(data, None)
            else:
                yield await _interrupted(data, stamp, current, budget)
        finally:
            if search:
                await self._unsubscribe(key, search, updates)

    async def _unsubscribe(self, key, search, updates):
        search.listeners.discard(updates)
        if not search.listeners:
            self._running.pop(key, None)
            await self._stop(search)

    async def _stop(self, search: _HintSearch) -> None:
        assert search.task is not None
        self._active.pop(search.task, None)
        search.task.cancel()
        with contextlib.suppress(asyncio.CancelledError, EngineError):
            await search.task
