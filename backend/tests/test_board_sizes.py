"""三种开局路数的全流程回归。只替换引擎和广播，棋谱写入临时目录。"""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from playgo import main, settings
from playgo.katago import Analysis, EngineError, KataGoEngine, from_kata_coords, to_kata_coords
from playgo.rules import BLACK, WHITE


@pytest.fixture
def app_state(monkeypatch, tmp_path):
    state = main.AppState()
    state.emit_state = Mock()
    state.broadcast = AsyncMock()
    monkeypatch.setattr(main, "state", state)
    monkeypatch.setattr(settings, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path / "records")
    return state


def test_default_and_advertised_sizes(app_state):
    assert tuple(asyncio.run(main.get_state())["board_sizes"]) == (9, 13, 19)
    snap = asyncio.run(main.new_game(main.NewGameReq()))
    assert snap["size"] == 19
    assert len(snap["board"]) == 361
    assert snap["komi"] == 7.5
    assert 0 < snap["clocks"]["1"]["display"] <= 1800


@pytest.mark.parametrize("size", [0, 8, 10, 17, 20, 25])
def test_unsupported_size_preserves_game_and_pending_ai(app_state, size):
    old = asyncio.run(main.new_game(main.NewGameReq(mode="ai", size=13)))
    pending = Mock()
    pending.done.return_value = False
    app_state.sessions.ai_task = pending
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.new_game(main.NewGameReq(size=size)))
    assert exc.value.status_code == 400
    assert exc.value.detail == {"code": "game.bad_board_size", "args": {}}
    assert app_state.game.id == old["id"]
    pending.cancel.assert_not_called()


@pytest.mark.parametrize("size", [None, "9", 13.5, True])
def test_size_must_be_an_integer(size):
    with pytest.raises(ValidationError):
        main.NewGameReq.model_validate({"size": size})


@pytest.mark.parametrize(
    ("size", "corner", "sgf"), [(9, "J1", "ii"), (13, "N1", "mm"), (19, "T1", "ss")]
)
def test_capture_undo_score_save_and_takeover(app_state, size, corner, sgf):
    async def run():
        snap = await main.new_game(main.NewGameReq(size=size, time_preset="free", komi=6.5))
        assert snap["size"] == size
        assert snap["board"] == [0] * size**2
        assert snap["clocks"]["1"]["unlimited"]
        last = size**2 - 1
        assert to_kata_coords(last, size) == corner
        assert from_kata_coords(corner, size) == last
        for p in (1, 0, size):
            await main.play_move(main.MoveReq(point=p))
        g = app_state.game
        assert g.moves[-1].captured == [0]
        assert (await main.undo(main.GameAction()))["undid"] == 1
        assert g.board.size == size
        assert g.board.grid[0] == WHITE
        with pytest.raises(HTTPException) as exc:
            await main.play_move(main.MoveReq(point=last + 1))
        assert exc.value.detail == {"code": "move.out_of_bounds", "args": {"point": last + 1}}
        await main.play_move(main.MoveReq(point=size))
        await main.play_move(main.MoveReq(point=last))
        app_state.engine.engine = Mock(is_gpu=False)
        app_state.engine.ensure_started = AsyncMock(return_value=app_state.engine.engine)
        ownership = [0.0] * size**2
        ownership[last] = 0.8
        analyze = AsyncMock(return_value=Analysis(BLACK, 0.7, 1.5, ownership))
        app_state.engine.analyze = analyze
        await main.pass_move(main.GameAction())
        await main.pass_move(main.GameAction())
        assert g.status == "scoring"
        assert g.dead_stones == {last}
        assert len(g.score_preview["ownership"]) == size**2
        assert g.score_preview["black_area"] == size**2
        assert g.score_preview["margin"] == size**2 - 6.5
        analyze.assert_awaited_once_with(
            [(BLACK, 1), (WHITE, 0), (BLACK, size), (WHITE, last), (BLACK, None), (WHITE, None)],
            to_move=BLACK,
            max_visits=settings.TERRITORY_VISITS_CPU,
            size=size,
            komi=6.5,
            initial_stones=(),
        )
        await main.set_dead_stones(main.DeadStonesReq(points=[]))
        await main.confirm_score(main.GameAction(revision=app_state.revision))
        (record,) = await main.records()
        assert record["size"] == size
        assert record["komi"] == 6.5
        text = (settings.RECORDS_DIR / record["file"]).read_text(encoding="utf-8")
        assert f"SZ[{size}]" in text
        assert f"W[{sgf}]" in text
        detail = await main.record_detail(record["file"])
        assert detail["size"] == size
        assert detail["moves"][3]["point"] == last
        trial = await main.review_takeover(
            main.TakeoverReq(file=record["file"], moves=4, record_version=detail["record_version"])
        )
        assert trial["size"] == size
        assert trial["board"] == list(g.board.grid)
        assert trial["captures"]["black"] == 1
        assert trial["komi"] == 6.5

    asyncio.run(run())


@pytest.mark.parametrize("size", [9, 13, 19])
def test_ai_first_move_and_new_board_clear_cached_positions(app_state, size):
    async def run():
        last = size**2 - 1
        app_state.engine.engine = Mock(is_gpu=True)
        app_state.engine.ensure_started = AsyncMock(return_value=app_state.engine.engine)
        app_state.engine.analyze = AsyncMock(
            side_effect=[Analysis(BLACK, 0.5, 0, [0.0] * n**2) for n in (19, size)]
        )
        await main.new_game(main.NewGameReq())
        assert len((await main.territory())["ownership"]) == 361
        await main.new_game(
            main.NewGameReq(size=size, decision="discard", revision=app_state.revision)
        )
        assert len((await main.territory())["ownership"]) == size**2
        assert app_state.engine.analyze.await_count == 2
        pick = AsyncMock(return_value=(last, None))
        app_state.engine.pick_move = pick
        await main.new_game(
            main.NewGameReq(
                mode="ai",
                size=size,
                komi=0.5,
                human_color=WHITE,
                ai_style="rank",
                decision="discard",
                revision=app_state.revision,
            )
        )
        await app_state.sessions.ai_task
        pick.assert_awaited_once_with([], BLACK, "10k", size=size, komi=0.5, style="rank")
        assert app_state.game.board.grid[last] == BLACK
        await main.play_move(main.MoveReq(point=0))
        assert (await main.undo(main.GameAction()))["undid"] == 1
        assert app_state.game.board.size == size
        assert app_state.game.board.grid[last] == BLACK

    asyncio.run(run())


@pytest.mark.parametrize("size", [9, 13, 19])
@pytest.mark.parametrize(("style", "rank"), [("rank", "10k"), ("human", "9d"), ("rank", "max")])
def test_ai_policies_use_real_board_area(size, style, rank):
    engine = KataGoEngine(Path("unused"), Path("unused"), "eigen")
    engine.human_model = Path("human")
    area = size**2
    policy = [0.0] * (area + 1)
    policy[0], policy[area - 1] = 0.9, 0.1  # 0 已被占，最后一个交叉点仍能落子
    ana = Analysis(
        WHITE,
        0.5,
        0,
        [0.0] * area,
        policy=policy,
        human_policy=policy,
        best_moves=[{"point": area - 1}],
    )
    engine.analyze = AsyncMock(return_value=ana)

    def pick():
        return asyncio.run(
            engine.pick_move([(BLACK, 0)], WHITE, rank, size=size, komi=6.5, style=style)
        )

    assert pick()[0] == area - 1
    if rank != "max":
        ana.human_policy = ana.policy = [1.0] * (362 if size != 19 else 82)
        with pytest.raises(EngineError) as exc:
            pick()
        expected = "engine.human_policy_missing" if style == "human" else "engine.policy_missing"
        assert exc.value.code == expected
