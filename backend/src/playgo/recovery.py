"""单盘正式棋的本地恢复记录。只持久化重放所需的数据，不保存分析或运行中任务。"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
from dataclasses import fields
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, field_validator

from playgo import runtime, settings
from playgo.game import STATUS_SCORING, GameConfig, GameSession
from playgo.rules import BLACK, WHITE, IllegalMove
from playgo.sgf import RecordFile, from_session

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger(__name__)


class SavedClock(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    main: FiniteFloat = Field(ge=0)
    byo_left: FiniteFloat = Field(ge=0)
    periods: int = Field(ge=0)
    in_byo: bool


class Checkpoint(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: Literal[1]
    saved_at: AwareDatetime
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    cfg: GameConfig
    moves: list[tuple[int, int | None, FiniteFloat]]
    turn: int
    clocks: tuple[SavedClock, SavedClock]
    status: Literal["playing", "scoring"]
    # None 指点目尚未出结果，空列表表示已经判定无死子。
    dead: list[int] | None

    @field_validator("version", mode="before")
    @classmethod
    def _check_version(cls, value: object) -> int:
        if type(value) is not int:
            msg = "恢复文件版本必须为整数"
            raise ValueError(msg)
        return value

    @field_validator("cfg", mode="before")
    @classmethod
    def _check_fields(cls, value: object) -> object:
        # 新局默认值不能用于填补文件缺失的字段。内存快照已有完整的配置对象。
        if isinstance(value, GameConfig):
            return value
        if not isinstance(value, dict) or set(value) != {f.name for f in fields(GameConfig)}:
            msg = "恢复文件对局配置字段不完整"
            raise ValueError(msg)
        ts = value["time"]
        if not isinstance(ts, dict) or set(ts) != {f.name for f in fields(settings.TimeSettings)}:
            msg = "恢复文件计时配置字段不完整"
            raise ValueError(msg)
        # 前置校验后嵌套数据使用严格 Python 类型，JSON 的数组显式还原为摆子元组。
        stones = value["initial_stones"]
        if not isinstance(stones, list) or not all(isinstance(s, list) for s in stones):
            msg = "恢复文件摆子格式无效"
            raise ValueError(msg)
        return {**value, "initial_stones": tuple(tuple(s) for s in stones)}

    @classmethod
    def capture(cls, game: GameSession) -> Checkpoint:
        status = game.status
        if game.cfg.takeover or status not in ("playing", "scoring"):
            msg = "只能保存未终局的正式棋"
            raise ValueError(msg)
        now = runtime.now()

        def clock(color: int) -> SavedClock:
            v = game.clock_at_pause(color, now)
            return SavedClock(
                main=v.main,
                byo_left=v.byo_left,
                periods=v.periods_left,
                in_byo=v.in_byo,
            )

        return cls(
            version=1,
            saved_at=datetime.now(UTC),
            id=game.id,
            cfg=game.cfg,
            moves=[(m.color, m.point, m.clock_left) for m in game.moves],
            turn=game.to_play,
            clocks=(clock(BLACK), clock(WHITE)),
            status=status,
            dead=sorted(game.dead_stones) if game.score_preview is not None else None,
        )

    def summary(self) -> dict:
        return {
            "id": self.id,
            "saved_at": self.saved_at.isoformat(),
            "size": self.cfg.size,
            "move_count": len(self.moves),
            "status": self.status,
            "names": {"black": self.cfg.black_name, "white": self.cfg.white_name},
            "to_play": self.turn,
            "mode": self.cfg.mode,
        }

    def _validate_config(self) -> None:
        c = self.cfg
        if (
            c.takeover
            or c.review_source
            or c.mode not in ("ai", "pvp")
            or c.size not in settings.BOARD_SIZES
            or not math.isfinite(c.komi)
            or c.initial_player not in (BLACK, WHITE)
            or c.human_color not in (BLACK, WHITE)
            or c.ai_style not in ("human", "rank")
            or c.difficulty not in settings.DIFFICULTY_PRESETS
            or (c.ai_style == "rank" and c.difficulty not in (*settings.QUICK_RANKS, "max"))
        ):
            msg = "恢复记录对局配置无效"
            raise ValueError(msg)
        stones = set()
        for color, point in c.initial_stones:
            if color not in (BLACK, WHITE) or not 0 <= point < c.size**2 or point in stones:
                msg = "恢复记录摆子无效"
                raise ValueError(msg)
            stones.add(point)

    def _validate_turn(self) -> None:
        turn = self.cfg.initial_player
        ts = self.cfg.time
        free = ts.main_seconds == 0
        if (free and (ts.byo_seconds or ts.byo_periods)) or (
            not free and min(ts.main_seconds, ts.byo_seconds, ts.byo_periods) <= 0
        ):
            msg = "恢复记录计时模式无效"
            raise ValueError(msg)
        for color, _, left in self.moves:
            if (free and left != -1) or (
                not free and not 0 <= left <= max(ts.main_seconds, ts.byo_seconds)
            ):
                msg = "恢复记录着手余时无效"
                raise ValueError(msg)
            if color != turn:
                msg = "恢复记录轮次无效"
                raise ValueError(msg)
            turn = BLACK + WHITE - color
        if self.turn != turn:
            msg = "恢复记录行棋方不符"
            raise ValueError(msg)

    def restore(self) -> GameSession:
        """每次恢复生成独立实例。旧 AI 和旧点目请求无法凭同一个 ID 操作新局面。"""
        self._validate_config()
        self._validate_turn()
        game = GameSession(self.cfg)
        game.id = self.id
        game.seed_moves([(c, p) for c, p, _ in self.moves])
        for m, (_, _, remaining) in zip(game.moves, self.moves, strict=True):
            m.clock_left = remaining
        ts = self.cfg.time
        for color, saved in zip((BLACK, WHITE), self.clocks, strict=True):
            clock = game.clocks[color]
            if (
                saved.main > ts.main_seconds
                or saved.byo_left > ts.byo_seconds
                or saved.periods > ts.byo_periods
                or (saved.in_byo and saved.main)
                or (saved.in_byo and clock.unlimited)
                or (not saved.in_byo and saved.byo_left != ts.byo_seconds)
                or (not saved.in_byo and saved.periods != ts.byo_periods)
                or (not clock.unlimited and not saved.periods)
            ):
                msg = "恢复记录时钟无效"
                raise ValueError(msg)
            clock.main, clock.byo_left = saved.main, saved.byo_left
            clock.periods_left, clock.in_byo = saved.periods, saved.in_byo
        if self.status == STATUS_SCORING:
            # 点目记录已停表，恢复时不再扣重放这一步的时间。
            game.status = STATUS_SCORING
            if self.dead is not None:
                if any(not 0 <= p < self.cfg.size**2 or not game.board.grid[p] for p in self.dead):
                    msg = "恢复记录死子无效"
                    raise ValueError(msg)
                game.enter_scoring(set(self.dead))
        elif self.dead is not None:
            msg = "行棋中不能有点目预览"
            raise ValueError(msg)
        return game


class PendingResult(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    game_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    record: RecordFile

    def encode(self) -> bytes:
        data = self.model_dump_json().encode("utf-8")
        return hashlib.sha256(data).hexdigest().encode() + b"\n" + data

    @classmethod
    def decode(cls, raw: bytes) -> PendingResult:
        digest, _, data = raw.partition(b"\n")
        if hashlib.sha256(data).hexdigest().encode() != digest:
            msg = "终局记录校验失败"
            raise ValueError(msg)
        return cls.model_validate_json(data)


def replace_snapshot(path: Path, data: bytes, *, preserve_bad: bool = False) -> None:
    """先在同一目录刷盘，再一次性替换目标。正式棋损坏时另存原件。"""
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if preserve_bad and path.is_file():
            path.rename(path.with_name(f".unfinished-{uuid4().hex}.bad"))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class RecoveryStore:
    """服务启动时绑定棋谱库目录。内存实例可单独运行，不碰用户文件。"""

    def __init__(self) -> None:
        self.path: Path | None = None
        self.paused: Checkpoint | None = None
        self.recovered = False
        self.error: str | None = None
        self.last_write = 0.0
        self.unreadable = False
        self.pending: PendingResult | None = None
        self.journal: Path | None = None

    @property
    def finishing(self) -> bool:
        return self.pending is not None or self.error == "recovery.result_invalid"

    def load(self, folder: Path) -> None:
        self.path = folder / ".unfinished.json"
        self.journal = folder / ".pending-result"
        try:
            self.pending = PendingResult.decode(self.journal.read_bytes())
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.error = "recovery.result_invalid"
            return
        else:
            # 即使旧进度还在，也不能把已经终局的棋恢复到行棋状态。
            self.error = "recovery.save_failed"
            return
        try:
            saved = Checkpoint.model_validate_json(self.path.read_bytes())
            saved.restore()  # 先重放校验，直到用户明确继续才交给活动会话。
        except FileNotFoundError:
            return
        except (ValueError, IllegalMove, OSError, OverflowError) as exc:
            log.warning("无法载入未完棋局，保留原文件 (%s)", type(exc).__name__)
            self.error = "recovery.invalid"
            self.unreadable = True
        else:
            self.paused = saved
            self.recovered = True

    def _replace(self, path: Path, data: bytes) -> None:
        replace_snapshot(path, data, preserve_bad=self.unreadable and path == self.path)
        if path == self.path:
            self.unreadable = False

    def prepare_result(self, game: GameSession | None, folder: Path) -> PendingResult:
        if self.pending is None:
            assert game is not None
            assert game.result
            assert not game.cfg.takeover
            self.pending = PendingResult(
                game_id=game.id, record=RecordFile.prepare(from_session(game), folder)
            )
        if self.journal is not None:
            data = self.pending.encode()
            if not self.journal.exists():
                self._replace(self.journal, data)
            elif self.journal.read_bytes() != data:
                raise FileExistsError(self.journal)
        return self.pending

    def complete_result(self) -> None:
        assert self.pending is not None
        if self.path is not None and self.path.exists():
            previous = json.loads(self.path.read_bytes())
            if not isinstance(previous, dict) or previous.get("id") != self.pending.game_id:
                msg = "恢复文件不属于待存谱对局"
                raise ValueError(msg)
        self.clear()
        if self.journal is not None:
            self.journal.unlink(missing_ok=True)
        self.pending = None

    def write(self, game: GameSession) -> Checkpoint:
        saved = Checkpoint.capture(game)
        if self.path is not None:
            self._replace(self.path, saved.model_dump_json().encode("utf-8"))
        self.last_write = runtime.now()
        self.error = None
        return saved

    def clear(self) -> None:
        if self.path is not None:
            self.path.unlink(missing_ok=True)
        self.error = None
