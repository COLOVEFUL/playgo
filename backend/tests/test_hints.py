"""渐进推荐的预算、超时、取消、缓存和局面隔离回归。"""

import asyncio
import json
from collections.abc import AsyncGenerator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from playgo import contracts as wire
from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.hints import HintService
from playgo.katago import Analysis, EngineError, EngineManager, KataGoEngine
from playgo.rules import BLACK, WHITE


def analysis(visits, point=40, *, size=9):
    return Analysis(
        WHITE,
        0.7,
        2.0,
        [0.91234, -0.81234] + [0.0] * (size**2 - 2),
        [{"point": point, "winrate_black": 0.7, "score_lead_black": 2.0, "order": 0}],
        visits=visits,
    )


class FakeEngine:
    def __init__(self, *, gpu=False):
        self.instance_id = f"engine-{id(self)}"
        self.is_gpu = gpu
        self.calls = []
        self.started = asyncio.Event()
        self.cancelled = False
        self.behavior = "normal"

    async def analyze(self, moves, **kwargs):
        self.calls.append((moves, kwargs))
        self.started.set()
        size = kwargs["size"]
        try:
            if self.behavior == "silent":
                await asyncio.Event().wait()
            kwargs["on_update"](analysis(80, size=size))
            await asyncio.sleep(0.001)
            kwargs["on_update"](analysis(40, 41, size=size))  # 旧/异常倒退报告不得覆盖
            kwargs["on_update"](analysis(400, 42, size=size))
            await asyncio.sleep(0.001)
            if self.behavior == "error":
                raise EngineError(code="engine.exited")
            if self.behavior == "hang":
                await asyncio.Event().wait()
            if self.behavior == "heartbeat":
                while True:
                    kwargs["on_update"](analysis(400, 42, size=size))
                    await asyncio.sleep(0.001)
            if self.behavior == "healthy":
                for visits in range(500, 508):
                    await asyncio.sleep(0.03)
                    kwargs["on_update"](analysis(visits, 42, size=size))
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return analysis(kwargs["max_visits"], 43, size=size)


def manager(engine):
    return SimpleNamespace(
        engine=engine,
        ensure_started=AsyncMock(return_value=engine),
        is_current=lambda obj: obj is engine,
    )


def stream(service, mgr, *, current=lambda: True, source=("test",), moves=None, komi=6.5):
    return service.stream(
        mgr,
        moves or [(BLACK, 1)],
        to_move=WHITE,
        size=9,
        komi=komi,
        source=source,
        is_current=current,
    )


async def collect(iterator):
    frames = [json.loads(line) async for line in iterator]
    for frame in frames:
        (wire.Failure if "error" in frame else wire.HintFrame).model_validate(frame)
    return frames


@pytest.mark.parametrize("count", [2, 7])
def test_stream_and_live_hint_offer_five_candidates_without_padding(monkeypatch, count):
    async def scenario():
        ana = analysis(settings.ENGINE_MAX_VISITS)
        ana.best_moves = [
            {"point": 40 + i, "winrate_black": 0.7, "score_lead_black": 2.0, "order": i}
            for i in range(count)
        ]
        engine = FakeEngine()
        engine.analyze = AsyncMock(return_value=ana)
        mgr = manager(engine)
        service = HintService()
        result = (await collect(stream(service, mgr)))[-1]
        app_state = main.AppState()
        app_state.sessions.game = GameSession(GameConfig(size=9, komi=6.5))
        app_state.engine = mgr
        mgr.analyze = AsyncMock(return_value=ana)
        monkeypatch.setattr(main, "state", app_state)
        live = await main.hint()
        assert live is not None
        expected = list(range(40, 40 + min(count, 5)))
        assert [move["point"] for move in result["moves"]] == expected
        assert [move["point"] for move in live["moves"]] == expected

    asyncio.run(scenario())


@pytest.mark.parametrize("gpu", [True, False])
@pytest.mark.parametrize("point", [0, None])
def test_previous_hint_is_read_only_and_keeps_the_opening(monkeypatch, gpu, point):
    async def scenario():
        app_state = main.AppState()
        monkeypatch.setattr(main, "state", app_state)
        stones = ((BLACK, 2), (BLACK, 78))
        g = GameSession(
            GameConfig(size=9, komi=0.5, initial_stones=stones, initial_player=WHITE, takeover=True)
        )
        app_state.sessions.game = g
        engine = FakeEngine(gpu=gpu)
        ana = analysis(200)
        ana.top_is_pass = True
        ana.pass_winrate_black = 0.74
        ana.pass_score_lead_black = -4.5
        engine.analyze = AsyncMock(return_value=ana)
        app_state.engine = manager(engine)
        # 开局摆子不算上一手。
        assert await main.hint(previous=True) is None
        engine.analyze.assert_not_awaited()
        if point is None:
            g.pass_move(WHITE)
        else:
            g.play(WHITE, point)
        snap = g.snapshot()
        prior = await main.hint(previous=True)
        assert prior is not None
        assert prior["move_count"] == 0
        assert prior["to_play"] == WHITE
        assert prior["winrate_black"] == 0.7
        assert prior["recommend_pass"]
        assert prior["pass_winrate_black"] == 0.74
        assert prior["pass_score_lead_black"] == -4.5
        engine.analyze.assert_awaited_once_with(
            [],
            to_move=WHITE,
            initial_stones=stones,
            size=9,
            komi=0.5,
            max_visits=settings.HINT_VISITS if gpu else settings.HINT_VISITS_CPU,
            timeout=settings.HINT_FIRST_RESULT_SECONDS,
        )
        assert g.snapshot() == snap
        assert app_state._hint_cache is None
        assert app_state._terr_cache is None
        g.play(BLACK, 25)
        second = await main.hint(previous=True)
        assert second is not None
        assert second["move_count"] == 1
        assert second["to_play"] == BLACK
        assert engine.analyze.await_args is not None
        assert engine.analyze.await_args.args[0] == [(WHITE, point)]
        result = (await collect((await main.hint_stream()).body_iterator))[-1]
        assert result["pass_winrate_black"] == 0.74
        assert result["pass_score_lead_black"] == -4.5
        assert result["winrate_black"] == 0.7

    asyncio.run(scenario())


def test_previous_hint_drops_replayed_position_with_same_count(monkeypatch):
    async def scenario():
        app_state = main.AppState()
        monkeypatch.setattr(main, "state", app_state)
        g = GameSession(GameConfig(size=13, komi=6.5))
        app_state.sessions.game = g
        g.play(BLACK, 0)
        g.play(WHITE, 1)

        async def analyze(moves, **kwargs):
            assert moves == [(BLACK, 0)]
            assert kwargs["to_move"] == WHITE
            assert kwargs["size"] == 13
            g.undo()
            g.play(WHITE, 2)
            return analysis(80)

        engine = FakeEngine()
        engine.analyze = AsyncMock(side_effect=analyze)
        app_state.engine = manager(engine)
        assert await main.hint(previous=True) is None

    asyncio.run(scenario())


def test_move_cancels_previous_hint_before_ai_turn(monkeypatch):
    async def scenario():
        app_state = main.AppState()
        monkeypatch.setattr(main, "state", app_state)
        game = GameSession(GameConfig(size=9))
        app_state.sessions.game = game
        game.play(BLACK, 0)
        engine = FakeEngine()
        engine.behavior = "silent"
        app_state.engine = manager(engine)
        task = asyncio.create_task(main.hint(previous=True))
        await asyncio.wait_for(engine.started.wait(), timeout=1)
        await main.play_move(main.MoveReq(point=1))
        assert engine.cancelled
        assert await task is None
        assert not app_state.hints._active

    asyncio.run(scenario())


@pytest.mark.parametrize("gpu", [True, False])
def test_single_continuous_search_and_final_cache(gpu):
    async def scenario():
        engine = FakeEngine(gpu=gpu)
        mgr, service = manager(engine), HintService()
        result = await collect(stream(service, mgr))
        assert result[0]["visits"] == 80
        assert result[0]["thinking"]
        # 白方行棋时同样是正值黑地、负值白地，首报、增量和缓存均带归属。
        assert all(item["ownership"] == [0.912, -0.812] + [0.0] * 79 for item in result)
        assert result[-1]["stop_reason"] == "visits"
        assert not result[-1]["thinking"]
        assert result[-1]["visits"] >= result[-1]["ai_visits"] * 10
        assert [r["visits"] for r in result] == sorted(r["visits"] for r in result)
        for moves, kwargs in engine.calls:
            assert moves == [(BLACK, 1)]
            assert kwargs["size"] == 9
            assert kwargs["komi"] == 6.5
            assert kwargs["max_visits"] <= settings.ENGINE_MAX_VISITS
            assert kwargs["max_visits"] == settings.ENGINE_MAX_VISITS
            assert kwargs["timeout"] is None
            assert kwargs["max_time"] == 1e20
            assert "human_profile" not in kwargs
        cached = await collect(stream(service, mgr))
        assert cached == [result[-1]]
        assert len(engine.calls) == 1
        await collect(stream(service, mgr, komi=0.5))
        await collect(stream(service, mgr, moves=[(BLACK, 2)]))
        assert len(engine.calls) == 3
        # 同预算下切换引擎实例，也不能复用旧缓存。
        replacement = FakeEngine(gpu=gpu)
        await collect(stream(service, manager(replacement)))
        assert len(replacement.calls) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("behavior", "reason"), [("hang", "idle"), ("heartbeat", "idle"), ("error", "error")]
)
def test_stalled_visits_or_engine_error_preserves_latest(monkeypatch, behavior, reason):
    monkeypatch.setattr(settings, "HINT_IDLE_SECONDS", 0.04)

    async def scenario():
        engine = FakeEngine()
        engine.behavior = behavior
        service = HintService()
        result = await collect(stream(service, manager(engine)))
        assert result[-1]["visits"] == 400
        assert not result[-1]["thinking"]
        assert result[-1]["stop_reason"] == reason
        assert not service.cache
        if behavior != "error":
            assert engine.cancelled

    asyncio.run(scenario())


@pytest.mark.parametrize("gpu", [True, False])
@pytest.mark.parametrize("size", [9, 13, 19])
def test_territory_finishes_while_hint_keeps_running(monkeypatch, gpu, size):
    async def scenario():
        engine = FakeEngine(gpu=gpu)
        engine.behavior = "hang"
        app_state = main.AppState()
        app_state.sessions.game = GameSession(GameConfig(size=size, komi=6.5))
        app_state.game.play(BLACK, 1)
        app_state.engine = manager(engine)
        app_state.engine.analyze = AsyncMock(return_value=analysis(120, size=size))
        monkeypatch.setattr(main, "state", app_state)
        stream = (await main.hint_stream()).body_iterator
        assert isinstance(stream, AsyncGenerator)
        line = await anext(stream)
        assert isinstance(line, str)
        first = json.loads(line)
        assert first["thinking"]
        assert len(first["ownership"]) == size**2
        assert first["ownership"][1] == -0.812
        territory = await asyncio.wait_for(main.territory(), timeout=1)
        assert territory["move_count"] == first["move_count"] == 1
        assert territory["ownership"][1] == -0.81234
        assert len(territory["ownership"]) == size**2
        assert app_state.engine.analyze.await_args is not None
        assert app_state.engine.analyze.await_args.kwargs["size"] == size
        assert app_state.engine.analyze.await_args.kwargs["max_visits"] == (
            settings.TERRITORY_VISITS if gpu else settings.TERRITORY_VISITS_CPU
        )
        assert not engine.cancelled
        assert app_state.hints._active
        await stream.aclose()
        assert engine.cancelled
        assert await main.territory() == territory
        app_state.engine.analyze.assert_awaited_once()

    asyncio.run(scenario())


def test_stream_close_cancels_search():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service = HintService()
        iterator = stream(service, manager(engine))
        await anext(iterator)
        await iterator.aclose()
        assert engine.cancelled
        assert not service.cache

    asyncio.run(scenario())


def test_position_change_cancels_search(monkeypatch):
    monkeypatch.setattr(settings, "HINT_REPORT_SECONDS", 0.002)

    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        current = True
        iterator = stream(HintService(), manager(engine), current=lambda: current)
        await anext(iterator)
        current = False
        assert await collect(iterator) == []
        assert engine.cancelled

    asyncio.run(scenario())


def test_startup_is_bounded(monkeypatch):
    monkeypatch.setattr(settings, "HINT_FIRST_RESULT_SECONDS", 0.01)

    async def scenario():
        async def start():
            await asyncio.Event().wait()

        mgr = SimpleNamespace(ensure_started=start)
        result = await collect(stream(HintService(), mgr))
        assert result[0]["error"]["code"] == "engine.analyze_timeout"

    asyncio.run(scenario())


def test_healthy_progress_outlives_first_result_deadline(monkeypatch):
    monkeypatch.setattr(settings, "HINT_FIRST_RESULT_SECONDS", 0.03)
    monkeypatch.setattr(settings, "HINT_IDLE_SECONDS", 0.12)

    async def scenario():
        engine = FakeEngine()
        engine.behavior = "healthy"
        started = asyncio.get_running_loop().time()
        result = await collect(stream(HintService(), manager(engine)))
        assert asyncio.get_running_loop().time() - started > settings.HINT_FIRST_RESULT_SECONDS
        assert result[-1]["stop_reason"] == "visits"
        assert not result[-1]["thinking"]
        assert not engine.cancelled
        assert len(engine.calls) == 1

    asyncio.run(scenario())


def test_no_first_result_is_bounded(monkeypatch):
    monkeypatch.setattr(settings, "HINT_FIRST_RESULT_SECONDS", 0.01)

    async def scenario():
        engine = FakeEngine()
        engine.behavior = "silent"
        result = await collect(stream(HintService(), manager(engine)))
        assert result[-1]["error"]["code"] == "engine.analyze_timeout"
        assert engine.cancelled

    asyncio.run(scenario())


def test_backend_cancel_stale_works_without_client_disconnecting():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service = HintService()
        current = True
        iterator = stream(service, manager(engine), current=lambda: current)
        await anext(iterator)
        current = False
        # 客户端没有再读取/关闭流，后端依然主动取消引擎任务。
        await service.cancel_stale()
        assert engine.cancelled
        assert await collect(iterator) == []
        assert not service._active
        assert not service.cache

    asyncio.run(scenario())


def test_backend_cancel_preserves_valid_search():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service = HintService()
        iterator = stream(service, manager(engine))
        await anext(iterator)
        await service.cancel_stale()
        assert not engine.cancelled
        await service.cancel_all()
        assert engine.cancelled
        assert await collect(iterator) == []

    asyncio.run(scenario())


def test_duplicate_requests_share_one_search_until_last_disconnect():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service, mgr = HintService(), manager(engine)
        first = stream(service, mgr)
        initial = json.loads(await anext(first))
        second = stream(service, mgr)
        joined = json.loads(await anext(second))
        assert joined["visits"] >= initial["visits"]
        assert len(engine.calls) == 1
        assert len(service._active) == 1
        await first.aclose()
        assert not engine.cancelled
        await second.aclose()
        assert engine.cancelled
        assert not service._active
        assert not service._running

    asyncio.run(scenario())


def test_shared_search_fans_out_final_result_to_all_clients():
    async def scenario():
        engine = FakeEngine()
        service, mgr = HintService(), manager(engine)
        first, second = await asyncio.gather(
            collect(stream(service, mgr)),
            collect(stream(service, mgr)),
        )
        assert first[-1] == second[-1]
        assert first[-1]["stop_reason"] == "visits"
        assert len(engine.calls) == 1
        assert await collect(stream(service, mgr)) == [first[-1]]
        assert len(engine.calls) == 1
        assert not service._active
        assert not service._running

    asyncio.run(scenario())


def test_position_change_cancels_shared_search_for_every_subscriber():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service, mgr = HintService(), manager(engine)
        current = True
        first = stream(service, mgr, current=lambda: current)
        second = stream(service, mgr, current=lambda: current)
        await anext(first)
        await anext(second)
        current = False
        await service.cancel_stale()
        assert engine.cancelled
        assert await collect(first) == []
        assert await collect(second) == []
        assert not service._active
        assert not service._running

    asyncio.run(scenario())


@pytest.mark.parametrize("action", ["move", "pass", "undo", "new", "score", "resign", "ai"])
def test_game_mutation_terminates_hint_before_handler_returns(monkeypatch, action):
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        app_state = main.AppState()
        game = GameSession(
            GameConfig(
                mode="ai" if action == "ai" else "pvp",
                takeover=True,
                review_source=("test.sgf", 0),
                time=settings.TimeSettings.presets()["free"],
            )
        )
        game.review_version = "a" * 64
        game.play(BLACK, 60)
        app_state.sessions.game = game
        app_state.emit_state = Mock()
        app_state.sessions.schedule_ai = Mock()
        app_state.sessions.auto_scoring = AsyncMock()
        app_state.engine = manager(engine)
        app_state.engine.pick_move = AsyncMock(return_value=(61, analysis(160)))
        monkeypatch.setattr(main, "state", app_state)
        moves = [(move.color, move.point) for move in game.moves]
        iterator = app_state.hints.stream(
            app_state.engine,
            moves,
            to_move=game.to_play,
            size=19,
            komi=7.5,
            source=(game.id,),
            is_current=lambda: (
                app_state.game is game
                and game.status == "playing"
                and moves == [(move.color, move.point) for move in game.moves]
            ),
        )
        await anext(iterator)
        match action:
            case "move":
                await main.play_move(main.MoveReq(point=61))
            case "pass":
                await main.pass_move(main.GameAction())
            case "undo":
                await main.undo(main.GameAction())
            case "new":
                await main.new_game(
                    main.NewGameReq(
                        mode="pvp",
                        time_preset="free",
                        revision=app_state.revision,
                        decision="discard",
                    )
                )
            case "score":
                await main.request_score(main.GameAction())
            case "resign":
                await main.resign(main.ResignReq(color=WHITE, revision=app_state.revision))
            case "ai":
                await app_state.sessions.ai_move()
        assert engine.cancelled
        assert await collect(iterator) == []
        assert not app_state.hints._active
        assert not app_state.hints.cache

    asyncio.run(scenario())


def test_rejected_move_does_not_cancel_valid_hint(monkeypatch):
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        app_state = main.AppState()
        game = GameSession(GameConfig())
        game.play(BLACK, 60)
        app_state.sessions.game = game
        app_state.engine = manager(engine)
        monkeypatch.setattr(main, "state", app_state)
        iterator = app_state.hints.stream(
            app_state.engine,
            [(BLACK, 60)],
            to_move=WHITE,
            size=19,
            komi=7.5,
            source=(game.id,),
            is_current=lambda: len(game.moves) == 1,
        )
        await anext(iterator)
        with pytest.raises(HTTPException):
            await main.play_move(main.MoveReq(point=60))
        assert not engine.cancelled
        assert isinstance(iterator, AsyncGenerator)
        await iterator.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel", [True, False])
def test_engine_query_progress_cap_and_terminate(cancel, monkeypatch):
    async def scenario():
        engine = KataGoEngine(Path("x"), Path("y"), "eigen")
        engine.ready = True
        writes, reports = [], []

        class Stdin:
            def write(self, data):
                writes.append(json.loads(data))

            async def drain(self):
                query = writes[0]
                response = {
                    "id": query["id"],
                    "isDuringSearch": True,
                    "rootInfo": {"visits": 4, "currentPlayer": "W", "winrate": 0.5, "scoreLead": 0},
                    "turnNumber": 0,
                    "ownership": [0.0] * 361,
                }
                engine._handle_stdout_line(json.dumps(response))

        monkeypatch.setattr(engine, "proc", SimpleNamespace(stdin=Stdin(), returncode=None))
        task = asyncio.create_task(
            engine.analyze(
                [],
                to_move=WHITE,
                initial_stones=((BLACK, 60), (BLACK, 300)),
                max_visits=settings.ENGINE_MAX_VISITS * 2,
                max_time=2,
                timeout=0.01,
                on_update=reports.append,
            )
        )
        await asyncio.sleep(0)
        if cancel:
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else EngineError):
            await task
        assert reports[0].visits == 4
        assert writes[0]["initialStones"] == [["B", "D16"], ["B", "Q4"]]
        assert writes[0]["initialPlayer"] == "W"
        assert writes[0]["moves"] == []
        assert writes[0]["analysisPVLen"] == settings.VARIATION_REPLIES
        assert writes[0]["maxVisits"] == settings.ENGINE_MAX_VISITS - engine.num_threads
        assert writes[0]["overrideSettings"]["maxTime"] == 2
        assert writes[-1]["action"] == "terminate"
        assert writes[-1]["terminateId"] == writes[0]["id"]
        assert not engine._pending
        assert not engine._progress

    asyncio.run(scenario())


def test_cancelled_start_waiter_does_not_orphan_engine(monkeypatch):
    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def start(engine):
            started.set()
            await release.wait()
            engine.ready = True

        monkeypatch.setattr(KataGoEngine, "start", start)
        monkeypatch.setattr("playgo.katago.package_installed", lambda _pkg: True)
        mgr = EngineManager()
        first = asyncio.create_task(mgr.ensure_started())
        await started.wait()
        startup = mgr._starting
        assert startup is not None
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert mgr._starting is startup
        assert not startup.cancelled()
        second = asyncio.create_task(mgr.ensure_started())
        release.set()
        engine = await second
        assert engine.ready
        assert mgr.engine is engine
        assert mgr._starting is None

    asyncio.run(scenario())


def test_engine_replacement_signals_every_subscriber():
    async def scenario():
        engine = FakeEngine()
        engine.behavior = "hang"
        service, mgr = HintService(), manager(engine)
        streams = [stream(service, mgr) for _ in range(2)]
        for it in streams:
            await anext(it)
        mgr.engine = FakeEngine()
        await service.cancel_stale()
        for it in streams:
            assert (await collect(it)) == [{"error": {"code": "engine.exited", "args": {}}}]
        assert not service.cache

    asyncio.run(scenario())
