"""两槽真时序，控制释放次序，避免依赖机器算力。"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from playgo.analysis_queue import (
    EngineError,
    QueueClosed,
    Scheduler,
    SharedQueries,
    on_engine,
    short_analysis,
)
from playgo.diagnostics import Diagnostics
from playgo.katago import EngineManager


def test_priorities_capacity_cancellation_and_shutdown():
    async def scenario():
        queue = Scheduler(capacity=3)
        started = []
        gate = asyncio.Event()

        async def run(tag, priority=0, continuous=False, timeout=1):
            async with queue.slot(priority, continuous, timeout):
                started.append(tag)
                if tag == "hold":
                    await gate.wait()

        async with queue.slot(0, continuous=True, timeout=None):
            blocked = asyncio.create_task(run("hold"))
            await asyncio.sleep(0)
            with pytest.raises(EngineError) as e:
                await run("expired", timeout=0.001)
            assert e.value.code == "engine.queue_timeout"
            backlog = asyncio.create_task(run("review", -100))
            short = asyncio.create_task(run("short"))
            await asyncio.sleep(0)
            with pytest.raises(EngineError) as e:
                await run("excess")
            assert e.value.code == "engine.queue_full"
            play = asyncio.create_task(run("play", 100))
            await asyncio.sleep(0)
            gate.set()
            await asyncio.gather(play, short, backlog, blocked)
            assert started == ["hold", "play", "short", "review"]
            other = asyncio.create_task(run("second", continuous=True))
            await asyncio.sleep(0)
            assert not other.done()
            other.cancel()
            with pytest.raises(asyncio.CancelledError):
                await other
            waiter = asyncio.create_task(run("lost", continuous=True))
            await asyncio.sleep(0)
            queue.close()
            with pytest.raises(EngineError) as e:
                await waiter
            assert e.value.code == "engine.exited"
        assert not queue.waiting
        assert not queue.running

    asyncio.run(asyncio.wait_for(scenario(), 4))


def test_work_conserving_with_fair_turns():
    async def scenario():
        q = Scheduler()
        order = []

        async def run(n):
            async with q.slot(100 if n else -100, continuous=False, timeout=2):
                order.append(n)

        async with q.slot(0, continuous=True, timeout=None):
            async with q.slot(0, continuous=False, timeout=1):
                all_tasks = [asyncio.create_task(run(i)) for i in range(12)]
                await asyncio.sleep(0)
            await asyncio.gather(*all_tasks)
        assert order.index(0) == 4
        assert order[:4] == list(range(1, 5))

    asyncio.run(scenario())


def test_share_owner_and_last_cancellation():
    async def scenario():
        shared = SharedQueries()
        event = asyncio.Event()
        work = AsyncMock(side_effect=event.wait)

        def ask(key):
            return asyncio.create_task(shared.get(key, work))

        a, b, c = ask(("quick", 1)), ask(("quick", 1)), ask(("quick", 2))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert work.await_count == 2
        second = shared.active[("quick", 2)].task
        a.cancel()
        c.cancel()
        await asyncio.gather(a, c, return_exceptions=True)
        assert second.cancelled()
        assert not b.done()
        event.set()
        assert await b
        assert not shared.active
        await shared.close()
        with pytest.raises(EngineError):
            await shared.get(("other",), work)

    asyncio.run(scenario())


def test_local_diagnostic_window():
    time = [5.0]
    diag = Diagnostics(lambda: time[0])
    rid = "123456abcdef"
    for _ in range(22):
        diag.emit("timeout", "hint", rid)
    assert not diag.samples
    assert len(diag.errors) == 12
    assert rid not in json.dumps(diag.view())
    diag.configure(60)
    for _ in range(700):
        diag.emit("first", "hint", rid, 0.203, backend="eigen")
    assert len(diag.samples) == 512
    assert not diag.render("unknown", 1, 2)
    assert diag.render(rid, 101, 131)
    assert not diag.render(rid, 101, 131)
    assert diag.samples[-1]["ms"] == 131
    diag.emit("first", "hint", rid)
    time[0] += 61
    before = list(diag.samples)
    assert not diag.render(rid, 11, 12)
    diag.emit("queue", "hint", rid)
    assert before == list(diag.samples)
    assert not diag.enabled


def test_engine_switch_and_budget_separate_computations():
    async def scenario():
        engine = SimpleNamespace(analyze=AsyncMock(return_value=1))
        manager = SimpleNamespace(engine=object(), analyze=AsyncMock())
        with pytest.raises(QueueClosed):
            await on_engine(manager, engine, [])
        manager.analyze.assert_not_awaited()
        queries = SharedQueries()
        await asyncio.gather(
            *[
                short_analysis(
                    engine,
                    [(1, 0), (2, None)],
                    max_visits=v,
                    queries=queries,
                    scope=(purpose, version),
                )
                for purpose, version, v in [
                    ("hint", "A", 5),
                    ("hint", "A", 5),
                    ("hint", "B", 5),
                    ("hint", "A", 10),
                    ("line", "A", 5),
                ]
            ]
        )
        assert engine.analyze.await_count == 4
        assert not queries.active

    asyncio.run(scenario())


def test_pending_first_submission_cannot_cross_a_restart(monkeypatch):
    async def run():
        manager = EngineManager()
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def stop():
            old.ready = False
            started.set()
            await stopped.wait()

        old = SimpleNamespace(ready=True, stop=stop)
        manager.engine = old
        manager.analyze = AsyncMock()
        monkeypatch.setattr(manager, "_ordered_packages", list)
        queries = SharedQueries()
        pending = asyncio.create_task(queries.get(("quick",), lambda: on_engine(manager, old, [])))
        change = asyncio.create_task(manager.restart())
        await started.wait()
        with pytest.raises(QueueClosed):
            await pending
        manager.analyze.assert_not_awaited()
        another = asyncio.create_task(manager.ensure_started())
        await asyncio.sleep(0)
        assert not another.done()
        stopped.set()
        for task in (change, another):
            with pytest.raises(EngineError) as err:
                await task
            assert err.value.code == "engine.not_installed"

    asyncio.run(asyncio.wait_for(run(), 3))
