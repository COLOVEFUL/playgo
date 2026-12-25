"""单引擎的准入和临时共享。只在服务事件循环内使用。"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Generic, TypeVar

from playgo.errors import PlayGoError

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine


class EngineError(PlayGoError):
    """引擎错误。code 供前端本地化文案。"""


class QueueClosed(EngineError):
    """尚未执行的任务不能引发重启或在另一引擎重新提交。"""


@dataclass(eq=False)
class Ticket:
    priority: int
    continuous: bool
    ready: asyncio.Future[None]


class Scheduler:
    """两个实际槽，最多一个无限期搜索。等待名单最后一位保留给实战。"""

    def __init__(self, capacity: int = 32):
        self.capacity = capacity
        self.waiting: list[Ticket] = []
        self.running: set[Ticket] = set()
        self.burst = 0
        self.closed = False

    def _dispatch(self):
        while not self.closed and len(self.running) < 2:
            long_running = any(t.continuous for t in self.running)
            eligible = [
                t
                for t in self.waiting
                if not t.ready.done() and not (long_running and t.continuous)
            ]
            if not eligible:
                return
            # 每四次优先出队让最早的可运行请求先走。后台与有限前台工作均可推进。
            highest = max(eligible, key=lambda t: t.priority)
            ticket = eligible[0] if self.burst >= 4 else highest
            self.burst = 0 if ticket is eligible[0] else self.burst + 1
            self.waiting.remove(ticket)
            self.running.add(ticket)
            ticket.ready.set_result(None)

    @asynccontextmanager
    async def slot(self, priority: int, continuous: bool, timeout: float | None):
        if self.closed:
            raise QueueClosed(code="engine.exited")
        # 等待中的长流不能占完短查询的候补位置。已有长流时也允许短查询直接用空槽。
        free = len(self.running) < 2 and not (
            continuous and any(t.continuous for t in self.running)
        )
        if not free and len(self.waiting) >= self.capacity - int(priority < 100):
            raise EngineError(code="engine.queue_full")
        ticket = Ticket(priority, continuous, asyncio.get_running_loop().create_future())
        self.waiting.append(ticket)
        self._dispatch()
        try:
            try:
                async with asyncio.timeout(timeout):
                    await ticket.ready
            except TimeoutError:
                raise EngineError(code="engine.queue_timeout") from None
            if self.closed:
                raise QueueClosed(code="engine.exited")
            yield
        finally:
            if ticket in self.waiting:
                self.waiting.remove(ticket)
            self.running.discard(ticket)
            self._dispatch()

    def close(self):
        self.closed = True
        for ticket in self.waiting:
            if not ticket.ready.done():
                ticket.ready.set_exception(QueueClosed(code="engine.exited"))
        self.waiting.clear()


T = TypeVar("T")


@dataclass
class Work(Generic[T]):
    task: asyncio.Task[T]
    owners: int = 0


class SharedQueries:
    """只共享仍在运行的同来源短计算，快照、重试资格和收尾校验由各调用者独立负责。"""

    def __init__(self):
        self.active: dict[tuple, Work] = {}
        self.closed = False

    async def get(self, key: tuple, start: Callable[[], Coroutine[object, object, T]]) -> T:
        if self.closed:
            raise QueueClosed(code="engine.exited")
        work = self.active.get(key)
        if work is None or work.task.done():
            work = Work(asyncio.create_task(start()))
            self.active[key] = work
        work.owners += 1
        try:
            return await asyncio.shield(work.task)
        finally:
            work.owners -= 1
            if not work.owners:
                if self.active.get(key) is work:
                    self.active.pop(key)
                if not work.task.done():
                    work.task.cancel()
                await asyncio.gather(work.task, return_exceptions=True)

    async def close(self):
        self.closed = True
        tasks = [w.task for w in self.active.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.active.clear()


async def short_analysis(engine, moves, *, queries: SharedQueries | None, scope: tuple, **options):
    """补算的身份包含来源和完整输入。引擎和用途不同，即使盘面相同也要分别计算。"""
    if queries is None:
        return await engine.analyze(moves, **options)
    key = (id(engine), scope, tuple(moves), tuple(sorted(options.items())))
    return await queries.get(key, lambda: engine.analyze(moves, **options))


async def on_engine(manager, engine, moves, **options):
    """创建共享任务后可能先执行了切换。开始自己的首次查询前再次核对绑定。"""
    if manager.engine is not engine or not manager.is_current(engine):
        raise QueueClosed(code="engine.exited")
    return await manager.analyze(moves, **options)
