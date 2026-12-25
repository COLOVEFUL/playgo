"""终局的重试和重启使用独立棋谱库，覆盖磁盘和清理失败。"""

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from playgo import main, settings
from playgo.rules import BLACK


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(settings, "RECORDS_DIR", tmp_path)
    (tmp_path / "sample.sgf").write_bytes(b"(;SZ[9];B[bb])")

    def fresh(*, load=True):
        app = main.AppState()
        app.broadcast = AsyncMock()
        monkeypatch.setattr(main, "state", app)
        if load:
            app.recovery.load(tmp_path)
        return app

    return fresh


async def finish(app):
    await main.new_game(main.NewGameReq(size=9))
    await main.play_move(main.MoveReq(point=10))
    await main.resign(main.ResignReq(color=BLACK, revision=app.revision))


def fail_io(*_args):
    raise OSError


@pytest.mark.parametrize("restart", [False, True])
def test_pending_sgf_prevents_replacement_until_retry(library, monkeypatch, tmp_path, restart):
    async def run():
        app = library()
        with monkeypatch.context() as patch:
            patch.setattr("playgo.sessions.save_record", fail_io)
            await finish(app)
        original = app.recovery.path.read_bytes()
        assert app.recovery.pending.game_id == app.game.id
        if restart:
            app = library()
            assert app.game is None
            assert app.recovery.paused is None
        assert app.session_info()["finishing"]
        assert app.recovery.error == "recovery.save_failed"
        with pytest.raises(HTTPException, match="result_pending"):
            await main.new_game(main.NewGameReq(revision=app.revision))
        with pytest.raises(HTTPException, match="result_pending"):
            await main.review_takeover(
                main.TakeoverReq(
                    file="sample.sgf",
                    record_version=(await main.record_detail("sample.sgf"))["record_version"],
                    moves=0,
                    revision=app.revision,
                )
            )
        assert app.recovery.path.read_bytes() == original
        assert not list(tmp_path.glob("*/*.sgf"))
        await main.retry_save(main.GameAction(revision=app.revision))
        assert not app.session_info()["finishing"]
        assert not app.recovery.journal.exists()
        assert not app.recovery.path.exists()
        records = list(tmp_path.glob("*/*.sgf"))
        assert len(records) == 1
        assert "RE[W+R]" in records[0].read_text(encoding="utf-8")
        if not restart:
            assert app.view()["game"]["saved_file"] == records[0].relative_to(tmp_path).as_posix()
        await main.new_game(main.NewGameReq(revision=app.revision))

    asyncio.run(run())


def test_restart_after_saved_but_not_cleared(library, monkeypatch, tmp_path):
    async def run():
        app = library()
        monkeypatch.setattr(app.recovery, "clear", fail_io)
        await finish(app)
        old = app.recovery.path.read_bytes()
        saved = next(tmp_path.glob("*/*.sgf"))
        content = saved.read_bytes()
        # 模拟写谱之后、删除进度之前进程退出。
        app = library(load=False)
        app.engine.ensure_started = AsyncMock()
        app.engine.analyze = AsyncMock()
        await main.startup()
        await asyncio.sleep(0)
        try:
            assert not app.recovery.paused
            assert app.recovery.error is None
            assert not app.recovery.journal.exists()
            assert not app.recovery.path.exists()
            with pytest.raises(HTTPException, match=r"game\.stale"):
                await main.restore_game(main.SwitchReq(revision=app.revision))
            assert old
            assert list(tmp_path.glob("*/*.sgf")) == [saved]
            assert content == saved.read_bytes()
            assert not app.recovery.recovered
        finally:
            app.ticker.cancel()
        assert not library().recovery.paused

    asyncio.run(run())


def test_target_collision_and_damaged_journal_preserve_files(library, monkeypatch, tmp_path):
    async def run():
        app = library()
        with monkeypatch.context() as patch:
            patch.setattr("playgo.sessions.save_record", fail_io)
            await finish(app)
        record = app.recovery.pending.record
        target = tmp_path / record.day / record.filename
        target.parent.mkdir()
        target.write_bytes(b"unrelated")
        await main.retry_save(main.GameAction(revision=app.revision))
        assert target.read_bytes() == b"unrelated"
        assert app.recovery.path.exists()
        assert app.recovery.journal.exists()
        assert app.recovery.finishing
        app.recovery.journal.write_bytes(b"damaged")
        restarted = library()
        assert restarted.recovery.error == "recovery.result_invalid"
        assert restarted.recovery.paused is None
        with pytest.raises(HTTPException, match="result_pending"):
            await main.new_game(main.NewGameReq())
        assert app.recovery.journal.read_bytes() == b"damaged"

    asyncio.run(run())


def test_unwritable_journal_retains_in_memory_result(library, monkeypatch, tmp_path):
    async def run():
        app = library()
        await main.new_game(main.NewGameReq())
        with monkeypatch.context() as patch:
            patch.setattr(app.recovery, "_replace", fail_io)
            await main.resign(main.ResignReq(color=BLACK, revision=app.revision))
        assert app.recovery.pending
        assert app.recovery.path.exists()
        assert not list(tmp_path.glob("*/*.sgf"))
        await main.retry_save(main.GameAction(revision=app.revision))
        assert len(list(tmp_path.glob("*/*.sgf"))) == 1

    asyncio.run(run())
