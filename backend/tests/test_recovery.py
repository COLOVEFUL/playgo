"""对局恢复只写临时目录，时间推进不依赖真实等待。"""

import asyncio
import json
import time
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.katago import Analysis
from playgo.recovery import Checkpoint, RecoveryStore
from playgo.rules import BLACK, WHITE, IllegalMove


def test_rebuild_opening_capture_ko_clocks_and_undo(tmp_path):
    # 白提 (1,1)，立即回提会重现含先手的初始局面。
    stones = tuple((BLACK, p) for p in [10, 2, 12, 20]) + tuple((WHITE, p) for p in [1, 9, 19])
    game = GameSession(GameConfig(size=9, komi=0.5, initial_stones=stones, initial_player=WHITE))
    game.play(WHITE, 11)
    clock = game.clocks[BLACK]
    clock.main, clock.in_byo, clock.byo_left, clock.periods_left = 0, True, 10, 2
    game._turn_started = time.monotonic() - 2
    store = RecoveryStore()
    store.load(tmp_path)
    store.write(game)
    copy = RecoveryStore()
    copy.load(tmp_path)
    assert copy.recovered
    restored = copy.paused.restore()
    assert restored.cfg == game.cfg
    assert restored.moves == game.moves
    assert restored.id == game.id
    assert restored.board.captures == game.board.captures
    assert restored.board.grid == game.board.grid
    assert restored.clocks[BLACK].periods_left == 2
    assert 7.8 < restored.clock_view()["1"]["display"] <= 8
    with pytest.raises(IllegalMove, match="打劫"):
        restored.board.play(BLACK, 10)
    assert restored.undo() == 1
    assert restored.board.grid == game.cfg.new_board().grid


def test_atomic_save_failure_preserves_previous_snapshot(tmp_path, monkeypatch):
    game = GameSession(GameConfig(size=9))
    store = RecoveryStore()
    store.load(tmp_path)
    store.write(game)
    original = store.path.read_bytes()
    game.play(BLACK, 0)
    monkeypatch.setattr("playgo.recovery.os.fsync", fail_write)
    with pytest.raises(OSError, match="disk full"):
        store.write(game)
    assert store.path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("failure", ["truncated", "version", "occupied", "turn", "setup"])
def test_corrupted_resume_preserved(tmp_path, failure):
    game = GameSession(GameConfig(size=9))
    game.play(BLACK, 0)
    data = Checkpoint.capture(game).model_dump(mode="json")
    if failure == "version":
        data["version"] = 77
    if failure == "occupied":
        data["moves"].append([WHITE, 0, 12])
        data["turn"] = BLACK
    if failure == "turn":
        data["turn"] = BLACK
    if failure == "setup":
        data["cfg"]["initial_stones"] = [[BLACK, -1]]
    raw = "{" if failure == "truncated" else json.dumps(data)
    (tmp_path / ".unfinished.json").write_text(raw, encoding="utf-8")
    store = RecoveryStore()
    store.load(tmp_path)
    assert store.error == "recovery.invalid"
    assert store.paused is None
    assert store.path.read_text(encoding="utf-8") == raw
    store.write(game)
    assert next(tmp_path.glob("*.bad")).read_text(encoding="utf-8") == raw


@pytest.mark.parametrize(
    "key",
    ["size", "mode", "human_color", "komi", "time", "period", "version", "move", "free", "clock"],
)
def test_partial_config_or_impossible_clock_is_preserved(tmp_path, key):
    game = GameSession(GameConfig(size=9, mode="ai", human_color=WHITE))
    game.play(BLACK, 10)
    data = Checkpoint.capture(game).model_dump(mode="json")
    if key == "version":
        data["version"] = True
    elif key == "period":
        del data["cfg"]["time"]["byo_periods"]
    elif key == "move":
        data["moves"][0][2] = -50000
    elif key == "free":
        data["cfg"]["time"]["main_seconds"] = 0
    elif key == "clock":
        data["clocks"][0]["periods"] = 1
    else:
        del data["cfg"][key]
    path = tmp_path / ".unfinished.json"
    raw = json.dumps(data).encode()
    path.write_bytes(raw)
    store = RecoveryStore()
    store.load(tmp_path)
    assert store.paused is None
    assert store.error == "recovery.invalid"
    assert path.read_bytes() == raw


@pytest.mark.parametrize(("elapsed", "periods"), [(300.4, 3), (330.4, 2), (360.4, 1)])
@pytest.mark.parametrize("tick", ["none", "main", "byo"])
def test_snapshot_projects_elapsed_across_periods(tmp_path, elapsed, periods, tick):
    game = GameSession(GameConfig(size=9, time=settings.TimeSettings.presets()["blitz"]))
    if tick == "byo":
        game._turn_started -= 300
        assert game.tick()
        elapsed -= 300
    game._turn_started -= elapsed
    if tick != "none":
        game.tick()
    store = RecoveryStore()
    store.load(tmp_path)
    saved = store.write(game)
    assert game.clocks[BLACK].in_byo == (tick != "none")
    assert saved.version == 1
    store = RecoveryStore()
    store.load(tmp_path)
    restored = store.paused.restore()
    clock = restored.clocks[BLACK]
    assert clock.in_byo
    assert clock.main == 0
    assert clock.byo_left == pytest.approx(29.6, abs=0.15)
    assert clock.periods_left == periods
    restored.play(BLACK, 10)
    restored.pass_move(WHITE)
    assert restored.clocks[BLACK].byo_left == 30
    assert restored.clocks[BLACK].periods_left == periods


@pytest.mark.parametrize("operation", ["tick", "play", "pass"])
def test_final_period_cannot_be_extended_by_delayed_tick(operation):
    game = GameSession(GameConfig(time=settings.TimeSettings.presets()["blitz"]))
    game._turn_started -= 390.4
    if operation == "tick":
        assert game.tick()
    elif operation == "play":
        with pytest.raises(IllegalMove, match="超时"):
            game.play(BLACK, 0)
    else:
        with pytest.raises(IllegalMove, match="超时"):
            game.pass_move(BLACK)
    assert game.status == "ended"
    assert game.result["reason"] == "timeout"
    assert game.moves == []


def test_illegal_move_does_not_restore_full_byo():
    game = GameSession(GameConfig(time=settings.TimeSettings.presets()["blitz"]))
    game.play(BLACK, 10)
    game.pass_move(WHITE)
    game._turn_started -= 322
    with pytest.raises(IllegalMove):
        game.play(BLACK, 10)
    restored = Checkpoint.capture(game).restore()
    assert restored.clocks[BLACK].byo_left == pytest.approx(8, abs=0.2)


def fail_write(_fd):
    msg = "disk full"
    raise OSError(msg)


@pytest.fixture
def app_state(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    (tmp_path / "test.sgf").write_text("(;SZ[9]KM[0.5];B[dd];W[ee])", encoding="utf-8")
    app = main.AppState()
    app.recovery.load(tmp_path)
    app.broadcast = AsyncMock()
    monkeypatch.setattr(main, "state", app)
    return app


def test_timeout_before_scoring_is_saved_as_timeout(app_state):
    async def run():
        await main.new_game(main.NewGameReq(time_preset="blitz"))
        app_state.game._turn_started -= 390.4
        with pytest.raises(HTTPException, match="ended_by_timeout"):
            await main.request_score(main.GameAction(revision=app_state.revision))
        assert app_state.game.result["reason"] == "timeout"
        assert not app_state.recovery.path.exists()
        assert len(list(settings.RECORDS_DIR.glob("*/*-W+T.sgf"))) == 1

    asyncio.run(run())


def test_protect_unguarded_stale_and_duplicate_replacements(app_state):
    async def run():
        await main.new_game(main.NewGameReq())
        game = app_state.game
        first = app_state.revision
        await main.play_move(main.MoveReq(point=0, revision=first))
        # 同手数重下也不能继续使用旧版本。
        old = app_state.revision
        await main.undo(main.GameAction())
        await main.play_move(main.MoveReq(point=1))
        for req in [
            main.NewGameReq(),
            main.NewGameReq(decision="discard"),
            main.NewGameReq(revision=old, decision="discard"),
        ]:
            with pytest.raises(HTTPException) as e:
                await main.new_game(req)
            assert e.value.status_code == 409
            assert app_state.game is game
        version = (await main.record_detail("test.sgf"))["record_version"]
        for point in [0, None]:
            with pytest.raises(HTTPException, match=r"game\.conflict"):
                await main.review_takeover(
                    main.TakeoverReq(file="test.sgf", moves=1, point=point, record_version=version)
                )
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.pass_move(main.GameAction(revision=old))
        assert [m.point for m in game.moves] == [1]
        req = main.NewGameReq(size=9, decision="discard", revision=app_state.revision)
        snap = await main.new_game(req)
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.new_game(req)
        assert app_state.game.id == snap["id"] != game.id

    asyncio.run(run())


@pytest.mark.parametrize("point", [None, 0])
def test_trial_never_replaces_formal_save(app_state, point):
    async def run():
        original = await main.new_game(main.NewGameReq(size=13, time_preset="free"))
        await main.play_move(main.MoveReq(point=0))
        await main.pass_move(main.GameAction())
        req = main.TakeoverReq(
            record_version=(await main.record_detail("test.sgf"))["record_version"],
            revision=app_state.revision,
            file="test.sgf",
            moves=1,
            point=point,
            decision="suspend",
        )
        trial = await main.review_takeover(req)
        assert trial["takeover"]
        assert len(trial["moves"]) == 1 + (point is not None)
        assert trial["review_source"] == {
            "file": "test.sgf",
            "moves": 1,
            "version": req.record_version,
        }
        assert trial["session"]["paused"]["id"] == original["id"]
        raw = app_state.recovery.path.read_bytes()
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.review_takeover(req)
        await main.pass_move(main.GameAction())
        await main.undo(main.GameAction())
        # 试下已自动保留，另开正式棋仍不能静默放弃暂停中的原局。
        with pytest.raises(HTTPException, match=r"game\.conflict"):
            await main.new_game(main.NewGameReq(revision=app_state.revision))
        await main.resign(main.ResignReq(color=WHITE, revision=app_state.revision))
        assert raw == app_state.recovery.path.read_bytes()
        with pytest.raises(HTTPException, match=r"game\.conflict"):
            await main.new_game(main.NewGameReq(revision=app_state.revision))
        restored = await main.restore_game(main.SwitchReq(revision=app_state.revision))
        assert restored["id"] == original["id"]
        assert restored["size"] == 13
        assert [m["point"] for m in restored["moves"]] == [0, None]
        assert not restored["takeover"]
        assert not restored["session"]["paused"]
        await main.resign(main.ResignReq(color=BLACK, revision=app_state.revision))
        assert not app_state.recovery.path.exists()
        assert len(list(settings.RECORDS_DIR.glob("*/*.sgf"))) == 1

    asyncio.run(run())


def test_save_failure_is_visible_and_atomic_across_actions(app_state, monkeypatch):
    async def run():
        await main.new_game(main.NewGameReq())
        game = app_state.game
        path = app_state.recovery.path
        last_good = path.read_bytes()
        with monkeypatch.context() as patch:
            patch.setattr("playgo.recovery.os.fsync", fail_write)
            await main.play_move(main.MoveReq(point=0))
            assert (await main.get_state())["session"]["error"] == "recovery.save_failed"
            rev = app_state.revision
            with pytest.raises(HTTPException, match=r"recovery\.save_failed"):
                await main.suspend_game(main.GameAction(revision=rev))
            with pytest.raises(HTTPException, match=r"recovery\.save_failed"):
                await main.new_game(main.NewGameReq(revision=rev, decision="discard"))
            with pytest.raises(HTTPException, match=r"recovery\.save_failed"):
                await main.review_takeover(
                    main.TakeoverReq(
                        file="test.sgf",
                        moves=0,
                        revision=rev,
                        decision="suspend",
                        record_version=(await main.record_detail("test.sgf"))["record_version"],
                    )
                )
            assert path.read_bytes() == last_good
            assert app_state.game is game
            assert len(game.moves) == 1
            assert not app_state.recovery.paused
            assert app_state.revision == rev
        saved = await main.retry_save(main.GameAction(revision=rev))
        assert saved["session"]["error"] is None
        assert path.read_bytes() != last_good

    asyncio.run(run())


def test_restart_and_resume_ai_only_once(app_state, tmp_path, monkeypatch):
    async def run():
        waiting = asyncio.Event()

        async def stale_ai(*args, **kwargs):
            waiting.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return 2, None  # 模拟已发出的引擎回复晚到。

        app_state.engine.pick_move = stale_ai
        await main.new_game(main.NewGameReq(mode="ai", size=9, ai_style="rank", difficulty="5k"))
        await main.play_move(main.MoveReq(point=0))
        await asyncio.wait_for(waiting.wait(), 1)
        old_ai = app_state.sessions.ai_task
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        await old_ai
        assert app_state.game is None
        assert app_state.sessions.ai_task is None
        restarted = main.AppState()
        restarted.recovery.load(tmp_path)
        monkeypatch.setattr(main, "state", restarted)
        restarted.engine.pick_move = AsyncMock(return_value=(1, None))
        view = await main.get_state()
        assert view["game"] is None
        assert view["session"]["recovered"]
        assert view["session"]["paused"]["move_count"] == 1
        assert not restarted.sessions.needs_move()
        req = main.SwitchReq(revision=restarted.revision)
        await main.restore_game(req)
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.restore_game(req)
        await restarted.sessions.ai_task
        restarted.engine.pick_move.assert_awaited_once()
        assert restarted.game.cfg.difficulty == "5k"
        assert restarted.game.cfg.ai_style == "rank"
        assert [m.point for m in restarted.game.moves] == [0, 1]
        assert len(Checkpoint.model_validate_json(restarted.recovery.path.read_bytes()).moves) == 2

    asyncio.run(run())


@pytest.mark.parametrize("dead", [[], [0]])
def test_scoring_preserves_manual_decision_even_if_empty(app_state, dead):
    async def run():
        await main.new_game(main.NewGameReq(size=9))
        await main.play_move(main.MoveReq(point=0))
        app_state.game.request_scoring()
        app_state.game.enter_scoring({0})
        await main.set_dead_stones(main.DeadStonesReq(points=dead))
        saved = Checkpoint.model_validate_json(app_state.recovery.path.read_bytes())
        assert saved.dead == dead
        assert saved.status == "scoring"
        expected = app_state.game.score_preview
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        app_state.sessions.auto_scoring = AsyncMock()
        restored = await main.restore_game(main.SwitchReq(revision=app_state.revision))
        await asyncio.sleep(0)
        app_state.sessions.auto_scoring.assert_not_called()
        assert restored["score_preview"] == expected
        assert restored["dead_stones"] == dead
        assert restored["status"] == "scoring"
        await main.resume_game(main.GameAction())
        assert app_state.game.status == "playing"
        assert len(app_state.game.moves) == 1

    asyncio.run(run())


def test_pending_scoring_starts_again_only_after_restore(app_state):
    async def run():
        await main.new_game(main.NewGameReq(size=9))
        app_state.game.request_scoring()
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        app_state.sessions.auto_scoring = AsyncMock()
        await main.restore_game(main.SwitchReq(revision=app_state.revision))
        await asyncio.sleep(0)
        app_state.sessions.auto_scoring.assert_awaited_once_with(app_state.game)
        assert app_state.game.status == "scoring"

    asyncio.run(run())


def test_rolling_clock_and_crash_checkpoint(app_state, tmp_path):
    async def run():
        await main.new_game(main.NewGameReq(time_preset="blitz", size=9))
        g = app_state.game
        rev = app_state.revision
        g._turn_started -= 12
        app_state.sessions.periodic_save(g, app_state.recovery.last_write + 11)
        assert app_state.revision == rev
        store = RecoveryStore()
        store.load(tmp_path)
        assert 287 < store.paused.clocks[0].main <= 288
        g._turn_started -= 290
        assert g.tick()
        app_state.sessions.changed(g)
        assert g.clocks[BLACK].in_byo
        assert app_state.revision != rev
        g._turn_started -= 3
        app_state.sessions.periodic_save(g, app_state.recovery.last_write + 1.1)
        recovered = RecoveryStore()
        recovered.load(tmp_path)
        saved = recovered.paused.clocks[0]
        assert saved.in_byo
        assert 24 < saved.byo_left <= 25
        assert saved.periods == 3

    asyncio.run(run())


def test_cleanup_failure_retries_without_duplicate_record(app_state, monkeypatch, tmp_path):
    async def run():
        await main.new_game(main.NewGameReq())
        with monkeypatch.context() as patch:

            def fail_clear():
                fail_write(None)

            patch.setattr(app_state.recovery, "clear", fail_clear)
            await main.resign(main.ResignReq(color=BLACK, revision=app_state.revision))
        assert app_state.recovery.error == "recovery.save_failed"
        assert app_state.recovery.path.exists()
        await main.retry_save(main.GameAction(revision=app_state.revision))
        assert not app_state.recovery.path.exists()
        assert len(list(tmp_path.glob("*/*.sgf"))) == 1

    asyncio.run(run())


def test_pause_while_scoring_drops_old_reply(app_state):
    async def run():
        await main.new_game(main.NewGameReq(size=9))
        await main.play_move(main.MoveReq(point=0))
        started = asyncio.Event()
        release = asyncio.Event()

        async def delayed(*, visits, territory):
            started.set()
            await release.wait()
            return Analysis(BLACK, 0.9, 4.0, [-1.0] * 81)

        app_state.engine.ensure_started = AsyncMock()
        app_state.analyze_current = delayed
        old = asyncio.create_task(main.request_score(main.GameAction()))
        await asyncio.wait_for(started.wait(), 1)
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        app_state.analyze_current = AsyncMock(return_value=Analysis(BLACK, 0.5, 0, [1.0] * 81))
        await main.restore_game(main.SwitchReq(revision=app_state.revision))
        await asyncio.sleep(0)
        assert app_state.game.score_preview is not None
        release.set()
        await old
        assert app_state.game.dead_stones == set()
        assert Checkpoint.model_validate_json(app_state.recovery.path.read_bytes()).dead == []

    asyncio.run(run())


@pytest.mark.parametrize("cancel_request", [False, True])
def test_recovery_crosses_clock_boundary_while_stopping_trial_hint(
    app_state,
    monkeypatch,
    cancel_request,
):
    async def run():
        original = await main.new_game(
            main.NewGameReq(mode="ai", ai_style="rank", human_color=WHITE, size=9)
        )
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        app = main.AppState()
        app.recovery.load(settings.RECORDS_DIR)
        monkeypatch.setattr(main, "state", app)
        app.engine.pick_move = AsyncMock(return_value=(1, None))
        await main.review_takeover(
            main.TakeoverReq(
                file="test.sgf",
                moves=1,
                record_version=(await main.record_detail("test.sgf"))["record_version"],
            )
        )
        trial = app.game
        waiting = asyncio.Event()
        stopping = asyncio.Event()

        async def hint():
            try:
                waiting.set()
                await asyncio.Event().wait()
            finally:
                # 交接提交、旧推荐清理结束之前，精确插入同一局的读秒切换。
                g = app.game
                assert g is not trial
                g._turn_started -= g.clocks[g.to_play].main + 0.1
                assert g.tick()
                app.sessions.changed(g)
                if cancel_request:
                    stopping.set()
                    await asyncio.Event().wait()

        task = asyncio.create_task(hint())
        app.hints._active[task] = lambda: app.game is trial
        await asyncio.wait_for(waiting.wait(), 1)
        req = main.SwitchReq(revision=app.revision, decision="discard")
        if cancel_request:
            restore = asyncio.create_task(main.restore_game(req))
            await asyncio.wait_for(stopping.wait(), 1)
            restore.cancel()
            with pytest.raises(asyncio.CancelledError):
                await restore
        else:
            snap = await main.restore_game(req)
            assert snap["id"] == original["id"]
            assert snap["session"]["revision"] == app.revision
            assert snap["clocks"]["1"]["in_byo"]
        assert app.game.id == original["id"]
        await app.sessions.ai_task
        app.engine.pick_move.assert_awaited_once()
        assert [m.point for m in app.game.moves] == [1]

    asyncio.run(run())


def test_ai_reply_from_undone_branch_is_ignored(app_state):
    async def run():
        old_started = asyncio.Event()
        new_started = asyncio.Event()
        release_old = asyncio.Event()
        release_new = asyncio.Event()

        async def pick(moves, *_args, **_kwargs):
            if moves == [(BLACK, 0)]:
                old_started.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    await release_old.wait()
                    return 2, None
            new_started.set()
            await release_new.wait()
            return 3, None

        app_state.engine.pick_move = pick
        await main.new_game(main.NewGameReq(mode="ai", ai_style="rank", size=9))
        await main.play_move(main.MoveReq(point=0))
        await old_started.wait()
        old = app_state.sessions.ai_task
        await main.undo(main.GameAction(revision=app_state.revision))
        await main.play_move(main.MoveReq(point=1))
        await new_started.wait()
        before = app_state.recovery.path.read_bytes()
        release_old.set()
        await old
        assert app_state.game.ai_thinking
        assert app_state.recovery.path.read_bytes() == before
        release_new.set()
        await app_state.sessions.ai_task
        assert [m.point for m in app_state.game.moves] == [1, 3]

    asyncio.run(asyncio.wait_for(run(), 3))


def test_guarded_routes_require_a_revision_even_without_a_game(app_state):
    async def run():
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.guarded_new_game(main.NewGameReq())
        req = main.TakeoverReq(
            file="test.sgf",
            moves=1,
            record_version=(await main.record_detail("test.sgf"))["record_version"],
        )
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.guarded_takeover(req)
        assert app_state.game is None
        req.revision = app_state.revision
        assert (await main.guarded_takeover(req))["takeover"]

    asyncio.run(run())


def test_no_human_action_or_failed_switch_interrupts_ai_first_turn(app_state, monkeypatch):
    async def run():
        waiting = asyncio.Event()
        release = asyncio.Event()

        async def slow_pick(*_args, **_kwargs):
            waiting.set()
            await release.wait()
            return 15, None

        app_state.engine.pick_move = slow_pick
        await main.new_game(main.NewGameReq(mode="ai", ai_style="rank", human_color=WHITE))
        await main.suspend_game(main.GameAction(revision=app_state.revision))
        await main.restore_game(main.SwitchReq(revision=app_state.revision))
        await asyncio.wait_for(waiting.wait(), 1)
        ai = app_state.sessions.ai_task
        rev = app_state.revision
        action = main.GameAction(revision=rev)
        original = app_state.recovery.path.read_bytes()
        assert await main.undo(action) == {"ok": False, "undid": 0}
        for request in [
            main.pass_move(action),
            main.play_move(main.MoveReq(point=7, revision=rev)),
        ]:
            with pytest.raises(HTTPException, match="not_your_turn"):
                await request
        with monkeypatch.context() as patch:
            patch.setattr("playgo.recovery.os.fsync", fail_write)
            with pytest.raises(HTTPException, match="save_failed"):
                await main.suspend_game(action)
        assert app_state.revision == rev
        assert app_state.recovery.path.read_bytes() == original
        assert app_state.sessions.ai_task is ai
        assert not ai.done()
        release.set()
        await ai
        assert [m.point for m in app_state.game.moves] == [15]
        await main.play_move(main.MoveReq(point=7))
        assert (await main.undo(main.GameAction()))["undid"] == 1
        assert app_state.game.to_play == WHITE

    asyncio.run(run())


@pytest.mark.parametrize("old", [False, True])
def test_terminal_commands_reject_missing_or_old_revision(app_state, old):
    async def run():
        await main.new_game(main.NewGameReq(size=9))
        rev = app_state.revision if old else None
        await main.play_move(main.MoveReq(point=0))
        saved = app_state.recovery.path.read_bytes()
        with pytest.raises(HTTPException) as exc:
            await main.resign(main.ResignReq(color=WHITE, revision=rev))
        assert exc.value.status_code == 409
        assert saved == app_state.recovery.path.read_bytes()
        app_state.game.request_scoring()
        app_state.game.enter_scoring({0})
        prior = main.GameAction(revision=app_state.revision) if old else None
        await main.set_dead_stones(main.DeadStonesReq(points=[]))
        saved = app_state.recovery.path.read_bytes()
        with pytest.raises(HTTPException) as exc:
            await main.confirm_score(prior)
        assert exc.value.status_code == 409
        assert saved == app_state.recovery.path.read_bytes()
        assert app_state.game.status == "scoring"
        assert not list(settings.RECORDS_DIR.glob("*/*.sgf"))
        await main.confirm_score(main.GameAction(revision=app_state.revision))
        assert not app_state.recovery.path.exists()

    asyncio.run(run())


@pytest.mark.parametrize("case", ["negative", "too_many", "shorter", "same_length", "missing"])
def test_takeover_rejects_stale_record_without_affecting_formal(app_state, case):
    async def run():
        await main.new_game(main.NewGameReq(size=13))
        detail = await main.record_detail("test.sgf")
        req = main.TakeoverReq(
            file="test.sgf",
            moves={"negative": -1, "too_many": 3}.get(case, 2),
            point=0,
            record_version=None if case == "missing" else detail["record_version"],
            decision="suspend",
            revision=app_state.revision,
        )
        if case in ("shorter", "same_length"):
            line = ";B[cc]" if case == "shorter" else ";B[cc];W[dd]"
            (settings.RECORDS_DIR / req.file).write_text(f"(;SZ[9]{line})", encoding="utf-8")
        before = app_state.recovery.path.read_bytes()
        with pytest.raises(HTTPException, match=r"record\.stale"):
            await main.review_takeover(req)
        assert before == app_state.recovery.path.read_bytes()
        assert app_state.revision == req.revision
        assert not app_state.recovery.paused
        new_detail = await main.record_detail(req.file)
        req.record_version = new_detail["record_version"]
        req.moves = len(new_detail["moves"])
        trial = await main.review_takeover(req)
        assert len(trial["moves"]) == req.moves + 1
        assert trial["moves"][-1]["color"] == (BLACK if req.moves % 2 == 0 else WHITE)

    asyncio.run(run())
