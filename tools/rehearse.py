"""本机 Windows 普通权限验收，两份独立构建、独立测试数据和真实 CPU 引擎。"""

import argparse
import ctypes
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

from launch import verify
from package_app import build

HTTP = build_opener(ProxyHandler({}))


def wait(query, seconds=55):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = query()
        if result:
            return result
        time.sleep(0.2)
    raise TimeoutError("等候服务或分析超时")


def start_args(folder, port, *args):
    return [str(folder / "start.bat"), "--no-browser", "--port", str(port), *args]


def execute(folder, port, env, *args, success=True):
    result = subprocess.run(
        start_args(folder, port, *args),
        env=env,
        cwd=folder,
        # 首次托管 Python 下载可能较久。由 uv 处理网络重试，等批处理及其安装子进程返回。
        timeout=None if "--prepare" in args else 180,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    text = result.stdout.decode("utf-8", errors="replace")
    if (result.returncode == 0) != success:
        raise RuntimeError(text[-2000:])
    return text


@contextmanager
def service(folder, port, env):
    identity = verify(folder)
    url = f"http://127.0.0.1:{port}"
    stamp = identity["build"] + "/" + str(identity["protocol"])
    env = {
        **env,
        "UV_OFFLINE": "1",
        "PIP_NO_INDEX": "1",
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "UV_PYTHON_DOWNLOADS": "never",
    }
    log = folder.parent / (folder.name + ".log")

    def call(path="state", data=None, version=stamp):
        body = json.dumps(data).encode() if data is not None else None
        req = Request(
            url + "/api/" + path,
            data=body,
            headers={"Origin": url, "Content-Type": "application/json", "X-PlayGo-Build": version},
        )
        with HTTP.open(req, timeout=15) as response:
            return json.load(response)

    with log.open("ab") as stream:
        app = subprocess.Popen(
            start_args(folder, port, "--offline"),
            cwd=folder,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )

        def ready():
            if app.poll() is not None:
                raise RuntimeError(log.read_text("utf-8", errors="replace")[-1600:])
            try:
                if call("build") != identity:
                    raise RuntimeError("端口被其他服务占用")
                return call()["engine"]["available"]
            except OSError:
                return False

        try:
            wait(ready)
            assert call()["engine"]["engine"]["backend"] == "eigen"
            print("CPU", identity["build"], "启动器 PID", app.pid, flush=True)
            yield call
        finally:
            if app.poll() is None:
                try:
                    if call("build") == identity:
                        call("app/exit", {"revision": call()["session"]["revision"]})
                except OSError:
                    pass
                assert app.wait(20) == 0
    verify(folder)


def exercise(root, cold):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    home = root / "独立 用户"
    first = build(root / "旧 版本")
    second = build(root / "新 版本")
    env = {**os.environ, "PLAYGO_HOME": str(home), "PYTHONUTF8": "1"}
    if cold:
        env["UV_CACHE_DIR"] = str(root / "空缓存")
    for package in (first, second):
        execute(package, port, env, "--prepare")
    # 两个包所在目录不同，使用同一绝对根及等价的相对写法。
    relative = {**env, "PLAYGO_HOME": os.path.relpath(home, first)}
    print("准备完成，后续按离线模式运行", flush=True)
    with service(first, port, relative) as call:
        execute(first, port, relative, "--offline", "--backup", success=False)
        assert "复用" in execute(first, port, env, "--offline")
        assert "占用" in execute(second, port, env, "--offline", success=False)
        try:
            call("game/new", {"size": 19}, version="stale/1")
            raise AssertionError("接受了过期写入")
        except HTTPError as exc:
            assert exc.code == 409
        assert call()["game"] is None
        call("game/new", {"size": 9, "mode": "ai", "difficulty": "10k", "ai_style": "rank"})
        call("game/move", {"point": 40, "revision": call()["session"]["revision"]})
        wait(lambda: len(call()["game"]["moves"]) >= 2)
        call("game/resign", {"color": 1, "revision": call()["session"]["revision"]})
        file = call()["game"]["saved_file"]
        detail = call("records/" + quote(file))
        query = {"file": file, "record_version": detail["record_version"]}
        job = call("review/analyze", query)["job"]
        assert job["total"] == len(detail["moves"]) + 1

        def complete():
            snap = call(
                "review/snapshot?file=" + quote(file) + "&record_version=" + query["record_version"]
            )["job"]
            assert snap["job_id"] == job["job_id"]
            assert snap["status"] != "error", snap
            return snap["status"] == "done"

        wait(complete, 90)
        assert len(call("records/" + quote(file))["analysis"]["positions"]) == job["total"]
        call("game/new", {"size": 13})
        call("game/move", {"point": 0, "revision": call()["session"]["revision"]})
        saved = call()["game"]["id"]
        call(
            "session/takeover",
            {**query, "moves": 1, "decision": "suspend", "revision": call()["session"]["revision"]},
        )
        trial = call()["game"]["id"]
    records = home / "records"
    snapshot = root / "备份"
    shutil.copytree(records, snapshot)
    execute(first, port, relative, "--offline", "--backup")
    archive = next((home / "backups").glob("*/manifest.json")).parent
    assert (archive / "records" / file).read_bytes() == (records / file).read_bytes()
    verify(first)
    execute(first, port, relative, "--offline", "--check-backup", str(archive))
    restored = root / "选择恢复"
    execute(
        first,
        port,
        env,
        "--offline",
        "--restore",
        str(archive),
        "--target",
        str(restored),
        "--only",
        "records",
    )
    assert (restored / "records" / file).read_bytes() == (records / file).read_bytes()
    assert not (restored / "records/.unfinished.json").exists()
    optional = home / "engines/downloaded/test-optional.txt"
    optional.write_text("keep", "utf-8")
    with service(second, port, env) as call:
        assert len(list((home / "backups").glob("*/manifest.json"))) >= 2
        info = call()["session"]
        assert info["paused"]["id"] == saved and info["trials"][0]["id"] == trial
        call("game/restore", {"revision": info["revision"]})
        assert call()["game"]["last_move"] == 0
        call("game/move", {"point": 1, "revision": call()["session"]["revision"]})
    damaged = second / "frontend/dist/index.html"
    original = damaged.read_bytes()
    damaged.write_bytes(b"broken")
    assert "frontend/dist/index.html" in execute(second, port, env, "--offline", success=False)
    damaged.write_bytes(original)
    with service(first, port, env) as call:
        info = call()["session"]
        assert info["paused"]["id"] == saved
        call("game/restore", {"revision": info["revision"]})
        assert [m["point"] for m in call()["game"]["moves"]] == [0, 1]
        assert call("records/" + quote(file))["record_version"] == query["record_version"]
    assert optional.read_text("utf-8") == "keep"
    assert (snapshot / file).read_bytes() == (records / file).read_bytes()
    assert len(list(records.rglob("*.sgf"))) == 1
    print("通过 CPU 应手、终局、整谱、双启动、跨版拒写、暂停、试下、升级及损坏后回退")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cold", action="store_true")
    parser.add_argument(
        "--keep-on-failure", action="store_true", help="失败时保留本轮独立目录、日志和测试数据"
    )
    options = parser.parse_args()
    print("Windows 管理员权限", bool(ctypes.windll.shell32.IsUserAnAdmin()))
    with tempfile.TemporaryDirectory(prefix="弈 PlayGo ") as tmp:
        try:
            exercise(Path(tmp), options.cold)
        except Exception:
            if options.keep_on_failure:
                diagnostics = Path(tempfile.mkdtemp(prefix="playgo-failure-")) / "run"
                shutil.copytree(
                    tmp,
                    diagnostics,
                    ignore=shutil.ignore_patterns(".venv", "空缓存", "node_modules"),
                )
                print("已保存失败现场", diagnostics)
            raise
