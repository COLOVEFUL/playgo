"""整谱中间结果单独逐行追加，完整结果仅在全部局面成功后发布。"""

from __future__ import annotations

import hashlib
import json
import math
import os
from typing import TYPE_CHECKING

from playgo.rules import BLACK

if TYPE_CHECKING:
    from pathlib import Path

    from playgo.sgf import SgfGame


def _line(data: dict) -> bytes:
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest().encode() + b" " + raw + b"\n"


def _parse(line: bytes) -> dict:
    digest, _, raw = line.rstrip(b"\r\n").partition(b" ")
    if hashlib.sha256(raw).hexdigest().encode() != digest:
        raise ValueError
    return json.loads(raw)


def _finite(value: object) -> bool:
    try:
        return (
            isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        )
    except OverflowError:
        return False


def valid_estimate(value: dict) -> bool:
    return (
        isinstance(value, dict)
        and _finite(value.get("winrate_black"))
        and 0 <= value["winrate_black"] <= 1
        and _finite(value.get("score_lead_black"))
    )


def valid_pick(best: dict, area: int) -> bool:
    return (
        valid_estimate(best)
        and "point" in best
        and (best["point"] is None or (type(best["point"]) is int and 0 <= best["point"] < area))
    )


def valid_position(p: dict, n: int, area: int) -> bool:
    return (
        valid_estimate(p)
        and type(p.get("n")) is int
        and p["n"] == n
        and isinstance(p.get("ownership"), list)
        and len(p["ownership"]) == area
        and all(_finite(v) and -1 <= v <= 1 for v in p["ownership"])
        and "best" in p
        and (p["best"] is None or valid_pick(p["best"], area))
    )


def review_opening(game: SgfGame) -> dict | None:
    if game.from_fox or game.initial_stones or game.handicap or game.initial_player != BLACK:
        return {
            "komi": game.komi,
            "player": game.initial_player,
            "stones": [list(stone) for stone in game.initial_stones],
        }
    return None


def _match_file(data: dict, key: str) -> bool:
    """只统一等价路径分隔符。无文件字段的旧估值仍须由调用者检查复用条件。"""
    if "file" not in data:
        return True
    stored = data["file"]
    if not isinstance(stored, str) or stored.replace("\\", "/") != key:
        return False
    data["file"] = key
    return True


def read_analysis(
    path: Path, opening: dict | None, size: int, total: int, *, key: str
) -> dict | None:
    """详情与索引共用读取校验。旧评级最多展示可靠的根估计，不能用来出题。"""
    try:
        data = json.loads(path.with_suffix(".analysis.json").read_bytes())
    except (OSError, ValueError, RecursionError):
        return None
    if (
        not isinstance(data, dict)
        or not _match_file(data, key)
        or data.get("perspective") != "black"
        or data.get("opening") != opening
        or not isinstance(data.get("positions"), list)
        or len(data["positions"]) != total
    ):
        return None
    for n, p in enumerate(data["positions"]):
        if data.get("pick_version") == 2:
            if not valid_position(p, n, size**2):
                return None
        elif not valid_estimate(p) or p.get("n") != n:
            return None
        elif not valid_pick(p.get("best"), size**2):
            p["best"] = None
    return data


def load_prefix(path: Path, metadata: dict, total: int, size: int) -> list[dict]:
    try:
        positions = []
        with path.open("rb") as f:
            header = _parse(f.readline())
            if (
                not isinstance(header, dict)
                or not _match_file(header, metadata.get("file", ""))
                or header != metadata
            ):
                return []
            for n, line in enumerate(f):
                p = _parse(line)
                if n >= total or not valid_position(p, n, size * size):
                    return []
                positions.append(p)
    except (OSError, ValueError, TypeError, OverflowError):
        return []
    return positions


def append_position(path: Path, metadata: dict, position: dict) -> None:
    with path.open("ab" if position["n"] else "wb") as f:
        if not position["n"]:
            f.write(_line(metadata))
        f.write(_line(position))
        f.flush()
        os.fsync(f.fileno())


def write_complete(output: Path, data: dict) -> Path:
    temporary = output.with_suffix(".json.tmp")
    with temporary.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    return temporary
