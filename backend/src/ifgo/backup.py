"""本地数据备份、离线校验与选择恢复。清单路径只做比对，不用于拼接目标。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ifgo import settings
from ifgo.data_home import RECORD_LOCK
from ifgo.library import _read_index, _write_index
from ifgo.local_access import exclusive

PARTS = ("records", "saves", "settings")
SAVES = {".unfinished.json", ".pending-result", ".trials.json"}
MANIFEST = "manifest.json"


def _digest(path: Path) -> dict:
    with path.open("rb") as stream:
        return {
            "bytes": os.fstat(stream.fileno()).st_size,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
        }


def _safe(path: Path) -> None:
    info = path.lstat()
    if (
        path.is_symlink()
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        msg = f"不能备份或恢复链接 {path.name}"
        raise ValueError(msg)


def _files(folder: Path):
    _safe(folder)
    for path in folder.iterdir():
        _safe(path)
        if path.is_dir():
            yield from _files(path)
        elif path.is_file():
            yield path


def _part(name: str) -> str | None:
    if name == "engines/choice.json":
        return "settings"
    if name.startswith("records/"):
        if name.lower().endswith(".sgf") or name == "records/.record-views.json":
            return "records"
        if name[8:] in SAVES or name.endswith(".bad"):
            return "saves"
    return None


def _inventory(folder: Path):
    result = {}
    for path in _files(folder):
        key = path.relative_to(folder).as_posix()
        if key == MANIFEST:
            continue
        if not _part(key):
            msg = f"备份中有未知文件 {key}"
            raise ValueError(msg)
        result[key] = _digest(path)
    return result


def verify(folder: Path) -> dict:
    _safe(folder)
    manifest = folder / MANIFEST
    _safe(manifest)
    data = json.loads(manifest.read_bytes())
    if (
        not isinstance(data, dict)
        or data.get("format") != 1
        or data.get("files") != _inventory(folder)
    ):
        msg = "备份不完整或摘要不匹配"
        raise ValueError(msg)
    return data["files"]


def _copy(source: Path, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    if _digest(source) != _digest(dest):
        msg = f"复制后校验失败 {dest.name}"
        raise OSError(msg)


def _snapshot(records: Path, choice: Path, output: Path) -> Path:
    if output.resolve().is_relative_to(records.resolve()):
        msg = "备份位置必须在棋谱目录之外"
        raise ValueError(msg)
    output.mkdir(parents=True, exist_ok=True)
    dest = output / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8])
    with TemporaryDirectory(dir=output, prefix=".preparing-") as tmp:
        stage = Path(tmp) / "snapshot"
        stage.mkdir()
        for path in _files(records):
            rel = Path("records") / path.relative_to(records)
            if _part(rel.as_posix()):
                _copy(path, stage / rel)
        # 首次升级时可能尚未分离用户游标。
        views = stage / "records/.record-views.json"
        if not views.exists():
            old = _read_index(records / ".record-index.json").get("views")
            if old:
                views.parent.mkdir(exist_ok=True)
                _write_index(views, {"views": old})
        if choice.exists():
            _safe(choice.parent)
            _safe(choice)
            _copy(choice, stage / "engines/choice.json")
        manifest = {"format": 1, "build": settings.BUILD_ID, "files": _inventory(stage)}
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
        verify(stage)
        stage.rename(dest)
    return dest


def backup(records: Path, choice: Path, output: Path) -> Path:
    with exclusive(records, minimum=0):
        return _snapshot(records, choice, output)


def restore(folder: Path, target: Path, parts: tuple[str, ...] = PARTS) -> Path:
    if (
        not parts
        or not set(parts).issubset(PARTS)
        or target.exists()
        or target.is_symlink()
        or target.resolve().is_relative_to(folder.resolve())
    ):
        msg = "请指定有效数据类别及不存在的新目录"
        raise ValueError(msg)
    entries = verify(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent, prefix=".restore-") as tmp:
        stage = Path(tmp) / "data"
        stage.mkdir()
        for path in _files(folder):
            rel = path.relative_to(folder)
            if _part(rel.as_posix()) in parts:
                _copy(path, stage / rel)
        expected = {k: v for k, v in entries.items() if _part(k) in parts}
        if target.exists() or expected != _inventory(stage):
            msg = "目标已存在或恢复校验失败"
            raise ValueError(msg)
        stage.rename(target)
    return target


def prepare_upgrade(records: Path, choice: Path, home: Path) -> None:
    marker = home / ".prepared-build"
    with exclusive(records):
        if marker.is_file() and marker.read_text("utf-8") == settings.BUILD_ID:
            return
        if choice.exists() or any(p.name != RECORD_LOCK for p in records.iterdir()):
            print("升级前备份", _snapshot(records, choice, home / "backups"))
        tmp = marker.with_name(f".prepared-{uuid4().hex}.tmp")
        tmp.write_text(settings.BUILD_ID, encoding="utf-8")
        tmp.replace(marker)


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", action="store_true")
    group.add_argument("--check-backup", type=Path)
    group.add_argument("--restore", type=Path)
    group.add_argument("--upgrade", action="store_true")
    parser.add_argument("--target", type=Path)
    parser.add_argument("--only", nargs="+", choices=PARTS)
    args = parser.parse_args()
    root = settings.RECORDS_DIR
    choice = settings.ENGINES_DIR / "choice.json"
    if args.check_backup:
        print("已核对文件数", len(verify(args.check_backup)))
    elif args.restore:
        if not args.target or args.target.resolve().is_relative_to(root.resolve()):
            parser.error("请用 --target 指定原棋谱目录外的新数据目录")
        print("已恢复至", restore(args.restore, args.target, tuple(args.only or PARTS)))
    elif args.upgrade:
        prepare_upgrade(root, choice, settings.HOME)
    else:
        print("备份已保存", backup(root, choice, settings.HOME / "backups"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"[IfGo] {exc}")
