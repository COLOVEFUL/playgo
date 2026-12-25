"""单实例棋谱索引。工作线程负责文件读取和重放，主循环只接收小批量摘要。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from typing import TYPE_CHECKING
from uuid import uuid4

from playgo import runtime
from playgo.errors import RecordError
from playgo.review_cache import read_analysis, review_opening
from playgo.sgf import parse_sgf

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger(__name__)
BATCH = 30
REFRESH_SECONDS = 4
FORMAT = 1


def _inventory(root: Path) -> list[tuple[str, list[int]]]:
    files = []
    directories = {root: True}
    for path in root.rglob("*.[sS][gG][fF]"):
        try:
            if path.parent not in directories:
                directories[path.parent] = path.parent.resolve().is_relative_to(root)
            if not directories[path.parent] or path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            cache = path.with_suffix(".analysis.json")
            stamp = cache.stat().st_mtime_ns if cache.is_file() else 0
            sig = [stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns, stamp]
            files.append((path.relative_to(root).as_posix(), sig))
        except OSError:
            continue
    return sorted(files, key=lambda pair: (pair[1][0], pair[0]), reverse=True)


def _analyzed(path: Path, version: str, opening: dict | None, item: dict) -> bool:
    data = read_analysis(path, opening, item["size"], item["moves"] + 1, key=item["file"])
    return bool(
        data
        and data.get("record_version") == version
        and data.get("pick_version") == 2
        and type(data.get("visits")) is int
        and data["visits"] > 0
        and data.get("model")
        and data.get("backend")
    )


def _read_batch(root: Path, batch: list, existing: dict, verify: bool) -> dict:
    result = {}
    for name, sig in batch:
        old = existing.get(name)
        if not verify and old and old["sig"] == sig:
            result[name] = old
            continue
        path = root / name
        digest = ""
        opening = None
        try:
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if old and old["version"] == digest and old["item"]:
                item = old["item"]
                opening = old["opening"]
            else:
                g = parse_sgf(raw)
                opening = review_opening(g)
                item = {
                    "file": name,
                    "date": g.date,
                    "black": g.black_name,
                    "white": g.white_name,
                    "result": g.result,
                    "moves": len(g.moves),
                    "size": g.size,
                    "komi": g.komi,
                }
            item = {**item, "analyzed": bool(sig[3]) and _analyzed(path, digest, opening, item)}
        except (OSError, ValueError, LookupError, OverflowError, RecordError, RecursionError):
            item = None
        result[name] = {"sig": sig, "version": digest, "item": item, "opening": opening}
    return result


def _read_index(path: Path) -> dict:
    try:
        data = json.loads(path.read_bytes())
        encoded = data["body"].encode("utf-8")
        if data["format"] == FORMAT and hashlib.sha256(encoded).hexdigest() == data["digest"]:
            parsed = json.loads(encoded)
            return parsed if isinstance(parsed, dict) else {}
    except (OSError, KeyError, TypeError, AttributeError, ValueError, RecursionError):
        pass
    return {}


def _read_views(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = _read_index(path)
    views = data.get("views")
    if not isinstance(views, dict):
        # 保存损坏原件，避免下一次游标更新覆盖唯一副本。
        path.rename(path.with_name(f".record-views-{uuid4().hex}.bad"))
        return {}
    return views


def _write_index(path: Path, snapshot: dict) -> None:
    body = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    tmp = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        tmp.write_text(
            json.dumps(
                {
                    "format": FORMAT,
                    "body": body,
                    "digest": hashlib.sha256(body.encode()).hexdigest(),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class RecordIndex:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.path = self.root / ".record-index.json"
        self.views_path = self.root / ".record-views.json"
        self._views_changed = False
        self._entries_changed = False
        self.view_error = False
        self.entries: dict[str, dict] = {}
        self.views: dict[str, dict] = {}
        self.rows: list[dict] = []
        self.task: asyncio.Task | None = None
        self.first = asyncio.Event()
        self.scanned = self.found = self.invalid = 0
        self.revision = 0
        self.last = 0.0
        self.loaded = self._scan_failed = self._write_failed = False
        self._again = self._verify = False
        self._changed = False
        self._writer: asyncio.Task | None = None

    @property
    def failed(self) -> bool:
        return self._scan_failed or self._write_failed or self.view_error

    def start(self, *, force: bool = False, verify: bool = False) -> None:
        if self.task and not self.task.done():
            self._again |= force
            self._verify |= verify
            return
        if not force and self.loaded and time.monotonic() - self.last < REFRESH_SECONDS:
            return
        self._verify = verify
        self.task = asyncio.create_task(self._refresh())

    async def _refresh(self) -> None:
        try:
            if not self.loaded:
                cached = await asyncio.to_thread(_read_index, self.path)
                # 旧索引没有开局指纹，重新建立元数据但保留已记录的续看位置。
                self.entries = {
                    k: v for k, v in cached.get("entries", {}).items() if "opening" in v
                }
                existing = await asyncio.to_thread(_read_views, self.views_path)
                legacy = cached.get("views", {})
                if not isinstance(legacy, dict):
                    legacy = {}
                self.views = {
                    k: v
                    for k, v in {**legacy, **existing, **self.views}.items()
                    if isinstance(v, dict)
                    and type(v.get("cursor")) is int
                    and v["cursor"] >= 0
                    and type(v.get("time")) is int
                    and isinstance(v.get("version"), str)
                }
                self.loaded = True
                if legacy:
                    # 新文件成功写盘前保留原索引中的用户记录。
                    self._views_changed = True
                    self._save()
            while True:
                verify = self._verify
                self._again = self._verify = False
                await self._scan(verify)
                if not self._again:
                    break
            self._scan_failed = False
        except (OSError, ValueError):
            log.exception("更新棋谱索引失败")
            self._scan_failed = True
        finally:
            self.first.set()
            self.last = time.monotonic()

    async def _scan(self, verify: bool) -> None:
        files = await asyncio.to_thread(_inventory, self.root)
        self.found = len(files)
        self.scanned = 0
        names = {name for name, _ in files}
        dirty = set(self.entries) != names
        self.entries = {k: v for k, v in self.entries.items() if k in names}
        # 移动或暂时离线的原谱仍有个人记录，只在显示时核对来源。
        files.sort(
            key=lambda p: max(p[1][0], self.views.get(p[0], {}).get("time", 0)), reverse=True
        )
        pending = [
            (name, sig)
            for name, sig in files
            if verify or name not in self.entries or self.entries[name]["sig"] != sig
        ]
        self.scanned = self.found - len(pending)
        # 同名被替换时，等待新版本校验，不能展示上次的进度。
        previous = self.entries.copy()
        for name, sig in pending:
            if name in previous and previous[name]["sig"][:3] != sig[:3]:
                self.entries.pop(name, None)
        if not self.rows or dirty or pending:
            self._publish()
        for i in range(0, len(pending), BATCH):
            chunk = await asyncio.to_thread(
                _read_batch, self.root, pending[i : i + BATCH], previous, verify
            )
            dirty |= any(previous.get(name) != row for name, row in chunk.items())
            self.entries.update(chunk)
            self.scanned += len(chunk)
            if i == 0 or i % (BATCH * 6) == 0:
                self._publish()
        if dirty or pending:
            self._publish()
        if dirty or self._write_failed or self.view_error:
            self._save()

    def _publish(self) -> None:
        ordered = []
        self.invalid = 0
        for name, entry in self.entries.items():
            if not entry["item"]:
                self.invalid += 1
                continue
            item = entry["item"]
            view = self.views.get(name, {})
            if view.get("version") != entry["version"] or view.get("cursor", 0) > item["moves"]:
                view = {}
            recent = max(entry["sig"][0], view.get("time", 0))
            ordered.append(
                (
                    recent,
                    name,
                    {**item, "cursor": view.get("cursor"), "record_version": entry["version"]},
                )
            )
        self.rows = [x[2] for x in sorted(ordered, reverse=True)]
        self.revision += 1
        if len(self.rows) >= BATCH:
            self.first.set()

    def remember(self, file: str, version: str, cursor: int) -> bool:
        entry = self.entries.get(file)
        if (
            entry
            and entry["item"]
            and version == entry["version"]
            and 0 <= cursor <= entry["item"]["moves"]
        ):
            self.views[file] = {"version": version, "cursor": cursor, "time": time.time_ns()}
            self._publish()
            self._views_changed = True
            self._save(entries=False)
            return True
        return False

    def _save(self, *, entries: bool = True) -> None:
        self._entries_changed |= entries
        self._changed = True
        if self._writer is None or self._writer.done():
            self._writer = asyncio.create_task(self._persist())

    async def _persist(self) -> None:
        while self._changed:
            self._changed = False
            if self._views_changed or self.view_error:
                self._views_changed = False
                try:
                    await asyncio.to_thread(
                        _write_index, self.views_path, {"views": self.views.copy()}
                    )
                except OSError:
                    self.view_error = True
                    log.exception("续看位置尚未写盘")
                    continue
                self.view_error = False
            if self._entries_changed or self._write_failed:
                self._entries_changed = False
                try:
                    await asyncio.to_thread(
                        _write_index, self.path, {"entries": self.entries.copy()}
                    )
                except OSError:
                    log.exception("棋谱索引只在内存中可用")
                    self._write_failed = True
                else:
                    self._write_failed = False

    async def flush(self):
        if self._writer:
            await asyncio.shield(self._writer)

    async def close(self, *, cancel_scan: bool = False) -> None:
        if self.task:
            if cancel_scan and not self.task.done():
                # 大库无需扫完才能退出，已提交的游标仍由写入任务落盘。
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            else:
                await self.task
        if self._writer:
            await self._writer

    def page(self, offset: int, limit: int, jobs: dict) -> dict:
        items = []
        for row in self.rows[offset : offset + limit]:
            job = jobs.get(row["file"], {})
            status = job.get("status") if job.get("version") == row["record_version"] else None
            if status == "done" and not row["analyzed"]:
                status = None
            items.append(
                {**row, "analysis_status": status or ("done" if row["analyzed"] else "none")}
            )
        return {
            "items": items,
            "total": len(self.rows),
            "invalid": self.invalid,
            "scanned": self.scanned,
            "found": self.found,
            "revision": self.revision,
            "scanning": self.task is not None and not self.task.done(),
            "error": self.failed,
        }


def library_index() -> RecordIndex:
    local = runtime.current_state()
    if local.library is None or local.library.root != runtime.records_dir():
        local.library = RecordIndex(runtime.records_dir())
    return local.library
