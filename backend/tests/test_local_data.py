"""数据保护在私有临时目录执行。"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from playgo import backup, local_access, main
from playgo.local_access import exclusive


def test_data_lock_release_and_space(tmp_path, monkeypatch):
    root = tmp_path / "data"
    with exclusive(root):
        with pytest.raises(OSError, match="正在使用"), exclusive(root / "."):
            pytest.fail("不应取得锁")
        with exclusive(tmp_path / "other"):
            assert (root / ".playgo.lock").is_file()
    with exclusive(root):
        pass
    monkeypatch.setattr(local_access.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    with pytest.raises(OSError, match="空间不足"), exclusive(root):
        pytest.fail("不应取得锁")
    assert not (root / ".unfinished.json").exists()


def test_process_crash_releases_lock(tmp_path):
    script = """from playgo.local_access import exclusive
import os,sys
from pathlib import Path
with exclusive(Path(sys.argv[1])):
    print('locked',flush=True)
    os._exit(17)"""
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-B", "-c", script, str(tmp_path)],
        capture_output=True,
        env=dict(os.environ, PYTHONPATH=str(Path(main.__file__).parents[1])),
        timeout=15,
        check=False,
    )
    assert result.returncode == 17
    with exclusive(tmp_path):
        assert b"locked" in result.stdout


def test_round_trip_no_overwrite_and_corruption(tmp_path):
    records = tmp_path / "db/records"
    choice = tmp_path / "db/engines/choice.json"
    choice.parent.mkdir(parents=True)
    choice.write_text('{"engine":"cpu"}')
    records.mkdir()
    for name in [
        "a.sgf",
        ".unfinished.json",
        ".pending-result",
        ".trials.json",
        ".record-views.json",
        "a.analysis.json",
    ]:
        (records / name).write_bytes(name.encode())
    store = tmp_path / "backups"
    with exclusive(records), pytest.raises(OSError, match="正在使用"):
        backup.backup(records, choice, store)
    original = backup.backup(records, choice, store)
    target = backup.restore(original, tmp_path / "restored")
    assert not (target / "records/a.analysis.json").exists()
    assert (target / "engines/choice.json").read_bytes() == choice.read_bytes()
    assert (target / "records/.trials.json").read_bytes() == b".trials.json"
    assert (target / "records/.pending-result").read_bytes() == b".pending-result"
    subset = backup.restore(original, tmp_path / "selected", ("records",))
    assert (subset / "records/.record-views.json").exists()
    assert not (subset / "records/.unfinished.json").exists()
    with pytest.raises(ValueError, match="不存在"):
        backup.restore(original, subset)
    (original / "records/a.sgf").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="摘要"):
        backup.restore(original, tmp_path / "failed")
    assert not (tmp_path / "failed").exists()
    assert (records / "a.sgf").read_bytes() == b"a.sgf"


@pytest.mark.parametrize("ws", [True, False])
@pytest.mark.parametrize(
    ("host", "origin"),
    [
        ("localhost:5173", "http://other.test"),
        ("other.test", "http://other.test"),
        ("127.0.0.1:8900", "null"),
        ("127.0.0.1:8900", "http://127.0.0.1:8901"),
        ("127.0.0.1:8900", ""),
    ],
)
def test_bad_origin_has_no_effect(ws, host, origin):
    app = main.create_app()

    async def run():
        headers = [(b"host", host.encode()), (b"content-type", b"application/json")]
        if origin:
            headers.append((b"origin", origin.encode()))
        scope = {
            "type": "websocket" if ws else "http",
            "path": "/ws" if ws else "/api/game/new",
            "scheme": "ws" if ws else "http",
            "client": ("127.0.0.1", 1234),
            "method": "POST",
            "headers": headers,
            "query_string": b"",
        }
        send = AsyncMock()
        receive = AsyncMock(return_value={"type": "http.request", "body": json.dumps({}).encode()})
        await app(scope, receive, send)
        start = send.await_args_list[0].args[0]
        assert start["code"] == 1008 if ws else start["status"] == 403
        receive.assert_not_awaited()
        assert app.state.playgo.game is None

    asyncio.run(run())
