"""不依赖安装目录和服务运行时的棋局配置和时钟。"""

from __future__ import annotations

import time
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from playgo.rules import BLACK

if TYPE_CHECKING:
    from collections.abc import Callable

clock: ContextVar[Callable[[], float]] = ContextVar("game_clock", default=time.monotonic)


def now() -> float:
    return clock.get()()


DEFAULT_DIFFICULTY = "10k"
BOARD_SIZE = 19  # 旧客户端省略 size 时的默认值
KOMI = 7.5


@dataclass(frozen=True)
class TimeSettings:
    """主时 + 读秒。默认：主时 30:00，读秒 60s ×3，用尽判负。"""

    main_seconds: int = 1800
    byo_seconds: int = 60
    byo_periods: int = 3

    @staticmethod
    def presets() -> dict[str, TimeSettings]:
        return {
            "standard": TimeSettings(),  # 30:00 + 60s×3
            "blitz": TimeSettings(300, 30, 3),  # 5:00 + 30s×3
            "long": TimeSettings(3600, 60, 5),  # 60:00 + 60s×5
            "free": TimeSettings(0, 0, 0),  # 不计时
        }


def result_string(winner: int | None, reason: str, margin: float = 0.0) -> str:
    """内部结果 → SGF RE 字段。"""
    if not winner:
        return "0"  # 和棋（数子完全相等时）
    who = "B" if winner == BLACK else "W"
    match reason:
        case "resign":
            return f"{who}+R"
        case "timeout":
            return f"{who}+T"
        case "score":
            m = f"{margin:g}"
            return f"{who}+{m}"
        case _:
            return f"{who}+?"
