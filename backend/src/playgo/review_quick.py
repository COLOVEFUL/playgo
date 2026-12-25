"""原谱单次补算。一个应用只保留当前引擎最近使用的 64 份结果。"""

from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from playgo.katago import KataGoEngine


class ReviewQuickCache:
    def __init__(self) -> None:
        self._engine: KataGoEngine | None = None
        # 规范路径、原谱内容版本、前缀手数、搜索预算。
        self._entries: OrderedDict[tuple[Path, str, int, int], dict] = OrderedDict()

    def clear(self) -> None:
        self._engine = None
        self._entries.clear()

    def get(self, engine: KataGoEngine, key: tuple[Path, str, int, int]) -> dict | None:
        # 调用者已核对当前实例。即使本次计算失败也不再保留旧引擎。
        if self._engine is not engine:
            self.clear()
            self._engine = engine
        return self._entries.get(key)

    def remember(self, engine: KataGoEngine, key: tuple[Path, str, int, int], data: dict) -> None:
        if self._engine is not engine:
            return
        self._entries[key] = data
        self._entries.move_to_end(key)
        if len(self._entries) > 64:
            self._entries.popitem(last=False)
