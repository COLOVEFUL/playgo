"""统一库内路径、SGF 原始版本和分析读取边界。"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from fastapi import HTTPException

from playgo import runtime
from playgo.errors import RecordError, err_detail
from playgo.review_cache import read_analysis, review_opening
from playgo.sgf import SgfGame, parse_sgf

if TYPE_CHECKING:
    from pathlib import Path


def _record_path(file_path: str) -> Path:
    """校验真实文件，并合并相对路径里的分隔符和点目录。"""
    folder = runtime.records_dir().resolve()
    f = (folder / file_path.replace("\\", "/")).resolve()
    if not f.is_relative_to(folder) or not f.is_file() or f.suffix.lower() != ".sgf":
        raise HTTPException(404, err_detail("record.not_found"))
    return f


def _record_key(path: Path) -> str:
    return path.relative_to(runtime.records_dir().resolve()).as_posix()


def _read_record(file_path: str) -> tuple[bytes, Path, str]:
    f = _record_path(file_path)
    try:
        raw = f.read_bytes()
    except OSError as exc:
        raise HTTPException(404, err_detail("record.not_found")) from exc
    return raw, f, hashlib.sha256(raw).hexdigest()


def _parse_record(raw: bytes) -> SgfGame:
    try:
        return parse_sgf(raw)
    except RecordError as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    except (ValueError, LookupError) as exc:
        raise HTTPException(400, err_detail("record.invalid_sgf")) from exc


def _load_record(file_path: str) -> tuple[SgfGame, Path, str]:
    raw, path, version = _read_record(file_path)
    return _parse_record(raw), path, version


def _read_review_analysis(f: Path, game: SgfGame) -> dict | None:
    return read_analysis(
        f, review_opening(game), game.size, len(game.moves) + 1, key=_record_key(f)
    )
