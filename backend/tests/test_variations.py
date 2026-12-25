"""变化图的主线解析、提子、续算、停一手与原局面隔离。"""

import asyncio
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.katago import Analysis, KataGoEngine
from playgo.rules import BLACK, WHITE


def test_pv_uses_coordinates_instead_of_visit_counts():
    engine = KataGoEngine(Path("x"), Path("y"), "eigen")
    info = {
        "move": "J9",
        "order": 0,
        "winrate": 0.7,
        "scoreLead": 4,
        "pv": ["J9", "pass", "A1", "K8", "B3"],
        "pvVisits": [120, 81, 32],
    }
    result = engine._normalize(
        {
            "moveInfos": [info],
            "ownership": [0.0] * 81,
            "rootInfo": {"winrate": 0.65, "scoreLead": 5},
        },
        WHITE,
        9,
    )
    # 9 路越界点 K8 不能折算成下一行的 A7，也不能跳过它再接 B3。
    assert result.best_moves[0]["pv"] == [8, None, 72]
    info["pv"] = []
    assert engine._normalize(
        {
            "moveInfos": [info],
            "ownership": [0.0] * 81,
            "rootInfo": {"winrate": 0.65, "scoreLead": 5},
        },
        BLACK,
        9,
    ).best_moves[0]["pv"] == [8]


@pytest.fixture
def app_state(tmp_path, monkeypatch):
    state = main.AppState()
    state.sessions.game = GameSession(GameConfig(size=9, komi=6.5))
    state.game.play(BLACK, 1)
    state.emit_state = Mock()
    engine = Mock(analyze=AsyncMock(), is_gpu=False, instance_id="variations")
    state.engine.engine = engine
    state.engine.ensure_started = AsyncMock(return_value=engine)
    monkeypatch.setattr(main, "state", state)
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    (tmp_path / "setup.sgf").write_bytes(b"(;SZ[9]KM[0.5]AB[aa]AW[ba]PL[W];W[ab])")
    return state


def version(name):
    return hashlib.sha256((settings.RECORDS_DIR / name).read_bytes()).hexdigest()


async def collect(req):
    response = await main.hint_variation(req)
    assert response.media_type == "application/x-ndjson"
    reports = []
    async for chunk in response.body_iterator:
        assert isinstance(chunk, str)
        reports.append(json.loads(chunk))
    return reports


@pytest.mark.parametrize("limit", [10, 20])
def test_preview_full_pv_has_no_search_or_side_effects(app_state, limit):
    game = app_state.game
    before = game.snapshot()
    line = [20, 40, 21, 41, 22, 42, 23, 43, 24, 44, 25, 45, 26, 46, 27, 47, 28, 48, 29, 49, 30]
    req = main.VariationReq(game_id=game.id, moves=1, pv=line, limit=limit)
    (data,) = asyncio.run(collect(req))
    assert data["done"]
    assert [m["point"] for m in data["moves"]] == line[: limit + 1]
    assert [m["color"] for m in data["moves"][:2]] == [WHITE, BLACK]
    assert app_state.game.snapshot() == before
    app_state.emit_state.assert_not_called()
    app_state.engine.ensure_started.assert_not_awaited()


@pytest.mark.parametrize("gpu", [True, False])
def test_setup_white_first_capture_then_extend_with_real_history(app_state, gpu):
    engine = app_state.engine.engine
    engine.is_gpu = gpu
    engine.analyze.side_effect = [
        Analysis(BLACK, 0.6, 1, [], [{"point": 40, "pv": [40, None]}]),
        Analysis(BLACK, 0.7, 2, [], [{"point": 8}], top_is_pass=True),
    ]
    before = app_state.game.snapshot()
    req = main.VariationReq(file="setup.sgf", record_version=version("setup.sgf"), moves=0, pv=[9])
    first, second, last = asyncio.run(collect(req))
    assert first == {
        "move_count": 0,
        "record_version": version("setup.sgf"),
        "moves": [{"point": 9, "color": WHITE, "captured": [0]}],
        "done": False,
    }
    assert not second["done"]
    assert last["done"]
    assert [m["point"] for m in last["moves"]] == [9, 40, None, None]
    call1, call2 = engine.analyze.await_args_list
    assert call1.args == ([(WHITE, 9)],)
    assert call2.args == ([(WHITE, 9), (BLACK, 40), (WHITE, None)],)
    assert call2.kwargs["to_move"] == BLACK
    assert call2.kwargs["size"] == 9
    assert call2.kwargs["komi"] == 0.5
    assert call2.kwargs["initial_stones"] == ((BLACK, 0), (WHITE, 1))
    assert call2.kwargs["max_visits"] == (settings.HINT_VISITS if gpu else settings.HINT_VISITS_CPU)
    assert app_state.game.snapshot() == before
    assert not app_state.reviews.active


def test_preview_rejects_stale_games_and_illegal_lines(app_state):
    game = app_state.game
    with pytest.raises(HTTPException) as exc:
        asyncio.run(collect(main.VariationReq(game_id="stale", moves=1, pv=[40])))
    assert exc.value.status_code == 409
    req = main.VariationReq(game_id=game.id, moves=1, pv=[1])
    (data,) = asyncio.run(collect(req))
    assert data["error"]["code"] == "move.occupied"
    assert len(game.moves) == 1
    app_state.engine.ensure_started.assert_not_awaited()


def test_preview_cancels_when_original_prefix_changes(app_state):
    async def scenario():
        game = app_state.game
        req = main.VariationReq(game_id=game.id, moves=1, pv=[40])
        stream = aiter((await main.hint_variation(req)).body_iterator)
        await anext(stream)
        game.undo()
        game.play(BLACK, 2)
        with pytest.raises(StopAsyncIteration):
            await anext(stream)
        app_state.engine.engine.analyze.assert_not_awaited()

    asyncio.run(scenario())


def test_played_variation_preserves_recorded_color_and_capture(app_state):
    before = app_state.game.snapshot()
    req = main.VariationReq(
        file="setup.sgf",
        record_version=version("setup.sgf"),
        moves=0,
        pv=[9, None, None],
        played=True,
    )
    (result,) = asyncio.run(collect(req))
    assert result["moves"][0] == {"color": WHITE, "point": 9, "captured": [0]}
    assert [m["color"] for m in result["moves"]] == [WHITE, BLACK, WHITE]
    assert app_state.game.snapshot() == before
    app_state.engine.ensure_started.assert_not_awaited()


def test_played_pass_uses_original_move_then_ai_replies(app_state, tmp_path):
    (tmp_path / "pass.sgf").write_bytes(b"(;SZ[9]KM[6.5];B[ba];W[];B[ab])")
    engine = app_state.engine.engine
    engine.analyze.return_value = Analysis(
        BLACK, 0.7, 1, [], [{"point": 40, "pv": [40, None, None]}]
    )
    req = main.VariationReq(
        file="pass.sgf", record_version=version("pass.sgf"), moves=1, pv=[None], played=True
    )
    first, result = asyncio.run(collect(req))
    assert first["moves"] == [{"color": WHITE, "point": None, "captured": []}]
    assert [move["point"] for move in result["moves"]] == [None, 40, None, None]
    assert engine.analyze.await_args.args == ([(BLACK, 1), (WHITE, None)],)
    assert engine.analyze.await_args.kwargs["to_move"] == BLACK


@pytest.mark.parametrize(("moves", "point"), [(0, 40), (0, None), (1, 40)])
def test_played_variation_rejects_changed_move_or_end_of_record(app_state, moves, point):
    req = main.VariationReq(
        file="setup.sgf", record_version=version("setup.sgf"), moves=moves, pv=[point], played=True
    )
    with pytest.raises(HTTPException) as exc:
        asyncio.run(collect(req))
    assert exc.value.status_code == 409
    app_state.engine.ensure_started.assert_not_awaited()


def test_played_variation_is_review_only(app_state):
    for req in (
        main.VariationReq(game_id=app_state.game.id, moves=1, pv=[40], played=True),
        main.VariationReq(game_id=app_state.game.id, moves=1, pv=[None]),
        main.VariationReq(
            file="setup.sgf", record_version=version("setup.sgf"), moves=0, pv=[None]
        ),
    ):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(collect(req))
        assert exc.value.status_code == 400
    app_state.engine.ensure_started.assert_not_awaited()


def test_preview_replaced_while_open(app_state, tmp_path):
    async def run():
        req = main.VariationReq(
            file="setup.sgf", moves=0, pv=[9], record_version=version("setup.sgf")
        )
        stream = (await main.hint_variation(req)).body_iterator
        assert json.loads(await anext(stream))["record_version"] == req.record_version
        (tmp_path / "setup.sgf").write_bytes(b"(;SZ[9];B[aa])")
        assert json.loads(await anext(stream))["error"]["code"] == "record.stale"
        app_state.engine.engine.analyze.assert_not_awaited()
        with pytest.raises(HTTPException) as stale:
            await main.hint_variation(req)
        assert stale.value.status_code == 409

    asyncio.run(run())


@pytest.mark.parametrize("played", [True, False])
def test_pinned_before_first_frame(app_state, played):
    async def run():
        req = main.VariationReq(
            file="setup.sgf", record_version=version("setup.sgf"), moves=0, pv=[9], played=played
        )
        stream = (await main.hint_variation(req)).body_iterator
        hint = (await main.review.review_hint_stream(req.file, 0, req.record_version)).body_iterator
        app_state.engine.engine = Mock()
        for response in (stream, hint):
            assert json.loads(await anext(response))["error"]["code"] == "engine.exited"
        app_state.engine.ensure_started.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("played", [True, False])
def test_deleted_while_waiting_for_engine(app_state, tmp_path, played):
    async def run():
        req = main.VariationReq(
            file="setup.sgf", record_version=version("setup.sgf"), moves=0, pv=[9], played=played
        )
        response = await main.hint_variation(req)
        engine = app_state.engine.engine

        async def start():
            (tmp_path / "setup.sgf").unlink()
            return engine

        app_state.engine.ensure_started = start
        stream = response.body_iterator
        assert not json.loads(await anext(stream))["done"]
        assert json.loads(await anext(stream))["error"]["code"] == "record.stale"
        engine.analyze.assert_not_awaited()

    asyncio.run(run())
