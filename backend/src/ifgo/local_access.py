"""本机请求的来源校验与服务全寿命棋谱写锁。"""

from __future__ import annotations

import os
import re
import shutil
import sys
from contextlib import contextmanager
from tempfile import TemporaryFile
from typing import TYPE_CHECKING

from starlette.datastructures import Headers

from ifgo.data_home import RECORD_LOCK

if TYPE_CHECKING:
    from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

MIN_SPACE = 8 * 1024 * 1024


def trusted(scope: dict) -> bool:
    headers = Headers(scope=scope)
    hosts = headers.getlist("host")
    origins = headers.getlist("origin")
    peer = scope.get("client")
    if not peer or peer[0] not in {"127.0.0.1", "::1"} or len(hosts) != 1 or len(origins) != 1:
        return False
    host = hosts[0].lower()
    if not re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?", host):
        return False
    scheme = "https" if scope.get("scheme") in {"https", "wss"} else "http"
    return (
        origins[0].lower() == f"{scheme}://{host}" and headers.get("sec-fetch-site") != "cross-site"
    )


@contextmanager
def exclusive(root: Path, *, minimum: int = MIN_SPACE):
    """先获取操作系统锁，再探测空间与写盘。不删除锁文件，避免换 inode。"""
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = root / RECORD_LOCK
    if lock.is_symlink() or lock.resolve() != lock:
        msg = "棋谱锁文件路径异常"
        raise OSError(msg)
    with lock.open("a+b") as handle:
        handle.seek(0)
        try:
            if sys.platform == "win32":
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            msg = "棋谱目录正在使用，请保存并退出原服务或切换数据目录"
            raise OSError(msg) from exc
        if shutil.disk_usage(root).free < minimum:
            msg = "棋谱目录所在磁盘空间不足"
            raise OSError(msg)
        with TemporaryFile(dir=root) as probe:
            probe.write(b"IfGo")
            probe.flush()
            os.fsync(probe.fileno())
        yield
