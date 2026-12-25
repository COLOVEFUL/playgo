"""退出接口只使用临时棋谱、模拟退出回调和独立的应用状态。"""

import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest

from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.recovery import RecoveryStore
from playgo.rules import BLACK, WHITE
from playgo.trials import TrialStore


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    app = main.AppState()
    app.request_exit = Mock()
    app.broadcast = AsyncMock()
    app.recovery.load(tmp_path)
    app.trials.load(tmp_path)
    monkeypatch.setattr(main, "state", app)
    return app


async def post(
    revision,
    *,
    method="POST",
    client="127.0.0.1",
    host="localhost:5222",
    origin="http://localhost:5222",
    content_type="application/json",
    path="/api/app/exit",
):
    """直接通过 ASGI 路由，覆盖请求体、方法、依赖和异常映射。"""
    headers = {"host": host, "content-type": content_type}
    if origin:
        headers["origin"] = origin
    scope = {
        "type": "http",
        "scheme": "http",
        "path": path,
        "method": method,
        "client": (client, 1234),
        "query_string": b"",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
    }
    body = json.dumps({"revision": revision}).encode()
    send = AsyncMock()
    await main.app(scope, AsyncMock(return_value={"type": "http.request", "body": body}), send)
    start, response = (call.args[0] for call in send.await_args_list)
    return start["status"], json.loads(response["body"])


@pytest.mark.parametrize(
    ("options", "status"),
    [
        ({"method": "GET"}, 405),
        ({"client": "192.0.2.10"}, 403),
        ({"host": "other.test", "origin": "http://other.test"}, 403),
        ({"origin": "http://localhost:5223"}, 403),
        ({"origin": "https://other.test"}, 403),
        ({"origin": ""}, 403),
        ({"content_type": "text/plain"}, 422),
    ],
)
def test_exit_requires_local_origin(local, options, status):
    assert asyncio.run(post(local.revision, **options))[0] == status
    local.request_exit.assert_not_called()
    assert local.exit_task is None


def test_exit_guards(local):
    async def run():
        local.sessions.game = GameSession(GameConfig(size=9))
        revision = local.revision
        for stale in (None, "previous"):
            assert (await post(stale))[1]["detail"]["code"] == "game.stale"
        local.downloads.task = asyncio.create_task(asyncio.sleep(60))
        assert (await post(revision))[1]["detail"]["code"] == "download.busy"
        local.downloads.task.cancel()
        local.downloads.task = None
        local.game.resign(BLACK)
        local.recovery.prepare_result(local.game, settings.RECORDS_DIR)
        assert (await post(revision))[1]["detail"]["code"] == "recovery.result_pending"
        local.request_exit.assert_not_called()
        local.request_exit = None
        assert (await post(revision))[1]["detail"]["code"] == "app.exit_unavailable"
        assert local.exit_task is None
        assert local.game is not None

    asyncio.run(run())


def test_shutdown_stops_index_scan_and_finishes_writes(local, tmp_path):
    async def run():
        index = local.library = main.RecordIndex(tmp_path)
        index.task = asyncio.create_task(asyncio.sleep(60))
        index._writer = asyncio.create_task(asyncio.sleep(0))
        assert await post(local.revision) == (200, {"exiting": True})
        await asyncio.wait_for(main.shutdown(), 2)
        assert index.task.cancelled()
        assert index._writer.done()
        assert not index._writer.cancelled()

    asyncio.run(run())


@pytest.mark.parametrize("trial", [False, True])
def test_save_failure_keeps_session_then_retry(local, trial, monkeypatch, tmp_path):
    async def run():
        game = local.sessions.game = GameSession(GameConfig(size=9))
        saved = local.recovery.write(game)
        original = local.recovery.path.read_bytes()
        if trial:
            local.recovery.paused = saved
            game = local.sessions.game = GameSession(
                GameConfig(
                    size=9,
                    takeover=True,
                    review_source=("sample.sgf", 0),
                    time=settings.TimeSettings.presets()["free"],
                )
            )
            game.review_version = "c" * 64
            local.trials.save(game)
            saved_trial = local.trials.path.read_bytes()
        game.play(BLACK, 0)
        revision = local.revision
        ai = local.sessions.ai_task = asyncio.create_task(asyncio.sleep(60))
        with monkeypatch.context() as patch:
            patch.setattr("playgo.recovery.os.fsync", Mock(side_effect=OSError))
            status, reply = await post(revision)
        assert status == 503
        assert reply["detail"]["code"] == ("trial.save_failed" if trial else "recovery.save_failed")
        assert local.game is game
        assert local.revision == revision
        assert not ai.cancelling()
        assert not local.engine._closing.is_set()
        assert local.recovery.path.read_bytes() == original
        if trial:
            assert local.trials.path.read_bytes() == saved_trial
        local.request_exit.assert_not_called()
        assert await post(revision) == (200, {"exiting": True})
        assert ai.cancelled()
        local.request_exit.assert_called_once()
        local.broadcast.assert_awaited_once_with({"type": "exiting"})
        assert (await post(revision))[0] == 503
        assert (await post(None, path="/api/game/new"))[0] == 503
        await main.shutdown()
        assert not list(tmp_path.glob("*.sgf"))
        if trial:
            assert local.recovery.path.read_bytes() == original
            trials = TrialStore()
            trials.load(tmp_path)
            restored = trials.games[0].restore()
        else:
            restored = load_paused(tmp_path)
        assert restored.id == game.id
        assert restored.moves == game.moves

    asyncio.run(run())


def load_paused(folder):
    saved = RecoveryStore()
    saved.load(folder)
    assert saved.recovered
    assert saved.paused
    return saved.paused.restore()


@pytest.mark.parametrize("scoring", [False, True])
def test_exit_keeps_clock_and_scoring_even_after_disconnect(local, tmp_path, scoring):
    async def run():
        game = local.sessions.game = GameSession(GameConfig(size=9))
        game.play(BLACK, 0)
        game._turn_started -= 12
        if scoring:
            game.request_scoring()
            game.enter_scoring({0})
        entered = asyncio.Event()
        release = asyncio.Event()

        async def broadcast(_):
            entered.set()
            await release.wait()

        local.broadcast = broadcast
        job = asyncio.create_task(asyncio.sleep(60))
        local.reviews.active["sample"] = {"task": job}
        request = asyncio.create_task(post(local.revision))
        await asyncio.wait_for(entered.wait(), 2)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        release.set()
        await local.exit_task
        assert job.cancelled()
        assert not local.reviews.active
        local.request_exit.assert_called_once()
        restored = load_paused(tmp_path)
        assert restored.status == game.status
        assert restored.dead_stones == game.dead_stones
        assert restored.clocks[WHITE].main == pytest.approx(game.cfg.time.main_seconds - 12, abs=1)

    asyncio.run(run())
