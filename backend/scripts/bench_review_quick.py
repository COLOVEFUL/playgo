"""隔离测量原谱快搜命中与并发状态请求，使用固定 60 手样谱和模拟引擎。"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import socket
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock
from urllib.parse import urlencode

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
REPEATS = 30


def _stats(values: list[float]) -> dict:
    return {
        "median_ms": round(statistics.median(values), 3),
        "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 3),
        "samples_ms": [round(value, 3) for value in values],
    }


def _receive(conn: HTTPConnection) -> tuple[dict, float]:
    response = conn.getresponse()
    assert response.status == 200
    return json.loads(response.read()), time.perf_counter()


def _measure(port: int, path: Path, analyze: AsyncMock) -> dict:
    raw = path.read_bytes()
    version = hashlib.sha256(raw).hexdigest()
    query = urlencode({"file": path.name, "moves": 30, "record_version": version})
    url = "/api/review/hint?" + query
    quick = HTTPConnection("127.0.0.1", port, timeout=10)
    state = HTTPConnection("127.0.0.1", port, timeout=10)
    hints, states = [], []
    initial = analyze.await_count
    try:
        with ThreadPoolExecutor(max_workers=1) as reader:
            for index in range(REPEATS + 1):
                # 两条独立长连接，连续提交，分线程读完各自的 JSON 即停表。
                start = time.perf_counter()
                quick.request("GET", url)
                sent = time.perf_counter()
                state.request("GET", "/api/state")
                pending = reader.submit(_receive, quick)
                view, state_end = _receive(state)
                hint, end = pending.result()
                assert view["game"] is None
                assert hint["move_count"] == 30
                assert hint["winrate_black"] == 0.42
                if "record_version" in hint:
                    assert hint["record_version"] == version
                if index:
                    hints.append((end - start) * 1000)
                    states.append((state_end - sent) * 1000)
    finally:
        quick.close()
        state.close()
    calls = analyze.await_count - initial
    assert calls == 1
    return {"bytes": len(raw), "calls": calls, "quick": _stats(hints), "state": _stats(states)}


def _run(root: Path) -> dict:
    # 复制完成后才导入。既不加载已有服务的模型，也不扫描用户目录。
    sys.path.insert(0, str(root / "backend/src"))
    from playgo import main, settings  # noqa: PLC0415
    from playgo.katago import Analysis, KataGoEngine  # noqa: PLC0415
    from playgo.sgf import parse_sgf  # noqa: PLC0415

    assert root / "records" == settings.RECORDS_DIR
    settings.RECORDS_DIR.mkdir(exist_ok=True)
    sample = (ROOT / "frontend/tests/fixtures/sample.sgf").read_bytes()
    short = settings.RECORDS_DIR / "short.sgf"
    long = settings.RECORDS_DIR / "long.sgf"
    short.write_bytes(sample)
    pad = settings.RECORD_IMPORT_MAX_BYTES - len(sample) - 4
    long.write_bytes(sample.replace(b";B[", b"C[" + b"x" * pad + b"];B[", 1))
    assert len(parse_sgf(long.read_bytes()).moves) == 60
    pkg = settings.PACKAGES["cpu"]
    engine = KataGoEngine(pkg.exe, pkg.model, pkg.backend)
    engine.ready = True
    analyze = AsyncMock(return_value=Analysis(1, 0.42, 2, [0.0] * 361))
    engine.analyze = analyze
    main.state.engine.engine = engine
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        # 只测 HTTP 路由处理，关闭启动预热、索引扫描与时钟。
        config = uvicorn.Config(main.app, lifespan="off", log_level="warning", port=port)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                assert thread.is_alive()
                assert time.monotonic() < deadline
                time.sleep(0.01)
            return {
                "os": platform.platform(),
                "python": platform.python_version(),
                "uvicorn": uvicorn.__version__,
                "short": _measure(port, short, analyze),
                "long": _measure(port, long, analyze),
            }
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "backend/src/playgo")
    source = parser.parse_args().source
    with TemporaryDirectory(prefix="playgo-quick-bench-") as tmp:
        target = Path(tmp).resolve()
        package = target / "backend/src/playgo"
        package.mkdir(parents=True)
        shutil.copytree(
            source, package, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__")
        )
        print(json.dumps(_run(target), ensure_ascii=False))
