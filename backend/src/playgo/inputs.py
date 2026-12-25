"""服务传输输入，路由与校验共用。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from playgo import settings
from playgo.rules import BLACK, WHITE


class GameAction(BaseModel):
    revision: str | None = None


class SwitchReq(GameAction):
    decision: Literal["discard", "suspend"] | None = None


class RestoreTrialReq(SwitchReq):
    id: str


class NewGameReq(SwitchReq):
    mode: Literal["pvp", "ai"] = "pvp"
    size: int = Field(default=settings.BOARD_SIZE, strict=True)
    difficulty: str = settings.DEFAULT_DIFFICULTY
    ai_style: str = "auto"
    human_color: Literal[1, 2] = BLACK
    time_preset: str = "standard"  # standard | blitz | long | free
    komi: float = Field(default=settings.KOMI, allow_inf_nan=False)
    black_name: str = "Black"
    white_name: str = "White"


class MoveReq(GameAction):
    point: int


class ResignReq(GameAction):
    color: int = Field(strict=True, ge=BLACK, le=WHITE)


class DeadStonesReq(GameAction):
    points: list[int]


class VersionedAction(BaseModel):
    revision: str = Field(min_length=1)


class VersionedMove(VersionedAction):
    point: int


class VersionedResign(VersionedAction):
    color: int = Field(strict=True, ge=BLACK, le=WHITE)


class VersionedDeadStones(VersionedAction):
    points: list[int]


class DownloadReq(BaseModel):
    ids: list[str]


class SelectReq(BaseModel):
    id: str  # 对应 settings.PACKAGES 中的引擎包


class CursorReq(BaseModel):
    file: str
    record_version: str
    moves: int = Field(ge=0, strict=True)


class TakeoverReq(SwitchReq):
    file: str
    record_version: str | None = None
    moves: int = Field(strict=True)  # 接管前已重放的手数（0 为起始局面，可能有摆子）
    point: int | None = None  # 点击复盘棋盘时一并落下首手，按钮接管时省略


class VariationReq(BaseModel):
    record_version: str | None = None
    position_id: str | None = None
    game_id: str | None = None
    file: str | None = None
    moves: int = Field(ge=0)
    pv: list[int | None] = Field(min_length=1, max_length=settings.VARIATION_REPLIES + 1)
    limit: Literal[10, 20] = 10
    played: bool = False  # 复盘原谱下一手，首着必须与棋谱相符，允许停一手
