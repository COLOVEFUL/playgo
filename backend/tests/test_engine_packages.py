"""引擎分包逻辑测试（纯逻辑，不启动真实引擎；目录用 tmp_path 重定向）。

覆盖：下载目录与包注册表一致性、choice.json 读写、缺省选择推导、
候选排序、共享模型、GPU 回落、下载校验、状态视图形状。
"""

import asyncio
import hashlib
import io
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from playgo import downloader, katago, main, settings
from playgo.errors import DownloadError
from playgo.katago import EngineError, EngineManager


@pytest.fixture
def fake_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """把引擎相关目录重定向到 tmp_path 并重建包注册表。"""
    bundled = tmp_path / "bundled"
    downloaded = tmp_path / "downloaded"
    bundled.mkdir()
    downloaded.mkdir()
    monkeypatch.setattr(settings, "ENGINES_DIR", tmp_path)
    monkeypatch.setattr(settings, "BUNDLED_DIR", bundled)
    monkeypatch.setattr(settings, "DOWNLOADED_DIR", downloaded)
    monkeypatch.setattr(settings, "PACKAGES", settings.engine_packages())
    return {"bundled": bundled, "downloaded": downloaded}


def _install(*packages: str) -> None:
    for package in packages:
        for key in settings.PACKAGES[package].items:
            item = downloader._items()[key]
            path = item.get("marker", item["dest"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")


# ── 目录一致性 ──────────────────────────────────────────────


def test_catalog_consistency():
    items = downloader._items()
    for pkg in settings.PACKAGES.values():
        for i in pkg.items:
            assert i in items, f"{pkg.id} 的下载项 {i} 不在目录中"
            assert items[i]["url"]
            assert items[i]["dest"]
            assert items[i]["size_mb"] > 0
            assert len(bytes.fromhex(items[i]["sha256"])) == 32
        assert items[pkg.items[0]]["marker"] == pkg.exe
        assert items[pkg.items[1]]["dest"] == pkg.model
    assert set(downloader.item_ids()) == set(items)


def test_lite_model_item_installed(fake_dirs):
    assert not downloader.installed("lite-model")
    (fake_dirs["downloaded"] / settings.LITE_MODEL_NAME).write_bytes(b"x")
    assert downloader.installed("lite-model")


def test_cpu_upgrade_keeps_offline_install_usable(fake_dirs):
    pkg = settings.PACKAGES["cpu"]
    pkg.exe.parent.mkdir()
    pkg.exe.touch()
    legacy = fake_dirs["downloaded"] / settings.LEGACY_LITE_MODEL_NAME
    legacy.touch()
    mgr = EngineManager()
    mgr.engine = katago.KataGoEngine(pkg.exe, pkg.runtime_model, pkg.backend)
    before = mgr._package_view(pkg)
    assert before["active"]
    assert before["installed"]
    assert before["model"] == legacy.name
    assert [item["id"] for item in before["missing"]] == ["lite-model"]
    pkg.model.touch()
    assert pkg.runtime_model == pkg.model
    assert mgr._package_view(pkg)["missing"] == []
    assert legacy.exists()


# ── choice.json 读写 ────────────────────────────────────────


def test_read_choice_default_when_absent_or_broken(fake_dirs):
    assert katago.read_choice() is None
    (settings.ENGINES_DIR / "choice.json").write_text("{broken", encoding="utf-8")
    assert katago.read_choice() is None
    (settings.ENGINES_DIR / "choice.json").write_text('{"engine": "tpu"}', encoding="utf-8")
    assert katago.read_choice() is None  # 非法值视为未选择


def test_write_read_roundtrip(fake_dirs):
    katago.write_choice("cpu")
    assert katago.read_choice() == "cpu"
    katago.write_choice("gpu")
    assert katago.read_choice() == "gpu"


# ── 缺省选择推导：GPU 装全→gpu（老环境），否则 cpu（全新装机）──


def test_default_choice(fake_dirs):
    assert katago._default_choice() == "cpu"
    _install("cpu")
    assert katago._default_choice() == "cpu"
    _install("gpu")
    assert katago._default_choice() == "gpu"
    _install("transformer")
    assert katago._default_choice() == "transformer"
    _install("tensorrt")
    assert katago._default_choice() == "tensorrt"


# ── 候选排序：选择优先，另一包仅在装全时兜底 ──────────────────


def test_ordered_packages_prefers_selection(fake_dirs):
    _install("cpu", "gpu")
    mgr = EngineManager()
    mgr.selected_id = "cpu"
    assert [p.id for p in mgr._ordered_packages()] == ["cpu", "gpu"]
    mgr.selected_id = "gpu"
    assert [p.id for p in mgr._ordered_packages()] == ["gpu", "cpu"]


def test_ordered_packages_fallback_only_if_installed(fake_dirs):
    _install("cpu")  # 仅 CPU 装全
    mgr = EngineManager()
    mgr.selected_id = "gpu"  # 选中 GPU 但未装 → 只有 CPU 兜底
    assert [p.id for p in mgr._ordered_packages()] == ["gpu", "cpu"]
    mgr.selected_id = "cpu"
    assert [p.id for p in mgr._ordered_packages()] == ["cpu"]


# ── 状态视图 ────────────────────────────────────────────────


def test_package_view_fields(fake_dirs):
    _install("cpu")
    mgr = EngineManager()
    mgr.selected_id = "cpu"
    pkg = settings.PACKAGES["cpu"]
    mgr.engine = katago.KataGoEngine(pkg.exe, pkg.model, pkg.backend)
    view = {p["id"]: p for p in (mgr._package_view(pkg) for pkg in settings.PACKAGES.values())}
    cpu, gpu = view["cpu"], view["gpu"]
    assert cpu["installed"]
    assert cpu["active"]
    assert cpu["missing"] == []
    assert cpu["size_mb"] == 0
    assert not gpu["installed"]
    assert not gpu["active"]
    assert gpu["backend"] == "opencl"
    assert gpu["gpu"] is True
    missing_ids = [m["id"] for m in gpu["missing"]]
    assert missing_ids == ["opencl-exe", "strong-model"]
    assert gpu["size_mb"] == sum(m["size_mb"] for m in gpu["missing"]) > 0


def test_status_shape(fake_dirs):
    mgr = EngineManager()
    st = mgr.status()
    assert st["selected"] == "cpu"
    assert st["engine"] is None
    assert st["available"] is False
    assert [p["id"] for p in st["packages"]] == ["cpu", "gpu", "transformer", "tensorrt"]
    assert "missing" not in st  # 顶层 missing 已由 packages[] 取代


@pytest.mark.parametrize("key", ["cpu", "gpu"])
def test_legacy_exe_is_usable_until_versioned_upgrade(fake_dirs, key):
    pkg = settings.PACKAGES[key]
    old = pkg.exe.parent.parent / pkg.backend / "katago.exe"
    old.parent.mkdir()
    old.write_bytes(b"old")
    pkg.model.touch()
    mgr = EngineManager()
    assert pkg.runtime_exe == old
    assert katago.package_installed(pkg)
    assert [item["id"] for item in mgr._package_view(pkg)["missing"]] == [pkg.items[0]]
    _install(key)
    assert pkg.runtime_exe == pkg.exe
    assert mgr._package_view(pkg)["missing"] == []
    assert old.read_bytes() == b"old"


def test_shared_weights_and_distinct_active_package(fake_dirs):
    _install("gpu", "transformer")
    mgr = EngineManager()
    tf = settings.PACKAGES["transformer"]
    trt = settings.PACKAGES["tensorrt"]
    assert tf.model == trt.model
    assert tf.exe == settings.PACKAGES["gpu"].exe
    assert not katago.package_installed(trt)
    assert [item["id"] for item in mgr._package_view(trt)["missing"]] == [
        "tensorrt-exe",
        "cuda-runtime",
        "tensorrt-libs",
    ]
    _install("tensorrt")
    for key in ("gpu", "transformer", "tensorrt"):
        pkg = settings.PACKAGES[key]
        mgr.engine = katago.KataGoEngine(pkg.exe, pkg.model, pkg.backend)
        assert mgr.engine.is_gpu
        assert mgr.engine.auto_timeout(800) == 126
        assert [p["id"] for p in mgr.status()["packages"] if p["active"]] == [key]


def test_restart_after_download_and_fallback_preserve_choice(fake_dirs, monkeypatch):
    async def start(engine):
        if engine.backend == "tensorrt":
            raise EngineError(code="engine.exited")
        engine.ready = True

    async def scenario():
        _install("cpu")
        mgr = EngineManager()
        await mgr.ensure_started()
        _install("gpu")
        assert (await mgr.restart()).backend == "opencl"
        assert katago.read_choice() is None
        await mgr.select("gpu")
        _install("transformer", "tensorrt")
        assert (await mgr.restart()).model.name == settings.STRONG_MODEL_NAME
        fallback = await mgr.select("tensorrt")
        assert fallback.backend == "opencl"
        assert fallback.model.name == settings.TRANSFORMER_MODEL_NAME
        assert mgr.status()["selected"] == katago.read_choice() == "tensorrt"
        assert [p.id for p in mgr._ordered_packages()] == [
            "tensorrt",
            "transformer",
            "gpu",
            "cpu",
        ]
        await mgr.shutdown()

    monkeypatch.setattr(katago.KataGoEngine, "start", start)
    asyncio.run(scenario())


def test_interrupted_query_does_not_restart_new_engine(fake_dirs, monkeypatch):
    """切换时在途形势请求收到 engine.exited，等待切换结束后直接重试。"""
    started = []

    async def start(engine):
        engine.ready = True
        started.append(engine)

    async def scenario():
        _install("gpu", "tensorrt")
        mgr = EngineManager()
        old = await mgr.select("gpu")
        querying = asyncio.Event()
        interrupted = asyncio.Event()

        async def query(engine):
            if engine is old:
                querying.set()
                await interrupted.wait()
                raise EngineError(code="engine.exited")
            return engine

        async def stop():
            old.ready = False
            interrupted.set()
            await asyncio.sleep(0)

        monkeypatch.setattr(old, "stop", stop)
        request = asyncio.create_task(mgr._retry_on_wedge(query))
        await querying.wait()
        current = await mgr.select("tensorrt")
        assert await request is current
        assert started == [old, current]
        assert current.ready
        await mgr.shutdown()

    monkeypatch.setattr(katago.KataGoEngine, "start", start)
    asyncio.run(scenario())


@pytest.mark.parametrize("switching", [False, True])
def test_shutdown_reaps_starting_engine_without_fallback(fake_dirs, monkeypatch, switching):
    async def scenario():
        _install("cpu", "gpu")
        mgr = EngineManager()
        created = asyncio.Event()
        process = Mock(
            returncode=None, stdout=asyncio.StreamReader(), stderr=asyncio.StreamReader()
        )
        process.wait = AsyncMock(return_value=0)

        async def launch(*args, **kwargs):
            created.set()
            # 退出时可能刚创建子进程，还没拿到进程句柄。
            await asyncio.sleep(0)
            return process

        spawn = AsyncMock(side_effect=launch)
        monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
        task = asyncio.create_task(mgr.select("cpu") if switching else mgr.ensure_started())
        await asyncio.wait_for(created.wait(), 2)
        if switching:
            await asyncio.sleep(0.02)
        await asyncio.wait_for(mgr.shutdown(), 2)
        with pytest.raises(EngineError):
            await task
        with pytest.raises(EngineError):
            await mgr.ensure_started()
        with pytest.raises(EngineError):
            await mgr.restart()
        spawn.assert_awaited_once()
        process.kill.assert_called_once()
        process.wait.assert_awaited_once()
        assert mgr.engine is None

    asyncio.run(scenario())


def test_shutdown_does_not_retry_interrupted_query(fake_dirs, monkeypatch):
    async def scenario():
        _install("cpu")
        mgr = EngineManager()
        pkg = settings.PACKAGES["cpu"]
        engine = mgr.engine = katago.KataGoEngine(pkg.exe, pkg.model, pkg.backend)
        engine.ready = True
        engine.proc = Mock(returncode=None, wait=AsyncMock(), stdin=Mock(drain=AsyncMock()))
        process = engine.proc
        restart = AsyncMock()
        monkeypatch.setattr(mgr, "restart", restart)
        query = asyncio.create_task(mgr.analyze([], to_move=1, max_visits=50))
        await asyncio.sleep(0)
        assert engine._pending
        await mgr.shutdown()
        await mgr.shutdown()
        with pytest.raises(EngineError):
            await query
        process.kill.assert_called_once()
        process.wait.assert_awaited_once()
        restart.assert_not_awaited()

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["length", "sha256", "marker", None])
def test_verified_download_only_publishes_complete_engine(fake_dirs, monkeypatch, failure):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        if failure != "marker":
            archive.writestr("katago.exe", b"new")
        archive.writestr("analysis_example.cfg", b"config")
    data = buf.getvalue()
    items = downloader._items()
    item = items["opencl-exe"]
    if failure != "sha256":
        item["sha256"] = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(downloader, "_items", lambda: items)

    class Response(io.BytesIO):
        def __init__(self):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data) + int(failure == "length"))}

    monkeypatch.setattr(downloader.urllib.request, "urlopen", lambda *_a, **_kw: Response())
    events = []
    if failure:
        with pytest.raises(DownloadError):
            downloader._download_one("opencl-exe", events.append)
        assert events[-1]["error"]["code"] == "download.integrity"
        assert not item["extract_to"].exists()
    else:
        downloader._download_one("opencl-exe", events.append)
        assert item["marker"].read_bytes() == b"new"
        assert events[-1]["phase"] == "done"
    assert not list(fake_dirs["downloaded"].glob("*.part"))


def test_automatic_engine_replacement_notifies_clients(fake_dirs, monkeypatch):
    async def start(engine):
        engine.ready = True

    async def run():
        _install("cpu")
        _install("gpu")
        mgr = EngineManager()
        mgr.selected_id = "gpu"
        app = main.AppState(engine=mgr)
        app.broadcast = AsyncMock()
        first = await mgr.ensure_started()
        first.analyze = AsyncMock(side_effect=EngineError(code="engine.analyze_timeout"))
        monkeypatch.setattr(katago, "_default_choice", lambda: "cpu")
        second = katago.Analysis(1, 0.2, 0, [-0.5] * 81)
        monkeypatch.setattr(katago.KataGoEngine, "analyze", AsyncMock(return_value=second))
        app.hints.cache[(first,)] = {"visits": 900}
        assert await mgr.analyze([], to_move=1, size=9, max_visits=80) is second
        assert not app.hints.cache
        app.broadcast.assert_awaited_once()
        msg = app.broadcast.await_args.args[0]
        assert msg["type"] == "engine_restarted"
        assert msg["engine"]["engine"]["backend"] == "eigen"
        assert msg["engine"]["engine"]["engine_id"] != first.instance_id

    monkeypatch.setattr(katago.KataGoEngine, "start", start)
    asyncio.run(run())
