"""引擎/模型按需下载（带进度回调，zip 自动解压）。"""

from __future__ import annotations

import asyncio
import hashlib
import shutil
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

from playgo import settings
from playgo.errors import DownloadError

ProgressCb = Callable[[dict], None]


def _engine_zip(backend: str, build: str, size_mb: int, sha256: str) -> dict:
    folder = settings.engine_dir(backend)
    filename = f"katago-{settings.KATAGO_VERSION}-{build}-windows-x64.zip"
    return {
        "url": f"{settings.KATAGO_RELEASE}/{filename}",
        "kind": "zip",
        "dest": folder.parent / filename,
        "extract_to": folder,
        "marker": folder / "katago.exe",
        "size_mb": size_mb,
        "sha256": sha256,
    }


def _items() -> dict[str, dict]:
    trt, cuda = settings.nvidia_dirs()
    return {
        "transformer-model": {
            "url": settings.URL_TRANSFORMER_MODEL,
            "kind": "file",
            "dest": settings.DOWNLOADED_DIR / settings.TRANSFORMER_MODEL_NAME,
            "size_mb": 250,
            "sha256": "66e647ecf7d62e3c87bc24e4519f04d77199298eb87970b08ee15485b6ceacba",
        },
        "human-model": {
            "url": settings.URL_HUMAN_MODEL,
            "kind": "file",
            "dest": settings.DOWNLOADED_DIR / settings.HUMAN_MODEL_NAME,
            "size_mb": 95,
            "sha256": "637746e44f0efe00ad1245a50aa9bbf0716efe364c43965ead97bd6835d84ab5",
        },
        "strong-model": {
            "url": settings.URL_STRONG_MODEL,
            "kind": "file",
            "dest": settings.DOWNLOADED_DIR / settings.STRONG_MODEL_NAME,
            "size_mb": 94,
            "sha256": "9d7a6afed8ff5b74894727e156f04f0cd36060a24824892008fbb6e0cba51f1d",
        },
        "lite-model": {
            "url": settings.URL_LITE_MODEL,
            "kind": "file",
            "dest": settings.DOWNLOADED_DIR / settings.LITE_MODEL_NAME,
            "size_mb": 11,
            "sha256": "1a8e05a4ea3fca20dab79410cbb566c760767fcdd2fa0b701cfe259a84cc8b04",
        },
        "opencl-exe": _engine_zip(
            "opencl",
            "opencl",
            6,
            "8feaa326687b3e77e0f41be187c722ba4e71c38d492f8bd40ebaf6679d6d13eb",
        ),
        "eigen-exe": _engine_zip(
            "eigen",
            "eigen",
            6,
            "8569413978595f8d5f4fa9be9a87fc279e9dd41a498d382dca6b38535a04d7d8",
        ),
        "tensorrt-exe": _engine_zip(
            "tensorrt",
            "trt10.16.1-cuda13.2",
            9,
            "101df645141340e9689ef9a8d79788544b07c98fefbf59fe9f20d2d84527fd67",
        ),
        # 官方 Windows wheel 是 ZIP。只在应用目录解压，保留许可，不装入 Python 环境。
        "tensorrt-libs": {
            "url": (
                "https://pypi.nvidia.com/tensorrt-cu13-libs/"
                "tensorrt_cu13_libs-10.16.1.11-py3-none-win_amd64.whl"
            ),
            "kind": "zip",
            "dest": settings.DOWNLOADED_DIR / "tensorrt-libs.whl",
            "extract_to": settings.DOWNLOADED_DIR / settings.TENSORRT_FOLDER,
            "marker": trt / "nvinfer_10.dll",
            "size_mb": 1823,
            "sha256": "96262c3e8c64a45abd29aa3482d99480fac6845bd420b6de125699bb1ae365ff",
        },
        "cuda-runtime": {
            "url": (
                "https://files.pythonhosted.org/packages/1f/7f/"
                "0849696e8ea074fd6c30864a235ab232683c71cb8e6a88186d48fc62120f/"
                "nvidia_cuda_runtime-13.2.86-py3-none-win_amd64.whl"
            ),
            "kind": "zip",
            "dest": settings.DOWNLOADED_DIR / "cuda-runtime.whl",
            "extract_to": settings.DOWNLOADED_DIR / settings.CUDA_FOLDER,
            "marker": cuda / "cudart64_13.dll",
            "size_mb": 3,
            "sha256": "b26f5dd86e67f0eb404ae679185e1c49fe546fa9a47b32dee31312f65ccfe764",
        },
    }


def item_ids() -> list[str]:
    """全部可下载项 id（状态接口遍历用）。"""
    return list(_items())


def item_size(id_: str) -> int:
    """下载项体积（MB，供前端展示）。"""
    return int(_items()[id_]["size_mb"])


def installed(id_: str) -> bool:
    item = _items()[id_]
    return Path(item.get("marker", item["dest"])).is_file()


def _verify_download(item: dict, total: int, got: int, sha256: str) -> None:
    if (total and got != total) or sha256 != item["sha256"]:
        raise DownloadError(code="download.integrity")


def _install_archive(item: dict, archive: Path) -> None:
    """整包校验解压完再发布，避免启动读到一半的 DLL 或配置。"""
    target = Path(item["extract_to"])
    marker = Path(item["marker"]).relative_to(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        folder = Path(staging) / "files"
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
        if not (folder / marker).is_file():
            raise DownloadError(code="download.integrity")
        if target.exists():
            # 仅修复缺失标志文件的残缺安装，标志最后写入。
            (folder / marker).rename(Path(staging) / "marker")
            shutil.copytree(folder, target, dirs_exist_ok=True)
            (Path(staging) / "marker").replace(target / marker)
        else:
            folder.rename(target)


def _download_one(id_: str, cb: ProgressCb | None) -> None:
    item = _items()[id_]
    dest = Path(item["dest"])
    if installed(id_):
        cb and cb({"id": id_, "phase": "done", "pct": 100})
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    t0 = time.monotonic()
    last_report = 0.0
    digest = hashlib.sha256()
    try:
        req = urllib.request.Request(item["url"], headers={"User-Agent": "PlayGo/0.1"})
        with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                now = time.monotonic()
                if cb and total and (now - last_report >= 0.2 or got == total):
                    last_report = now
                    speed = got / max(now - t0, 0.1) / 1024
                    cb(
                        {
                            "id": id_,
                            "phase": "downloading",
                            "pct": round(got / total * 100, 1),
                            "got_mb": round(got / 1048576, 1),
                            "total_mb": round(total / 1048576, 1),
                            "speed_kbps": round(speed),
                        }
                    )
        _verify_download(item, total, got, digest.hexdigest())
        if item["kind"] == "zip":
            cb and cb({"id": id_, "phase": "extracting", "pct": 100})
            _install_archive(item, tmp)
            tmp.unlink()
        else:
            tmp.replace(dest)
        cb and cb({"id": id_, "phase": "done", "pct": 100})
    except Exception as e:
        tmp.unlink(missing_ok=True)
        cb and cb(
            {
                "id": id_,
                "phase": "error",
                "error": {"code": e.code, "args": e.params}
                if isinstance(e, DownloadError)
                else {"code": "download.failed", "args": {"detail": str(e)}},
            }
        )
        raise


class DownloadManager:
    def __init__(self) -> None:
        self.active_ids: set[str] = set()
        self.task: asyncio.Task | None = None

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self, ids: list[str], cb: ProgressCb) -> None:
        if self.busy:
            msg = "已有下载任务进行中"
            raise DownloadError(msg, code="download.busy")
        valid = [i for i in ids if i in _items()]
        if not valid:
            msg = "没有可下载项"
            raise DownloadError(msg, code="download.no_items")
        self.active_ids = set(valid)

        async def _run() -> None:
            try:
                for id_ in valid:
                    await asyncio.to_thread(_download_one, id_, cb)
            finally:
                self.active_ids.clear()

        self.task = asyncio.create_task(_run())
