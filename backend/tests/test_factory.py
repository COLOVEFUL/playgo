"""真实 ASGI 生命周期，使用不同的棋谱库、引擎和单调时钟。"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from playgo import main, runtime
from playgo.recovery import RecoveryStore


def test_import_does_not_create_directories(tmp_path):
    package = tmp_path / "backend/src/playgo"
    shutil.copytree(
        Path(main.__file__).parent, package, ignore=shutil.ignore_patterns("__pycache__")
    )
    env = dict(os.environ, PYTHONPATH=str(package.parent), PYTHONDONTWRITEBYTECODE="1")
    env.pop("PLAYGO_RECORDS", None)
    subprocess.run(
        [sys.executable, "-c", "from playgo.main import create_app; create_app()"],
        cwd=tmp_path,
        env=env,
        check=True,
    )
    assert not (tmp_path / "records").exists()
    assert not (tmp_path / "backend/engines").exists()


def engine():
    return SimpleNamespace(
        ensure_started=AsyncMock(),
        analyze=AsyncMock(),
        status=lambda: {"available": True},
        begin_shutdown=Mock(),
        shutdown=AsyncMock(),
        engine=None,
    )


@asynccontextmanager
async def running(app):
    incoming = asyncio.Queue()
    outgoing = asyncio.Queue()
    task = asyncio.create_task(app({"type": "lifespan", "state": {}}, incoming.get, outgoing.put))
    await incoming.put({"type": "lifespan.startup"})
    start = await outgoing.get()
    assert start["type"] == "lifespan.startup.complete", start
    try:
        yield
    finally:
        await incoming.put({"type": "lifespan.shutdown"})
        await task
        assert (await outgoing.get())["type"] == "lifespan.shutdown.complete"


async def call(app, path="state", body=None, status=200):
    scope = {
        "type": "http",
        "scheme": "http",
        "method": "POST" if body is not None else "GET",
        "path": "/api/" + path,
        "client": ("127.0.0.1", 55555),
        "headers": [
            (b"content-type", b"application/json"),
            (b"host", b"127.0.0.1:9999"),
            (b"origin", b"http://127.0.0.1:9999"),
        ],
        "query_string": b"",
    }
    send = AsyncMock()
    await app(
        scope,
        AsyncMock(return_value={"type": "http.request", "body": json.dumps(body).encode()}),
        send,
    )
    start, response = (c.args[0] for c in send.await_args_list)
    assert start["status"] == status, response
    return json.loads(response["body"])


def test_two_apps_byoyomi_and_restart(tmp_path):
    async def scenario():
        a, b = engine(), engine()
        clock = [100.0]
        left = main.create_app(
            records=tmp_path / "a", engine=a, clock=lambda: clock[0], recovery=RecoveryStore()
        )
        right = main.create_app(records=tmp_path / "b", engine=b, clock=lambda: 99.0)
        async with running(right):
            async with running(left):
                await asyncio.gather(
                    call(left, "game/new", {"size": 9, "time_preset": "blitz"}),
                    call(right, "game/new", {"size": 13}),
                )
                snap = await call(right)
                assert snap["game"]["size"] == 13
                clock[0] += 336
                rev = (await call(left))["session"]["revision"]
                await call(left, "game/suspend", {"revision": snap["session"]["revision"]}, 409)
                await call(left, "game/suspend", {"revision": rev})
                assert (await call(left))["session"]["paused"]["size"] == 9
                assert runtime.active.get() is None
            a.shutdown.assert_awaited_once()
            b.shutdown.assert_not_awaited()
            assert (await call(right)) == snap
            resumed = main.create_app(records=tmp_path / "a", engine=engine(), clock=lambda: 777.0)
            async with running(resumed):
                rev = (await call(resumed))["session"]["revision"]
                await call(resumed, "game/restore", {"revision": rev})
                game = (await call(resumed))["game"]
                assert game["size"] == 9
                black = game["clocks"]["1"]
                assert black["in_byo"]
                assert black["byo_periods"] == 2
                assert black["byo_left"] == 24
                assert (await call(right)) == snap
        b.shutdown.assert_awaited_once()

    asyncio.run(asyncio.wait_for(scenario(), 10))


def test_all_game_writes_check_seen_revision(tmp_path):
    async def run():
        app = main.create_app(records=tmp_path, engine=engine())
        async with running(app):
            await call(app, "game/new", {"size": 9, "time_preset": "free"})
            snap = await call(app)
            revision = snap["session"]["revision"]
            stored = (tmp_path / ".unfinished.json").read_bytes()
            for action, fields in {
                "move": {"point": 0},
                "pass": {},
                "score": {},
                "resign": {"color": 1},
                "undo": {},
                "dead-stones": {"points": []},
                "resume": {},
                "confirm-score": {},
            }.items():
                schema = app.openapi()
                request = schema["paths"]["/api/game/" + action]["post"]["requestBody"]
                assert request["required"]
                ref = request["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
                model = schema["components"]["schemas"][ref]
                assert "revision" in model["required"]
                assert model["properties"]["revision"]["type"] == "string"
                for version in ({}, {"revision": None}, {"revision": "stale"}):
                    error = await call(app, "game/" + action, fields | version, 409)
                    assert error["detail"]["code"] == "game.stale"
                    assert (await call(app))["session"]["revision"] == revision
                    assert (tmp_path / ".unfinished.json").read_bytes() == stored
            await call(app, "game/move", {"point": 0, "revision": revision})
            await call(app, "game/pass", {"revision": revision}, 409)
            assert len((await call(app))["game"]["moves"]) == 1

    asyncio.run(run())


def test_second_ai_turn_crosses_byoyomi_during_hint_cleanup(tmp_path):
    async def run():
        clock = [100.0]
        mgr = engine()
        mgr.status = lambda: {"available": True, "human_sl": {"installed": False}}

        async def pick(moves, *args, **kwargs):
            if len(moves) == 1:
                clock[0] += 299.9
                return 1, None
            assert len(moves) == 3
            return 3, None

        mgr.pick_move = AsyncMock(side_effect=pick)
        app = main.create_app(records=tmp_path, engine=mgr, clock=lambda: clock[0])
        async with running(app):
            await call(
                app,
                "game/new",
                {"size": 9, "time_preset": "blitz", "mode": "ai", "ai_style": "rank"},
            )
            state = app.state.playgo

            async def move(point):
                revision = (await call(app))["session"]["revision"]
                await call(app, "game/move", {"point": point, "revision": revision})

            await move(0)
            first = state.sessions.ai_task
            await first
            original = state.hints.cancel_stale

            async def advance():
                state.hints.cancel_stale = original
                before = state.revision
                clock[0] += 0.25
                await state.sessions.tick()
                assert before != state.revision
                await original()

            state.hints.cancel_stale = advance
            await move(2)
            second = state.sessions.ai_task
            assert second
            assert second is not first
            await second
            assert mgr.pick_move.await_count == 2
            assert [m.point for m in state.game.moves] == [0, 1, 2, 3]

    asyncio.run(asyncio.wait_for(run(), 10))
