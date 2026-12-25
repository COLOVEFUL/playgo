"""复盘接管、推荐及跨对局异步分析的回归测试（不启动真实引擎）。"""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException, Response

from playgo import contracts as wire
from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.katago import Analysis, EngineError
from playgo.practice import PracticeBasis, PracticeReq
from playgo.review.jobs import ReviewReq
from playgo.review_cache import _line, _parse
from playgo.rules import BLACK, WHITE
from playgo.sgf import SgfGame


@pytest.fixture
def review_env(tmp_path, monkeypatch):
    sgf = SgfGame(
        size=9,
        komi=6.5,
        black_name="黑方",
        white_name="白方",
        moves=[(BLACK, 1), (WHITE, 0), (BLACK, 9), (WHITE, None)],
    )
    (tmp_path / "sample.sgf").write_text(sgf.to_sgf(), encoding="utf-8")
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    app_state = main.AppState()
    app_state.emit_state = Mock()
    monkeypatch.setattr(main, "state", app_state)
    return app_state


def _takeover(file: str, moves: int, point: int | None = None) -> main.TakeoverReq:
    version = hashlib.sha256((settings.RECORDS_DIR / file).read_bytes()).hexdigest()
    return main.TakeoverReq(file=file, moves=moves, point=point, record_version=version)


@pytest.mark.parametrize("moves", [0, 1, 3, 4])
def test_takeover_any_position_and_return_source(review_env, moves):
    snap = asyncio.run(main.review_takeover(_takeover("sample.sgf", moves)))
    assert snap["mode"] == "pvp"
    assert snap["status"] == "playing"
    assert snap["ai_color"] is None
    assert snap["size"] == 9
    assert snap["komi"] == 6.5
    assert snap["names"] == {"black": "黑方", "white": "白方"}
    assert snap["review_source"] == {
        "file": "sample.sgf",
        "moves": moves,
        "version": _takeover("sample.sgf", moves).record_version,
    }
    assert len(snap["moves"]) == moves
    assert snap["clocks"]["1"]["display"] == -1
    assert snap["clocks"]["2"]["display"] == -1
    if moves >= 3:
        assert snap["board"][0] == 0  # 前缀中的提子正确恢复
        assert snap["captures"]["black"] == 1
    game = review_env.game
    for point in (40, 41):  # 黑白双方均可手动行棋
        game.play(game.to_play, point)
    game.resign(game.to_play)
    with pytest.MonkeyPatch.context() as patch:
        save = Mock()
        patch.setattr("playgo.sessions.save_record", save)
        asyncio.run(main.finalize_game())
        save.assert_not_called()


@pytest.mark.parametrize(
    ("moves", "point", "color", "captured"),
    [(0, 0, BLACK, []), (1, 40, WHITE, []), (2, 9, BLACK, [0]), (4, 80, BLACK, [])],
)
def test_takeover_plays_clicked_move_once(review_env, moves, point, color, captured):
    req = _takeover("sample.sgf", moves, point)
    snap = asyncio.run(main.review_takeover(req))
    assert snap["review_source"] == {
        "file": req.file,
        "moves": moves,
        "version": req.record_version,
    }
    assert len(snap["moves"]) == moves + 1
    assert snap["last_move"] == point
    assert snap["board"][point] == color
    assert snap["moves"][-1]["captured"] == captured
    assert snap["to_play"] != color
    review_env.emit_state.assert_called_once()
    game = review_env.game
    assert game.undo() == 1
    assert len(game.moves) == moves
    assert game.to_play == color
    assert game.board.grid[point] == 0
    if captured:
        assert game.board.grid[0] == WHITE


@pytest.mark.parametrize(
    ("file", "moves", "point", "code"),
    [
        ("invalid.sgf", 2, None, "record.invalid_sgf"),
        ("sample.sgf", 1, 1, "move.occupied"),
        ("sample.sgf", 3, 0, "move.suicide"),
        ("sample.sgf", 0, 81, "move.out_of_bounds"),
        ("ko.sgf", 1, 10, "move.superko"),
    ],
)
def test_invalid_takeover_keeps_current_game_and_ai(
    review_env, tmp_path, *, file, moves, point, code
):
    current = GameSession(GameConfig())
    review_env.sessions.game = current
    ai_task = Mock()
    ai_task.done.return_value = False
    review_env.sessions.ai_task = ai_task
    invalid = SgfGame(moves=[(BLACK, 0), (WHITE, 0)])
    (tmp_path / "invalid.sgf").write_text(invalid.to_sgf(), encoding="utf-8")
    (tmp_path / "ko.sgf").write_bytes(b"(;SZ[9]AB[ab][ba][bc]AW[bb][db][ca][cc]PL[B];B[cb])")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.review_takeover(_takeover(file, moves, point)))
    assert exc.value.status_code == 400
    assert isinstance(exc.value.detail, dict)
    assert exc.value.detail["code"] == code
    assert review_env.game is current
    ai_task.cancel.assert_not_called()
    review_env.emit_state.assert_not_called()


@pytest.mark.parametrize(("moves", "point"), [(1, 40), (4, None)])
def test_takeover_passes_allow_play_until_manual_scoring(review_env, moves, point):
    async def scenario():
        await main.review_takeover(_takeover("sample.sgf", moves, point))
        game = review_env.game
        review_env.sessions.auto_scoring = AsyncMock()
        color = game.to_play
        for _ in range(2):
            await main.pass_move(main.GameAction())
            assert game.status == "playing"
        review_env.sessions.auto_scoring.assert_not_awaited()
        assert game.to_play == color
        assert [m.point for m in game.moves[-2:]] == [None, None]
        # 按钮接管的原谱末手也是停一手，应跨过它撤回第 3 手的提子。
        expected = 3 if point is not None else 4
        assert (await main.undo(main.GameAction())) == {"ok": True, "undid": expected}
        assert game.cfg.review_source == ("sample.sgf", moves)
        assert len(game.moves) == (1 if point is not None else 2)
        if point is None:
            assert game.board.grid[0] == WHITE
            assert game.board.captures[BLACK] == 0
        else:
            assert game.board.grid[point] == 0
        await main.pass_move(main.GameAction())
        mover = game.to_play
        await main.play_move(main.MoveReq(point=41))
        assert game.board.grid[41] == mover
        await main.request_score(main.GameAction())
        assert game.status == "scoring"
        review_env.sessions.auto_scoring.assert_awaited_once()

    asyncio.run(scenario())


@pytest.mark.parametrize("rewritten", [False, True])
def test_concurrent_replacements_use_one_job(review_env, tmp_path, rewritten):
    async def run():
        _, calls = setup_review_engine(review_env)
        file = "sample.sgf"
        await main.review.review_analyze(ReviewReq(file=file))
        await main.review.review_analyze(ReviewReq(file=file, action="pause"))
        assert not calls
        if rewritten:
            (tmp_path / file).write_bytes(b"(;SZ[9];B[aa];W[bb])")
        first, second = await asyncio.gather(
            *[
                main.review.review_analyze(ReviewReq(file=file, force=not rewritten))
                for _ in range(2)
            ]
        )
        assert first.get("already_running") is None
        assert second["already_running"]
        await review_env.reviews.active[file]["task"]
        assert len(calls) == (3 if rewritten else 5)
        events = [item.args[0]["type"] for item in review_env.broadcast.await_args_list]
        assert events.count("review_done") == 1

    asyncio.run(asyncio.wait_for(run(), 5))


def test_alias_controls_do_not_create_another_job(review_env):
    async def run():
        _, calls = setup_review_engine(review_env)
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await main.review.review_analyze(ReviewReq(file="./sample.sgf", action="pause"))
        result = await main.review.review_analyze(ReviewReq(file=".\\sample.sgf"))
        assert result["job"]["status"] == "paused"
        assert result["already_running"]
        assert list(review_env.reviews.active) == ["sample.sgf"]
        await main.review.review_analyze(ReviewReq(file="./sample.sgf", action="resume"))
        await review_env.reviews.active["sample.sgf"]["task"]
        assert len(calls) == 5

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize("invalid", ["ownership", "win", "best", "nan", "high", "low", "bool"])
def test_invalid_engine_position_never_replaces_good_cache(review_env, tmp_path, invalid):
    async def run():
        engine, _ = setup_review_engine(review_env)
        req = ReviewReq(file="sample.sgf", force=True)
        await main.review.review_analyze(req)
        await review_env.reviews.active[req.file]["task"]
        cache = tmp_path / "sample.analysis.json"
        before = cache.read_bytes()
        original = engine.analyze

        async def broken(moves, **kwargs):
            a = await original(moves, **kwargs)
            if len(moves) == 1:
                if invalid == "ownership":
                    a.ownership.pop()
                elif invalid in ("high", "low", "bool"):
                    a.ownership[0] = {"high": 1.0004, "low": -1.0003, "bool": True}[invalid]
                elif invalid == "win":
                    a.winrate_black = 1.2
                elif invalid == "best":
                    a.best_moves = [
                        {"order": 0, "point": 81, "winrate_black": 0.65, "score_lead_black": 1}
                    ]
                else:
                    a.score_lead_black = float("nan")
            return a

        engine.analyze = broken
        await main.review.review_analyze(req)
        job = review_env.reviews.active[req.file]
        await job["task"]
        assert job["status"] == "error"
        assert job["progress"] == 1
        assert review_env.broadcast.await_args.args[0]["error"]["code"] == "review.invalid_result"
        assert cache.read_bytes() == before
        assert len((tmp_path / "sample.analysis.partial.ndjson").read_bytes().splitlines()) == 2

    asyncio.run(run())


def test_review_pause_releases_queue_and_resumes_one_prefix(review_env, tmp_path):
    async def run():
        (tmp_path / "other.sgf").write_bytes(b"(;SZ[9];B[ee])")
        engine, calls = setup_review_engine(review_env)
        query = engine.analyze
        started, release = asyncio.Event(), asyncio.Event()

        async def block_first(moves, **kwargs):
            if not started.is_set():
                started.set()
                await release.wait()
            return await query(moves, **kwargs)

        engine.analyze = block_first
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await started.wait()
        other = await main.review.review_analyze(ReviewReq(file="other.sgf"))
        assert other["job"]["status"] == "queued"
        await main.review.review_analyze(ReviewReq(file="sample.sgf", action="current"))
        release.set()
        await review_env.reviews.active["other.sgf"]["task"]
        job = review_env.reviews.active["sample.sgf"]
        assert job["progress"] == 1
        assert job["status"] == "paused"
        assert len(calls) == 3
        assert not (tmp_path / "sample.analysis.json").exists()
        await main.review.review_analyze(ReviewReq(file="sample.sgf", action="resume"))
        await job["task"]
        assert len(calls) == 7
        assert job["progress"] == 5
        assert job["eta"] == 0
        assert all(options["priority"] < 0 for _, options in calls)

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize(
    "change", ["none", "damage", "model", "backend", "budget", "record", "rating"]
)
def test_review_restart_checks_prefix_metadata(review_env, tmp_path, monkeypatch, change):
    async def run():
        engine, _ = setup_review_engine(review_env)
        args = ReviewReq(file="sample.sgf")
        await main.review.review_analyze(args)
        await review_env.reviews.active[args.file]["task"]
        complete = tmp_path / "sample.analysis.json"
        before = complete.read_bytes()
        analyze = engine.analyze

        async def interrupt(moves, **kwargs):
            if len(moves) == 2:
                raise EngineError(code="engine.exited")
            return await analyze(moves, **kwargs)

        engine.analyze = interrupt
        await main.review.review_analyze(ReviewReq(file=args.file, force=True))
        await review_env.reviews.active[args.file]["task"]
        assert complete.read_bytes() == before
        partial = tmp_path / "sample.analysis.partial.ndjson"
        assert len(partial.read_bytes().splitlines()) == 3
        restarted = main.AppState()
        monkeypatch.setattr(main, "state", restarted)
        next_engine, calls = setup_review_engine(restarted)
        if change == "damage":
            partial.write_bytes(b"truncated")
        elif change == "model":
            next_engine.model = Path("other")
        elif change == "backend":
            next_engine.backend = "new"
        elif change == "budget":
            monkeypatch.setattr(settings, "review_visits", lambda **_: 300)
        elif change == "record":
            (tmp_path / args.file).write_bytes(b"(;SZ[9];B[aa];W[dd])")
        elif change == "rating":
            lines = partial.read_bytes().splitlines(keepends=True)
            partial.write_bytes(_line(_parse(lines[0]) | {"pick_version": 1}) + b"".join(lines[1:]))
        await main.review.review_analyze(args)
        await restarted.reviews.active[args.file]["task"]
        if change in {"damage", "rating"}:
            assert not calls
            assert complete.read_bytes() == before
        else:
            assert len(calls[0][0]) == (2 if change == "none" else 0)
            assert restarted.reviews.recent[args.file]["status"] == "done"

    asyncio.run(run())


async def _quick(path, moves, version=None):
    if version is None:
        version = hashlib.sha256(path.read_bytes()).hexdigest()
    return await main.review.review_hint(path.name, moves, version, Response())


def test_quick_hint_http_contract(review_env, tmp_path):
    engine, calls = setup_review_engine(review_env)
    path = tmp_path / "含 空格&加+.sgf"
    path.write_bytes(b"(;SZ[9]KM[0.5]AW[ba]PL[W];W[aa];B[])")
    version = hashlib.sha256(path.read_bytes()).hexdigest()
    endpoint = "/api/review/hint"
    schema = main.app.openapi()["paths"][endpoint]["get"]
    assert {p["name"] for p in schema["parameters"] if p["required"]} == {
        "file",
        "moves",
        "record_version",
    }

    async def query(**params):
        scope = {
            "type": "http",
            "scheme": "http",
            "method": "GET",
            "path": endpoint,
            "headers": [],
            "query_string": urlencode(params).encode(),
        }
        send = AsyncMock()
        await main.app(scope, AsyncMock(), send)
        start, response = (call.args[0] for call in send.await_args_list)
        return start["status"], dict(start["headers"]), json.loads(response["body"])

    async def scenario():
        valid = {"file": path.name, "moves": 2, "record_version": version}
        for field in valid:
            status, _, _ = await query(**{k: v for k, v in valid.items() if k != field})
            assert status == 422
        assert (await query(**(valid | {"moves": "abc"})))[0] == 422
        for change in (
            {"record_version": ""},
            {"record_version": "old"},
            {"moves": -1},
            {"moves": 3},
        ):
            status, _, body = await query(**(valid | change))
            assert status == 409
            assert body["detail"] == {"code": "record.stale", "args": {}}
        for file in ("../outside.sgf", "missing.sgf"):
            status, _, body = await query(**(valid | {"file": file}))
            assert status == 404
            assert body["detail"]["code"] == "record.not_found"
        (tmp_path / "broken.sgf").write_bytes(b"(;SZ[9]")
        status, _, body = await query(**(valid | {"file": "broken.sgf"}))
        assert status == 400
        assert body["detail"]["code"] == "record.invalid_sgf"
        review_env.engine.ensure_started.assert_not_awaited()
        assert calls == []

        status, headers, body = await query(**valid)
        assert status == 200
        assert headers[b"cache-control"] == b"no-store"
        assert body["record_version"] == version
        assert body["move_count"] == 2
        assert body["to_play"] == WHITE
        assert body["winrate_black"] == pytest.approx(0.62)
        assert body["score_lead_black"] == 2.0
        assert calls[0][0] == [(WHITE, 0), (BLACK, None)]
        assert calls[0][1]["initial_stones"] == ((WHITE, 1),)
        assert (await query(**(valid | {"file": "./" + path.name})))[2] == body
        assert len(calls) == 1
        assert review_env.engine.engine is engine

    asyncio.run(scenario())


def test_review_hint_same_path_replaced(review_env, tmp_path):
    path = tmp_path / "same.sgf"
    path.write_bytes(b"(;SZ[9];B[dd])")
    original = path.stat()
    engine, _ = setup_review_engine(review_env)

    async def estimate(moves, **kwargs):
        rate = {30: 0.71, 40: 0.42}[moves[0][1]]
        return Analysis(kwargs["to_move"], rate, 2.0, [0.0] * 81)

    engine.analyze = AsyncMock(side_effect=estimate)

    async def scenario():
        first = await _quick(path, 1)
        path.write_bytes(b"(;SZ[9];B[ee])")
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
        assert path.stat().st_mtime_ns == original.st_mtime_ns
        assert path.stat().st_size == original.st_size
        with pytest.raises(HTTPException) as stale:
            await _quick(path, 1, first["record_version"])
        assert stale.value.status_code == 409
        second = await _quick(path, 1)
        third = await _quick(path, 1)
        assert first["record_version"] != second["record_version"]
        assert [r["winrate_black"] for r in (first, second, third)] == [0.71, 0.42, 0.42]
        assert engine.analyze.await_count == 2

    asyncio.run(scenario())


@pytest.mark.parametrize("phase", ["startup", "analysis", "cache_hit"])
def test_quick_hint_late_replacement(review_env, tmp_path, phase):
    path = tmp_path / "sample.sgf"
    engine, calls = setup_review_engine(review_env)
    started, release = asyncio.Event(), asyncio.Event()

    async def scenario():
        if phase == "cache_hit":
            await _quick(path, 1)
        target = engine if phase == "analysis" else review_env.engine
        method = "analyze" if phase == "analysis" else "ensure_started"
        original = getattr(target, method)

        async def hold_first(*args, **kwargs):
            if not started.is_set():
                started.set()
                await release.wait()
            return await original(*args, **kwargs)

        setattr(target, method, hold_first)
        old = asyncio.create_task(_quick(path, 1))
        await asyncio.wait_for(started.wait(), 3)
        path.write_bytes(b"(;SZ[9];W[ee])")
        new = await _quick(path, 1)
        assert new["to_play"] == BLACK
        release.set()
        with pytest.raises(HTTPException) as stale:
            await old
        assert stale.value.status_code == 409
        assert stale.value.detail["code"] == "record.stale"
        assert (await _quick(path, 1)) == new
        assert sum(moves == [(WHITE, 40)] for moves, _ in calls) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ("deleted", 404, "record.not_found"),
        ("invalid", 400, "record.invalid_sgf"),
        ("engine", 503, "engine.exited"),
        ("budget", 503, "engine.exited"),
        ("shutdown", 503, "engine.exited"),
        ("cancel", None, None),
    ],
)
def test_quick_hint_does_not_publish_stale(review_env, tmp_path, change, status, code):
    path = tmp_path / "sample.sgf"
    content = path.read_bytes()
    engine, _ = setup_review_engine(review_env)
    started, release = asyncio.Event(), asyncio.Event()

    async def wait(*_args, **_kwargs):
        started.set()
        await release.wait()
        return Analysis(WHITE, 0.71, 2, [0.0] * 81)

    async def scenario():
        engine.analyze = wait
        old = asyncio.create_task(_quick(path, 1))
        await asyncio.wait_for(started.wait(), 3)
        if change == "deleted":
            path.unlink()
        elif change == "invalid":
            path.write_bytes(b"(")
        elif change == "engine":
            _, fresh = setup_review_engine(review_env)
            await _quick(path, 1)
        elif change == "budget":
            engine.is_gpu = True
        elif change == "shutdown":
            review_env.engine.begin_shutdown()
        else:
            old.cancel()
        release.set()
        if change == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await old
        else:
            with pytest.raises(HTTPException) as err:
                await old
            assert err.value.status_code == status
            assert err.value.detail["code"] == code
        if change == "shutdown":
            assert not review_env.quick_cache._entries
            return
        if change == "engine":
            assert (await _quick(path, 1))["winrate_black"] == pytest.approx(0.61)
            assert len(fresh) == 1
            return
        path.write_bytes(content)
        engine.is_gpu = False
        engine.analyze = AsyncMock(return_value=Analysis(WHITE, 0.42, 2, [0.0] * 81))
        assert (await _quick(path, 1))["winrate_black"] == 0.42
        engine.analyze.assert_awaited_once()

    asyncio.run(scenario())


def test_quick_hint_retry_and_partition(review_env, tmp_path):
    path = tmp_path / "sample.sgf"
    engine, _ = setup_review_engine(review_env)
    review_env.engine.restart = AsyncMock()
    engine.analyze = AsyncMock(side_effect=EngineError(code="engine.analyze_timeout"))

    async def scenario():
        with pytest.raises(HTTPException) as error:
            await _quick(path, 1)
        assert error.value.status_code == 503
        assert error.value.detail["code"] == "engine.analyze_timeout"
        assert engine.analyze.await_count == 2
        review_env.engine.restart.assert_awaited_once_with(failed=engine)
        engine.analyze = AsyncMock(return_value=Analysis(WHITE, 0.5, 0, [0.0] * 81))
        await _quick(path, 1)
        engine.is_gpu = True
        await _quick(path, 1)
        assert [call.kwargs["max_visits"] for call in engine.analyze.await_args_list] == [80, 200]
        _, calls = setup_review_engine(review_env, gpu=True)
        assert (await _quick(path, 1))["winrate_black"] == pytest.approx(0.61)
        assert len(calls) == 1

    asyncio.run(scenario())


def test_quick_hint_cache_lru(review_env, tmp_path):
    _, calls = setup_review_engine(review_env)
    path = tmp_path / "passes.sgf"
    path.write_bytes(b"(;SZ[9]" + b";B[];W[]" * 32 + b")")

    async def scenario():
        for n in range(64):
            await _quick(path, n)
        await _quick(path, 0)
        await _quick(path, 64)
        await _quick(path, 0)
        assert len(calls) == 65
        await _quick(path, 1)
        assert len(calls) == 66

    asyncio.run(scenario())


def test_review_hint_uses_prefix_size_komi_and_cache(review_env, tmp_path):
    ana = Analysis(
        WHITE,
        0.7,
        2.0,
        [0.0] * 81,
        [
            {"point": 40 + i, "winrate_black": 0.7, "score_lead_black": 2.0, "order": i}
            for i in range(7)
        ],
    )
    setup_review_engine(review_env)
    review_env.engine.analyze = AsyncMock(return_value=ana)
    first = asyncio.run(_quick(tmp_path / "sample.sgf", 3))
    second = asyncio.run(_quick(tmp_path / "sample.sgf", 3))
    assert first == second
    assert first["to_play"] == WHITE
    assert first["move_count"] == 3
    assert first["moves"][0]["winrate_black"] == 0.7  # DTO 保持黑方视角
    assert [move["point"] for move in first["moves"]] == [40, 41, 42, 43, 44]
    review_env.engine.analyze.assert_awaited_once_with(
        [(BLACK, 1), (WHITE, 0), (BLACK, 9)],
        to_move=WHITE,
        max_visits=settings.HINT_VISITS_CPU,
        size=9,
        komi=6.5,
        initial_stones=(),
    )


@pytest.mark.parametrize("territory", [False, True])
@pytest.mark.parametrize("change", ["move", "takeover", "engine"])
def test_inflight_analysis_keeps_original_position_and_does_not_cache(
    review_env,
    territory,
    change,
):
    async def scenario():
        original = GameSession(GameConfig(size=9, komi=6.5))
        review_env.sessions.game = original
        started, release = asyncio.Event(), asyncio.Event()

        async def analyze(moves, **kwargs):
            assert moves == []
            assert kwargs["size"] == 9
            assert kwargs["komi"] == 6.5
            started.set()
            await release.wait()
            return Analysis(BLACK, 0.7, 2.0, [0.0] * 81)

        review_env.engine.engine = SimpleNamespace(is_gpu=False, ready=True)
        review_env.engine.ensure_started = AsyncMock(return_value=review_env.engine.engine)
        review_env.engine.analyze = analyze
        endpoint = main.territory if territory else main.hint
        task = asyncio.create_task(endpoint())
        await started.wait()
        if change == "takeover":
            review_env.sessions.game = GameSession(GameConfig(size=13, komi=0.5))
        elif change == "engine":
            review_env.engine.engine = SimpleNamespace(is_gpu=False, ready=True)
        else:
            original.play(BLACK, 40)
        release.set()
        with pytest.raises(HTTPException) as stale:
            await task
        assert stale.value.status_code == 409
        assert review_env._hint_cache is None
        assert review_env._terr_cache is None

    asyncio.run(scenario())


def test_repeated_takeovers_have_different_game_ids():
    assert GameSession(GameConfig()).id != GameSession(GameConfig()).id


def setup_review_engine(app_state, *, gpu=False):
    calls = []

    async def analyze(moves, **kwargs):
        calls.append((list(moves), kwargs))
        return Analysis(
            kwargs["to_move"], 0.6 + len(moves) * 0.01, 2.0, [0.0] * kwargs["size"] ** 2
        )

    engine = Mock(
        instance_id="review",
        is_gpu=gpu,
        model=Path("gpu-model" if gpu else "cpu-model"),
        backend="opencl" if gpu else "eigen",
        analyze=analyze,
    )
    app_state.engine.engine = engine
    app_state.engine.ensure_started = AsyncMock(return_value=engine)
    app_state.broadcast = AsyncMock()
    return engine, calls


@pytest.mark.parametrize(("moves", "point"), [(1, None), (0, 9)])
def test_setup_review_hints_takeover_capture_and_undo(review_env, tmp_path, moves, point):
    # 白方先行，白落 ab 提走左上角黑子；接管后悔棋应回到摆好的局面。
    (tmp_path / "setup.sgf").write_bytes(b"(;SZ[9]KM[0.5]AB[aa]AW[ba]PL[W];W[ab])")
    stones = ((BLACK, 0), (WHITE, 1))

    async def check_white_to_play(response):
        lines = [line async for line in response.body_iterator]
        assert len(lines) == 1
        assert isinstance(lines[0], str)
        assert json.loads(lines[0])["to_play"] == WHITE

    async def scenario():
        engine, calls = setup_review_engine(review_env)
        review_env.engine.analyze = engine.analyze
        detail = await main.record_detail("setup.sgf")
        assert detail["takeover_with_move"] is True
        assert detail["initial_player"] == WHITE
        assert detail["initial_stones"] == [{"color": c, "point": p} for c, p in stones]
        await main.review.review_analyze(ReviewReq(file="setup.sgf"))
        await review_env.reviews.active["setup.sgf"]["task"]
        assert [hist for hist, _ in calls] == [[], [(WHITE, 9)]]
        assert [opts["to_move"] for _, opts in calls] == [WHITE, BLACK]
        assert (await _quick(tmp_path / "setup.sgf", 0))["to_play"] == WHITE
        await check_white_to_play(
            await main.review.review_hint_stream("setup.sgf", 0, detail["record_version"])
        )
        req = _takeover("setup.sgf", moves, point)
        snap = await main.review_takeover(req)
        assert snap["review_source"] == {
            "file": req.file,
            "moves": moves,
            "version": req.record_version,
        }
        assert snap["board"][:2] == [0, WHITE]
        assert snap["captures"]["white"] == 1
        assert snap["to_play"] == BLACK
        assert review_env.game.undo() == 1
        game = review_env.game
        assert game.to_play == WHITE
        assert game.board.grid[:2] == bytes([BLACK, WHITE])
        assert game.board.move_count == 0
        assert game.board.captures[WHITE] == 0
        assert (bytes(game.board.grid), WHITE) in game.board._pos_keys
        await main.territory()
        hint = await main.hint()
        assert hint is not None
        assert hint["to_play"] == WHITE
        await check_white_to_play(await main.hint_stream())
        assert len(calls) == 7
        assert all(opts["initial_stones"] == stones for _, opts in calls)

    asyncio.run(scenario())


def test_practice_estimate_isolated_and_versioned(review_env, tmp_path):
    async def run():
        engine, calls = setup_review_engine(review_env)
        game = review_env.sessions.game = GameSession(GameConfig())
        raw = (tmp_path / "sample.sgf").read_bytes()
        detail = await main.record_detail("sample.sgf")
        file = detail["file"]
        req = PracticeReq(
            basis=PracticeBasis(point=None, before=(0.2, -5), best=(0.6, 1.5), after=(0.2, -5)),
            file=file,
            record_version=detail["record_version"],
            n=3,
            point=0,
            visits=160,
            model=engine.model.name,
            backend=engine.backend,
        )
        positions = [
            {
                "n": i,
                "best": {"point": None, "winrate_black": 0.6, "score_lead_black": 1.5},
                "winrate_black": 0.2,
                "score_lead_black": -5,
            }
            for i in range(5)
        ]
        data = {
            "record_version": req.record_version,
            "visits": req.visits,
            "model": req.model,
            "backend": req.backend,
            "positions": positions,
            "pick_version": 2,
            "perspective": "black",
        }
        review_env.reviews.active[file] = {"analysis": data}
        with pytest.raises(HTTPException, match="occupied"):
            await main.review.practice(req)
        req.point = None
        assert (await main.review.practice(req))["estimate"]["winrate_black"] == 0.6
        req.point = 9
        assert (await main.review.practice(req))["move"]["captured"] == [0]
        assert not calls
        req.point = 15
        a, b = await asyncio.gather(
            main.review.practice(req),
            main.review.practice(req.model_copy(update={"file": "./" + req.file})),
        )
        assert a == b
        assert len(calls) == 1
        assert a["estimate"]["score_lead_black"] == 2
        assert calls[-1][0] == [(BLACK, 1), (WHITE, 0), (BLACK, 15)]
        assert calls[-1][1]["max_visits"] == 160
        # 打开的旧题即使遇到同一原谱、模型和预算，也不能沿用新的答案或估值。
        req.line = "top"
        req.point = None
        positions[2]["best"]["point"] = 15
        with pytest.raises(HTTPException, match="unavailable"):
            await main.review.practice(req)
        req.line = None
        positions[2]["best"]["point"] = None
        positions[3]["winrate_black"] = 0.23
        with pytest.raises(HTTPException, match="unavailable"):
            await main.review.practice(req)
        positions[3]["winrate_black"] = 0.2
        del positions[2]["best"]["point"]
        with pytest.raises(HTTPException, match="unavailable"):
            await main.review.practice(req)
        positions[2]["best"]["point"] = None
        req.point = 15
        review_env.engine.engine = None
        assert (await main.review.practice(req))["estimate"] is None
        req.record_version = "different"
        with pytest.raises(HTTPException, match="stale"):
            await main.review.practice(req)
        assert review_env.game is game
        assert not game.moves
        assert (tmp_path / "sample.sgf").read_bytes() == raw

    asyncio.run(run())


def test_fox_review_does_not_reuse_old_komi(review_env, tmp_path):
    (tmp_path / "fox.sgf").write_bytes(b"(;AP[foxwq]KM[375];B[aa])")
    cache = tmp_path / "fox.analysis.json"
    cache.write_text('{"perspective":"black","positions":[]}', encoding="utf-8")

    async def scenario():
        _engine, calls = setup_review_engine(review_env)
        assert (await main.record_detail("fox.sgf"))["analysis"] is None
        for _ in range(2):
            await main.review.review_analyze(ReviewReq(file="fox.sgf"))
            await review_env.reviews.active["fox.sgf"]["task"]
        assert [opts["komi"] for _, opts in calls] == [7.5, 7.5]
        data = (await main.record_detail("fox.sgf"))["analysis"]
        assert data["opening"] == {"komi": 7.5, "player": BLACK, "stones": []}

    asyncio.run(scenario())


@pytest.mark.parametrize("gpu", [False, True])
def test_review_budget_prefixes_and_progressive_curve(review_env, tmp_path, gpu):
    async def scenario():
        _engine, calls = setup_review_engine(review_env, gpu=gpu)
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await review_env.reviews.active["sample.sgf"]["task"]
        budget = settings.DIFFICULTY_PRESETS["max"]["visits" if gpu else "cpu_visits"]
        assert len(calls) == 5
        for n, (hist, kwargs) in enumerate(calls):
            assert hist == [(BLACK, 1), (WHITE, 0), (BLACK, 9), (WHITE, None)][:n]
            assert kwargs == {
                "to_move": WHITE if n % 2 else BLACK,
                "max_visits": budget,
                "priority": -100,
                "strict_review": True,
                "size": 9,
                "komi": 6.5,
                "initial_stones": (),
            }
        events = [call.args[0] for call in review_env.broadcast.await_args_list]
        assert events[0]["type"] == "review_status"
        assert events[0]["job"]["progress"] == 0
        assert [e["job"]["seq"] for e in events] == list(range(1, len(events) + 1))
        assert [event["position"]["n"] for event in events[1:-1]] == list(range(5))
        assert [event["job"]["progress"] for event in events[1:-1]] == [1, 2, 3, 4, 5]
        assert all(event["job"]["visits"] == budget for event in events[1:-1])
        assert events[-1]["type"] == "review_done"
        data = json.loads((tmp_path / "sample.analysis.json").read_text(encoding="utf-8"))
        assert data["visits"] == budget
        assert data["perspective"] == "black"
        assert data["positions"][1]["winrate_black"] == 0.61  # 轮白走也不翻转
        assert review_env.reviews.recent["sample.sgf"]["progress"] == 5
        assert (await main.record_detail("sample.sgf"))["analysis"] == data

    asyncio.run(scenario())


def test_review_keeps_top_pick_pair_in_live_progress_and_saved_analysis(review_env):
    async def scenario():
        engine, _calls = setup_review_engine(review_env)
        pick = {"point": 0, "winrate_black": 0.999, "score_lead_black": 19.5}
        passing = {"point": None, "winrate_black": 0.001, "score_lead_black": -20.5}

        async def analyze(moves, **kwargs):
            return Analysis(
                kwargs["to_move"],
                0.7,
                2,
                [0.0] * 81,
                best_moves=[{**pick, "order": 1 if moves else 0}],
                top_is_pass=len(moves) == 1,
                pass_winrate_black=0.001,
                pass_score_lead_black=-20.5,
            )

        engine.analyze = analyze
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await review_env.reviews.active["sample.sgf"]["task"]
        events = [call.args[0] for call in review_env.broadcast.await_args_list]
        data = (await main.record_detail("sample.sgf"))["analysis"]
        assert data["pick_version"] == 2
        assert [event["position"] for event in events[1:-1]] == data["positions"]
        assert [pos["best"] for pos in data["positions"]] == [pick, passing, None, None, None]

    asyncio.run(scenario())


@pytest.mark.parametrize("change", [None, "force", "budget", "model", "record", "legacy", "pick"])
def test_review_reuses_sufficient_cache_and_upgrades_old_results(review_env, tmp_path, change):
    async def run(force=False):
        await main.review.review_analyze(ReviewReq(file="sample.sgf", force=force))
        await review_env.reviews.active["sample.sgf"]["task"]

    async def scenario():
        _engine, calls = setup_review_engine(review_env)
        await run()
        path = tmp_path / "sample.analysis.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        if change == "budget":
            data["visits"] = 64
        elif change == "model":
            data["model"] = "old-model"
        elif change == "record":
            data["record_mtime_ns"] -= 1
        elif change == "legacy":
            del data["model"]
        elif change == "pick":
            del data["pick_version"]
        path.write_text(json.dumps(data), encoding="utf-8")
        await run(force=change == "force")
        assert len(calls) == (5 if change is None else 10)

    asyncio.run(scenario())


def test_review_duplicate_request_restores_progress_without_duplicate_search(review_env):
    async def scenario():
        engine, calls = setup_review_engine(review_env)
        original = engine.analyze
        started, release = asyncio.Event(), asyncio.Event()

        async def analyze(moves, **kwargs):
            if moves:
                started.set()
                await release.wait()
            return await original(moves, **kwargs)

        engine.analyze = analyze
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await started.wait()
        response = await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        assert response["already_running"]
        assert response["job"]["progress"] == 1
        assert len(response["job"]["analysis"]["positions"]) == 1
        release.set()
        await review_env.reviews.active["sample.sgf"]["task"]
        assert len(calls) == 5

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["switch", "error"])
def test_review_interruption_keeps_previous_saved_curve(review_env, tmp_path, failure):
    async def scenario():
        engine, _calls = setup_review_engine(review_env)
        await main.review.review_analyze(ReviewReq(file="sample.sgf"))
        await review_env.reviews.active["sample.sgf"]["task"]
        saved = (tmp_path / "sample.analysis.json").read_bytes()

        async def analyze(*args, **kwargs):
            if failure == "error":
                raise EngineError(code="engine.exited")
            review_env.engine.engine = object()
            return Analysis(BLACK, 0.2, -2.0, [0.0] * 81)

        engine.analyze = analyze
        await main.review.review_analyze(ReviewReq(file="sample.sgf", force=True))
        await review_env.reviews.active["sample.sgf"]["task"]
        assert (tmp_path / "sample.analysis.json").read_bytes() == saved
        assert review_env.broadcast.await_args.args[0]["type"] == "review_error"
        assert "sample.sgf" not in review_env.reviews.active

    asyncio.run(scenario())


def test_transport_samples_and_job_lifetime(review_env, tmp_path):
    from playgo.variations import variation_stream  # noqa: PLC0415

    async def run():
        engine, calls = setup_review_engine(review_env)
        path = tmp_path / "tiny.sgf"
        path.write_bytes(b"(;SZ[3];B[aa];W[])")
        version = hashlib.sha256(path.read_bytes()).hexdigest()
        service = review_env.reviews
        req = ReviewReq(file=path.name, record_version=version)
        idle = await service.submit(req.model_copy(update={"action": "pause"}))
        assert idle == await service.get(path.name, version)
        assert not calls
        assert not service.controls
        assert not service.active
        quick = await _quick(path, 2)
        wire.ReviewQuickHint.model_validate(quick)
        first = await service.submit(req)
        assert first == await service.get(path.name, version)
        task = service.active[path.name]["task"]
        await task
        events = [a.args[0] for a in review_env.broadcast.await_args_list]
        assert not service.active
        assert not service.controls
        last = await service.get(path.name, version)
        assert last["job"] == events[-1]["job"]
        assert len(calls) == 4
        again = await service.submit(req.model_copy(update={"force": True}))
        assert again["job"]["job_id"] != first["job"]["job_id"]
        engine.analyze = AsyncMock(side_effect=EngineError(code="engine.exited"))
        await service.active[path.name]["task"]
        failure = review_env.broadcast.await_args.args[0]
        assert failure["type"] == "review_error"
        assert not service.active
        assert not service.controls
        for event in [*events, failure]:
            wire.review_event.validate_python(event)
            event["job"]["job_id"] = "two" if event is failure else "one"
        lines = [
            json.loads(line)
            async for line in variation_stream(
                review_env.engine,
                [],
                [0, None],
                limit=1,
                size=3,
                komi=7.5,
                initial_stones=(),
                initial_player=1,
            )
        ]
        wire.VariationFrame.model_validate(lines[0])
        assert [m["point"] for m in lines[0]["moves"]] == [0, None]
        return {
            "idle": idle,
            "quick": quick,
            "events": events,
            "failure": failure,
            "variation": lines[0],
        }

    sample = asyncio.run(run())
    fixture = Path(__file__).parents[2] / "contracts/examples.json"
    assert sample == json.loads(fixture.read_text("utf-8"))


def test_practice_media_types_and_frame_validation():
    from pydantic import ValidationError  # noqa: PLC0415

    routes = main.app.openapi()["paths"]
    for path, method in (
        ("/api/game/hint/stream", "get"),
        ("/api/review/hint/stream", "get"),
        ("/api/hint/variation", "post"),
    ):
        assert set(routes[path][method]["responses"]["200"]["content"]) == {"application/x-ndjson"}
    content = routes["/api/review/practice"]["post"]["responses"]["200"]["content"]
    assert set(content) == {"application/json", "application/x-ndjson"}
    with pytest.raises(ValidationError):
        wire.ReviewPosition.model_validate(
            {
                "n": 0,
                "winrate_black": float("nan"),
                "score_lead_black": 0.0,
                "best": None,
                "ownership": [],
            }
        )
    with pytest.raises(ValidationError):
        wire.VariationFrame.model_validate({"done": True, "moves": [{"color": 1, "captured": []}]})


def test_recompute_notifies_before_engine_and_drops_paused_prefix(review_env, tmp_path):
    async def run():
        engine, _ = setup_review_engine(review_env)
        service = review_env.reviews
        req = ReviewReq(file="sample.sgf")
        entered = asyncio.Event()
        analyze = engine.analyze

        async def blocked(moves, **kw):
            if len(moves) == 2:
                entered.set()
                await asyncio.Event().wait()
            return await analyze(moves, **kw)

        engine.analyze = blocked
        old = await service.submit(req)
        await entered.wait()
        paused = await service.submit(req.model_copy(update={"action": "pause"}))
        assert len(paused["job"]["analysis"]["positions"]) == 2
        wait = asyncio.Event()

        async def startup():
            wait.set()
            await asyncio.Event().wait()

        review_env.engine.ensure_started = AsyncMock(side_effect=startup)
        new = await service.submit(req.model_copy(update={"force": True}))
        await wait.wait()
        event = review_env.broadcast.await_args.args[0]
        assert event["type"] == "review_status"
        assert event["job"]["job_id"] == new["job"]["job_id"]
        assert event["job"]["job_id"] != old["job"]["job_id"]
        assert event["job"]["progress"] == 0
        assert "analysis" not in event["job"]
        assert not (tmp_path / "sample.analysis.json").exists()
        assert (await service.get(req.file, new["job"]["record_version"]))["job"] == event["job"]
        task = service.active[req.file]["task"]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert not service.active

    asyncio.run(asyncio.wait_for(run(), 5))


def test_nested_cache_reports_only_confirmed_filename(review_env, tmp_path):
    async def run():
        _, calls = setup_review_engine(review_env)
        key = "imported/probe.sgf"
        path = tmp_path / key
        path.parent.mkdir()
        path.write_bytes(b"(;SZ[9];B[aa];W[])")
        req = ReviewReq(file=key)
        await review_env.reviews.submit(req)
        await review_env.reviews.active[key]["task"]
        cache = path.with_suffix(".analysis.json")
        data = json.loads(cache.read_bytes())
        stored = json.dumps(data | {"file": r"imported\probe.sgf"}).encode()
        cache.write_bytes(stored)
        detail = await main.record_detail(r"imported\probe.sgf")
        assert detail["analysis"]["file"] == key
        assert detail["file"] == key
        await review_env.reviews.submit(req)
        await review_env.reviews.active[key]["task"]
        assert len(calls) == 3
        assert cache.read_bytes() == stored
        for mismatch in ({"file": r"other\probe.sgf"}, {"record_version": "old"}, {"file": None}):
            cache.write_bytes(json.dumps(data | mismatch).encode())
            assert (await main.record_detail(key))["analysis"] is None

    asyncio.run(run())


def test_stream_version_shared_alias_and_replacement(review_env, tmp_path):
    async def run():
        engine, calls = setup_review_engine(review_env)
        file = tmp_path / "same.sgf"
        a, b = b"(;SZ[9];B[aa])", b"(;SZ[9];B[bb])"
        file.write_bytes(a)
        stamp = file.stat().st_mtime_ns
        v = hashlib.sha256(a).hexdigest()
        stream = main.review.review_hint_stream

        async def reports(name, version):
            return [
                json.loads(line) async for line in (await stream(name, 1, version)).body_iterator
            ]

        first = await reports(file.name, v)
        assert first == await reports("./same.sgf", v)
        assert first[0]["record_version"] == v
        assert len(calls) == 1
        for n in (-1, 2):
            with pytest.raises(HTTPException) as exc:
                await stream(file.name, n, v)
            assert exc.value.status_code == 409
        pending = await stream(file.name, 1, v)
        file.write_bytes(b)
        os.utime(file, ns=(stamp, stamp))
        result = [json.loads(line) async for line in pending.body_iterator]
        assert result[0]["error"]["code"] == "record.stale"
        with pytest.raises(HTTPException) as exc:
            await stream(file.name, 1, v)
        assert exc.value.status_code == 409
        assert len(calls) == 1
        before = engine.analyze

        async def mutate(moves, **kw):
            report = await before(moves, **kw)
            file.write_bytes(a)
            os.utime(file, ns=(stamp, stamp))
            return report

        engine.analyze = mutate
        vb = hashlib.sha256(b).hexdigest()
        assert (await reports(file.name, vb))[0]["error"]["code"] == "record.stale"
        assert len(review_env.hints.cache) == 1
        file.write_bytes(b)
        engine.analyze = before
        assert (await reports(file.name, vb))[0]["record_version"] == vb
        assert calls[-1][0] == [(BLACK, 10)]
        assert len(calls) == 3

    asyncio.run(run())


def test_job_checks_content_before_publishing_each_position(review_env, tmp_path):
    async def run():
        engine, _ = setup_review_engine(review_env)
        f = tmp_path / "race.sgf"
        f.write_bytes(b"(;SZ[9];B[aa])")
        stamp = f.stat().st_mtime_ns
        before = engine.analyze

        async def mutate(moves, **kw):
            f.write_bytes(b"(;SZ[9];B[bb])")
            os.utime(f, ns=(stamp, stamp))
            return await before(moves, **kw)

        engine.analyze = mutate
        await review_env.reviews.submit(ReviewReq(file=f.name))
        await review_env.reviews.active[f.name]["task"]
        assert [e.args[0]["type"] for e in review_env.broadcast.await_args_list] == [
            "review_status",
            "review_error",
        ]
        assert not f.with_suffix(".analysis.partial.ndjson").exists()

    asyncio.run(run())


def test_two_review_tabs_share_only_matching_requests(review_env, tmp_path):
    async def run():
        setup_review_engine(review_env)
        gate = asyncio.Event()

        async def analyze(moves, **kw):
            await gate.wait()
            return Analysis(kw["to_move"], 0.34, 0, [0.0] * 81)

        review_env.engine.analyze = AsyncMock(side_effect=analyze)
        path = tmp_path / "sample.sgf"
        joined = asyncio.Event()
        get = review_env.queries.get

        async def observe(*args):
            if sum(w.owners for w in review_env.queries.active.values()) == 2:
                joined.set()
            return await get(*args)

        review_env.queries.get = observe
        one, two, three = (asyncio.create_task(_quick(path, n)) for n in (1, 1, 2))
        await joined.wait()
        assert len(review_env.queries.active) == 2
        one.cancel()
        with pytest.raises(asyncio.CancelledError):
            await one
        gate.set()
        assert (await two)["move_count"] == 1
        assert (await three)["move_count"] == 2
        assert review_env.engine.analyze.await_count == 2
        assert not review_env.queries.active

    asyncio.run(asyncio.wait_for(run(), 5))
