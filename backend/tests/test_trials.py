"""只在临时棋谱目录验证试下保存、重放和交接。"""

import asyncio
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from playgo import main, settings
from playgo.game import GameConfig, GameSession
from playgo.rules import BLACK, WHITE, IllegalMove
from playgo.trials import TrialStore


def trial(*, size=9, first=BLACK, stones=()):
    game = GameSession(
        GameConfig(
            size=size,
            initial_player=first,
            initial_stones=stones,
            komi=0.5,
            takeover=True,
            review_source=("sample.sgf", 42),
            time=settings.TimeSettings.presets()["free"],
        )
    )
    game.review_version = "b" * 64
    return game


def read_trials(folder):
    store = TrialStore()
    store.load(folder)
    return store


def test_round_trip_history_and_rotation(tmp_path):
    store = read_trials(tmp_path)
    stones = tuple((BLACK, p) for p in [10, 2, 12, 20]) + tuple((WHITE, p) for p in [1, 9, 19])
    a = trial(first=WHITE, stones=stones)
    a.play(WHITE, 11)
    store.save(a)
    b = trial(size=7)
    b.play(BLACK, 0)
    b.pass_move(WHITE)
    b.pass_move(BLACK)
    store.save(b, a)
    store.save(b)
    assert [t.id for t in store.games] == [b.id, a.id]
    store = read_trials(tmp_path)
    saved_b = store.games[0].restore()
    assert saved_b.snapshot() == b.snapshot()
    restored = store.games[1].restore()
    assert restored.snapshot() == a.snapshot()
    with pytest.raises(IllegalMove, match="打劫"):
        restored.play(BLACK, 10)
    assert restored.undo() == 1
    store.save(restored, saved_b)
    assert [t.id for t in store.games] == [a.id, b.id]
    c = trial()
    store.save(c, restored)
    again = read_trials(tmp_path)
    assert [t.id for t in again.games] == [c.id, a.id]
    assert again.games[1].restore().snapshot() == restored.snapshot()
    assert b.id not in again.path.read_text(encoding="utf-8")
    assert list(tmp_path.iterdir()) == [again.path]


@pytest.mark.parametrize("phase", ["pending", "empty", "marked", "score", "resign"])
def test_trial_phase(tmp_path, phase):
    game = trial()
    game.play(BLACK, 0)
    if phase == "resign":
        game.resign(WHITE)
    else:
        game.request_scoring()
        if phase != "pending":
            game.enter_scoring(set() if phase == "empty" else {0})
        if phase == "score":
            game.confirm_score()
    read_trials(tmp_path).save(game)
    assert read_trials(tmp_path).games[0].restore().snapshot() == game.snapshot()


@pytest.mark.parametrize("bad", ["version", "fields", "stone", "occupied", "duplicate", "third"])
def test_invalid_trial_file(tmp_path, bad):
    store = read_trials(tmp_path)
    game = trial()
    game.play(BLACK, 0)
    store.save(game)
    data = json.loads(store.path.read_bytes())
    item = data["games"][0]
    if bad == "version":
        data["version"] = True
    elif bad == "fields":
        del item["record_version"]
    elif bad == "stone":
        item["stones"] = [[1, -1]]
    elif bad == "occupied":
        item["moves"].append([2, 0])
    else:
        data["games"] *= 2 if bad == "duplicate" else 3
    raw = json.dumps(data).encode()
    store.path.write_bytes(raw)
    copy = read_trials(tmp_path)
    assert copy.error == "trial.invalid"
    assert not copy.games
    assert store.path.read_bytes() == raw


@pytest.mark.parametrize(
    ("source_move", "moves"),
    [(0, [[2, 0], [1, 3]]), (1, [[1, 0], [1, 3]]), (2, [[1, 0], [2, None], [2, 3]])],
)
def test_corrupt_turns_are_rejected(tmp_path, source_move, moves):
    store = read_trials(tmp_path)
    store.save(trial())
    data = json.loads(store.path.read_bytes())
    data["games"][0].update(source_move=source_move, moves=moves)
    store.path.write_text(json.dumps(data), encoding="utf-8")
    copy = read_trials(tmp_path)
    assert not copy.games
    assert copy.error == "trial.invalid"


def test_same_color_inside_original_record_is_allowed(tmp_path):
    game = trial(first=WHITE)
    game.cfg.review_source = ("study.sgf", 2)
    game.seed_moves([(WHITE, 0), (WHITE, 3)])
    game.play(BLACK, 4)
    read_trials(tmp_path).save(game)
    assert read_trials(tmp_path).games[0].restore().snapshot() == game.snapshot()


def test_failed_rotation_does_not_evict(tmp_path, monkeypatch):
    store = read_trials(tmp_path)
    a, b, c = trial(), trial(), trial()
    store.save(a)
    store.save(b, a)
    raw = store.path.read_bytes()

    def fail(_fd):
        raise PermissionError

    monkeypatch.setattr("playgo.recovery.os.fsync", fail)
    with pytest.raises(PermissionError):
        store.save(c, b)
    assert [t.id for t in store.games] == [b.id, a.id]
    assert store.path.read_bytes() == raw
    assert list(tmp_path.iterdir()) == [store.path]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    (tmp_path / "sample.sgf").write_bytes(b"(;SZ[9]KM[6.5];B[aa];W[bb];B[cc])")
    state = main.AppState()
    state.recovery.load(tmp_path)
    state.trials.load(tmp_path)
    state.broadcast = AsyncMock()
    monkeypatch.setattr(main, "state", state)
    return state


def takeover_req(app, moves=1, point=None, decision=None):
    file = settings.RECORDS_DIR / "sample.sgf"
    return main.TakeoverReq(
        file=file.name,
        moves=moves,
        point=point,
        decision=decision,
        record_version=hashlib.sha256(file.read_bytes()).hexdigest(),
        revision=app.revision,
    )


def test_live_trials_and_restart(app, tmp_path, monkeypatch):
    async def run():
        a = await main.guarded_takeover(takeover_req(app, point=1))
        await main.pass_move(main.GameAction())
        await main.play_move(main.MoveReq(point=3))
        saved_a = app.game.snapshot()
        b = await main.guarded_takeover(takeover_req(app, point=1))
        assert [r["id"] for r in b["session"]["trials"]] == [b["id"], a["id"]]
        assert a["id"] != b["id"]
        stale = main.RestoreTrialReq(id=a["id"], revision=app.revision)
        await main.undo(main.GameAction())
        saved_b = app.game.snapshot()
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.restore_trial(stale)
        await main.restore_trial(main.RestoreTrialReq(id=a["id"], revision=app.revision))
        assert app.game.snapshot() == saved_a
        assert app.trials.games[1].restore().snapshot() == saved_b
        c = await main.guarded_takeover(takeover_req(app, moves=0, point=0))
        assert [r["id"] for r in c["session"]["trials"]] == [c["id"], a["id"]]
        assert [r["last_move"] for r in c["session"]["trials"]] == [0, 3]
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.restore_trial(main.RestoreTrialReq(id=b["id"], revision=app.revision))
        assert b["id"] not in app.trials.path.read_text()
        (tmp_path / "sample.sgf").unlink()
        other = main.AppState()
        other.trials.load(tmp_path)
        monkeypatch.setattr(main, "state", other)
        assert (await main.get_state())["game"] is None
        await main.restore_trial(main.RestoreTrialReq(id=a["id"], revision=other.revision))
        assert other.game.snapshot() == saved_a
        assert other.trials.games[1].id == c["id"]
        assert not app.recovery.path.exists()
        assert not list(tmp_path.rglob("*.sgf"))

    asyncio.run(run())


def test_concurrent_takeovers_rotate_once(app):
    async def run():
        a = await main.guarded_takeover(takeover_req(app))
        requests = [takeover_req(app, moves=n) for n in range(3)]
        results = await asyncio.gather(
            *(main.guarded_takeover(req) for req in requests), return_exceptions=True
        )
        assert sum(isinstance(r, dict) for r in results) == 1
        assert sum(isinstance(r, HTTPException) and r.status_code == 409 for r in results) == 2
        assert [g.id for g in app.trials.games] == [app.game.id, a["id"]]

    asyncio.run(run())


def test_restore_waiting_score_rejects_old_reply_even_with_same_id(app):
    async def run():
        a = await main.guarded_takeover(takeover_req(app))
        original = app.game
        started = asyncio.Event()
        release = asyncio.Event()
        finished = asyncio.Event()
        app.engine.ensure_started = AsyncMock()

        async def analyze(**_kwargs):
            if not started.is_set():
                started.set()
                await release.wait()
                return SimpleNamespace(ownership=[-1.0] * 81)
            finished.set()
            return SimpleNamespace(ownership=[1.0] * 81)

        app.analyze_current = analyze
        first = asyncio.create_task(main.request_score(main.GameAction(revision=app.revision)))
        await asyncio.wait_for(started.wait(), 2)
        await main.guarded_takeover(takeover_req(app, moves=2))
        await main.restore_trial(main.RestoreTrialReq(id=a["id"], revision=app.revision))
        await asyncio.wait_for(finished.wait(), 2)
        assert app.game is not original
        assert app.game.id == original.id
        assert app.game.score_preview is not None
        assert not app.game.dead_stones
        saved = app.trials.path.read_bytes()
        release.set()
        await asyncio.wait_for(first, 2)
        assert not app.game.dead_stones
        assert app.trials.path.read_bytes() == saved

    asyncio.run(run())


def test_trial_switch_protects_formal_and_paused_game(app):
    async def run():
        initial = await main.guarded_takeover(takeover_req(app))
        formal = await main.guarded_new_game(main.NewGameReq(revision=app.revision, size=13))
        req = main.RestoreTrialReq(revision=app.revision, id=initial["id"])
        with pytest.raises(HTTPException, match=r"game\.conflict"):
            await main.restore_trial(req)
        assert app.game.id == formal["id"]
        req.decision = "suspend"
        await main.restore_trial(req)
        raw = app.recovery.path.read_bytes()
        await main.play_move(main.MoveReq(point=7))
        a = app.game.snapshot()
        b = await main.guarded_takeover(takeover_req(app, moves=2))
        await main.restore_trial(main.RestoreTrialReq(id=a["id"], revision=app.revision))
        assert app.game.snapshot() == a
        assert app.recovery.path.read_bytes() == raw
        assert app.recovery.paused.id == formal["id"]
        with pytest.raises(HTTPException, match=r"game\.conflict"):
            await main.guarded_new_game(main.NewGameReq(revision=app.revision))
        response = await main.restore_game(main.SwitchReq(revision=app.revision))
        assert response["id"] == formal["id"]
        assert [g["id"] for g in response["session"]["trials"]] == [a["id"], b["id"]]
        assert app.trials.games[0].restore().snapshot() == a

    asyncio.run(run())


def fail_save(*_args):
    raise PermissionError


def test_trial_update_retry_and_failed_handoff(app, monkeypatch):
    async def run():
        a = await main.guarded_takeover(takeover_req(app))
        b = await main.guarded_takeover(takeover_req(app, moves=2))
        raw = app.trials.path.read_bytes()
        old_request = takeover_req(app)
        with monkeypatch.context() as patch:
            patch.setattr("playgo.trials.replace_snapshot", fail_save)
            await main.pass_move(main.GameAction())
            assert app.session_info()["trial_error"] == "trial.save_failed"
            with pytest.raises(HTTPException, match=r"trial\.save_failed"):
                await main.guarded_takeover(takeover_req(app))
            with pytest.raises(HTTPException, match=r"trial\.save_failed"):
                await main.restore_trial(main.RestoreTrialReq(id=a["id"], revision=app.revision))
            with pytest.raises(HTTPException, match=r"trial\.save_failed"):
                await main.guarded_new_game(main.NewGameReq(revision=app.revision))
        with pytest.raises(HTTPException, match=r"game\.stale"):
            await main.guarded_takeover(old_request)
        with pytest.raises(HTTPException, match=r"move\.occupied"):
            await main.guarded_takeover(takeover_req(app, point=0))
        bad = takeover_req(app)
        bad.record_version = "X"
        with pytest.raises(HTTPException, match=r"record\.stale"):
            await main.guarded_takeover(bad)
        assert app.game.id == b["id"]
        assert len(app.game.moves) == 3
        assert app.trials.path.read_bytes() == raw
        view = await main.retry_save(main.GameAction(revision=app.revision))
        assert view["session"]["trial_error"] is None
        assert view["session"]["trials"][0]["move_count"] == 3
        assert [g.id for g in app.trials.games] == [b["id"], a["id"]]

    asyncio.run(run())


def test_failed_trial_does_not_pause_formal_or_cancel_ai(app, monkeypatch):
    async def run():
        await main.new_game(main.NewGameReq(time_preset="free"))
        original = app.game
        revision = app.revision
        app.sessions.stop_ai = Mock()
        monkeypatch.setattr("playgo.trials.replace_snapshot", fail_save)
        with pytest.raises(HTTPException, match=r"trial\.save_failed"):
            await main.guarded_takeover(takeover_req(app, decision="suspend"))
        app.sessions.stop_ai.assert_not_called()
        assert app.game is original
        assert app.revision == revision
        assert app.recovery.paused is None
        assert not app.trials.games

    asyncio.run(run())
