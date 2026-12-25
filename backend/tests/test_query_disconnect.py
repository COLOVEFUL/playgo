"""真实 Uvicorn 的 TCP 断连必须逐个释放计算订阅。"""

import asyncio
import json
import socket
from contextlib import asynccontextmanager
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import uvicorn

from playgo import main
from playgo.game import GameConfig, GameSession
from playgo.katago import Analysis


@asynccontextmanager
async def connected(app, target, gate, body):
    server = uvicorn.Server(
        uvicorn.Config(app, lifespan="off", ws="none", access_log=False, log_config=None)
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        task = asyncio.create_task(server.serve(sockets=[sock]))
        connections = []
        try:
            for _ in range(200):
                if server.started:
                    break
                await asyncio.sleep(0.005)
            assert server.started
            for _ in range(2):
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                connections.append(writer)
                method = "POST" if body else "GET"
                message = (
                    f"{method} /api/{target} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    f"Origin: http://127.0.0.1:{port}\r\nContent-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                )
                writer.write(message.encode() + body)
                await writer.drain()
            yield connections, reader
        finally:
            for writer in connections:
                writer.close()
            gate.set()
            server.should_exit = True
            await task


def review_case(local, tmp_path, path):
    if not path.startswith("review/"):
        return path, b""
    sgf = tmp_path / "r.sgf"
    sgf.write_bytes(b"(;SZ[9];B[aa])")
    version = sha256(sgf.read_bytes()).hexdigest()
    if path == "review/hint":
        return f"{path}?file=r.sgf&moves=0&record_version={version}", b""
    meta = {"model": "model", "backend": "eigen", "visits": 160, "record_version": version}
    value = {"winrate_black": 0.5, "score_lead_black": 1}
    before = {**value, "best": {**value, "point": 40}, "n": 0}
    local.reviews.active["r.sgf"] = {
        "analysis": {
            **meta,
            "pick_version": 2,
            "perspective": "black",
            "positions": [before, {**value, "n": 1}],
        }
    }
    basis = {"point": 40, "before": [0.5, 1], "after": [0.5, 1], "best": [0.5, 1]}
    return path, json.dumps({**meta, "file": "r.sgf", "n": 1, "point": 30, "basis": basis}).encode()


@pytest.mark.parametrize("path", ["game/territory", "game/hint", "review/hint", "review/practice"])
@pytest.mark.parametrize("abandon", [True, False])
def test_short_http_consumers_detach(tmp_path, path, *, abandon):
    async def run():
        gate = asyncio.Event()
        ready = asyncio.Event()
        stopped = asyncio.Event()

        async def search(*args, **kwargs):
            ready.set()
            try:
                await gate.wait()
                return Analysis(1, 0.67, 3, [0.0] * 81, visits=80)
            except asyncio.CancelledError:
                stopped.set()
                raise

        engine = SimpleNamespace(instance_id="tcp", is_gpu=False, ready=True)
        manager = SimpleNamespace(
            engine=engine,
            ensure_started=AsyncMock(return_value=engine),
            analyze=AsyncMock(side_effect=search),
            is_current=lambda obj: obj is engine,
        )
        app = main.create_app(records=tmp_path, engine=manager)
        local = app.state.playgo
        local.sessions.game = GameSession(GameConfig(size=9))
        engine.model = tmp_path / "model"
        engine.analyze = manager.analyze
        engine.backend = "eigen"
        target, body = review_case(local, tmp_path, path)
        async with connected(app, target, gate, body) as (connections, reader):
            await ready.wait()
            work = next(iter(local.queries.active.values()))
            for _ in range(100):
                if work.owners == 2:
                    break
                await asyncio.sleep(0.005)
            assert work.owners == 2
            connections[0].close()
            for _ in range(100):
                if work.owners == 1:
                    break
                await asyncio.sleep(0.005)
            assert work.owners == 1
            assert not stopped.is_set()
            if abandon:
                connections[1].close()
                await stopped.wait()
                assert local._terr_cache is None
                assert local._hint_cache is None
                assert not local.quick_cache._entries
            else:
                gate.set()
                assert b"200 OK" in await reader.read()
                assert not stopped.is_set()
            assert not local.queries.active
            manager.analyze.assert_awaited_once()

    asyncio.run(asyncio.wait_for(run(), 7))
