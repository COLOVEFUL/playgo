"""原谱订阅绑定规范路径、字节摘要和前缀长度。校验在工作线程读取。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import HTTPException

from playgo.errors import RecordError
from playgo.records.source import _read_record

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class RecordStamp:
    path: Path
    version: str
    moves: int

    def _verify(self) -> bool:
        _, path, version = _read_record(str(self.path))
        return path == self.path and version == self.version

    async def check(self) -> None:
        try:
            if await asyncio.to_thread(self._verify):
                return
        except (HTTPException, OSError):
            pass
        raise RecordError(code="record.stale")

    def tag(self, frame: dict) -> dict:
        return {**frame, "record_version": self.version, "move_count": self.moves}
