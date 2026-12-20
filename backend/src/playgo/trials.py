"""最近两盘试下，独立于正式棋的恢复记录和棋谱库。"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, field_validator

from playgo import settings
from playgo.game import STATUS_ENDED, STATUS_SCORING, GameConfig, GameSession
from playgo.recovery import replace_snapshot
from playgo.rules import BLACK, WHITE, IllegalMove, opponent

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger(__name__)
Color = Annotated[int, Field(ge=BLACK, le=WHITE)]


class Trial(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    file: str = Field(min_length=1)
    source_move: int = Field(ge=0)
    record_version: str = Field(pattern=r"^[a-f0-9]{64}$")
    size: int = Field(ge=2, le=19)
    komi: FiniteFloat
    black: str
    white: str
    stones: tuple[tuple[Color, int], ...]
    first: Color
    moves: list[tuple[Color, int | None]]
    status: str = Field(pattern=r"^(playing|scoring|ended)$")
    dead: list[int] | None
    resigned: Color | None

    @classmethod
    def capture(cls, game: GameSession) -> Trial:
        cfg = game.cfg
        if not cfg.takeover or not cfg.review_source or not game.review_version:
            msg = "试下缺少原谱来源"
            raise ValueError(msg)
        result = game.result or {}
        return cls(
            id=game.id,
            file=cfg.review_source[0],
            source_move=cfg.review_source[1],
            record_version=game.review_version,
            size=cfg.size,
            komi=cfg.komi,
            black=cfg.black_name,
            white=cfg.white_name,
            stones=cfg.initial_stones,
            first=cfg.initial_player,
            moves=[(m.color, m.point) for m in game.moves],
            status=game.status,
            dead=sorted(game.dead_stones) if game.score_preview is not None else None,
            resigned=opponent(result["winner"]) if result.get("reason") == "resign" else None,
        )

    def summary(self) -> dict:
        return {
            "id": self.id,
            "file": self.file,
            "source_move": self.source_move,
            "size": self.size,
            "names": {"black": self.black, "white": self.white},
            "move_count": len(self.moves),
            "last_move": self.moves[-1][1] if self.moves else None,
            "status": self.status,
        }

    def restore(self) -> GameSession:
        # 悔棋可以退入原谱前缀。重放实际着手，不能重新截取可能已经变化的原谱。
        # 导入的原谱前缀可能连续同色，接管后自己下的部分必须正常轮转。
        turn = self.first
        for index, (color, _) in enumerate(self.moves):
            if (index == 0 or index >= self.source_move) and color != turn:
                msg = "试下记录轮次无效"
                raise ValueError(msg)
            turn = opponent(color)
        points = {p for _, p in self.stones}
        if len(points) != len(self.stones) or any(not 0 <= p < self.size**2 for p in points):
            msg = "试下摆子无效"
            raise ValueError(msg)
        game = GameSession(
            GameConfig(
                size=self.size,
                komi=self.komi,
                black_name=self.black,
                white_name=self.white,
                initial_stones=self.stones,
                initial_player=self.first,
                takeover=True,
                review_source=(self.file, self.source_move),
                time=settings.TimeSettings.presets()["free"],
            )
        )
        game.id = self.id
        game.review_version = self.record_version
        game.seed_moves(self.moves)
        self._restore_phase(game)
        return game

    def _restore_phase(self, game: GameSession) -> None:
        if self.dead is not None:
            if self.status == "playing" or any(
                not 0 <= p < self.size**2 or not game.board.grid[p] for p in self.dead
            ):
                msg = "试下点目记录无效"
                raise ValueError(msg)
            game.enter_scoring(set(self.dead))
        elif self.status == STATUS_SCORING:
            game.request_scoring()
        if self.resigned is not None:
            if self.status != STATUS_ENDED:
                msg = "试下认输记录无效"
                raise ValueError(msg)
            game.resign(self.resigned)
        elif self.status == STATUS_ENDED:
            if self.dead is None:
                msg = "试下缺少终局结果"
                raise ValueError(msg)
            game.confirm_score()


class TrialFile(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: int = Field(ge=1, le=1)
    games: list[Trial] = Field(min_length=1, max_length=2)

    @field_validator("games")
    @classmethod
    def unique(cls, games: list[Trial]) -> list[Trial]:
        if len({g.id for g in games}) != len(games):
            msg = "试下记录重复"
            raise ValueError(msg)
        return games


class TrialStore:
    """同一 ID 只保留一次，最近使用的排在前面。写入成功才更新顺序。"""

    def __init__(self) -> None:
        self.path: Path | None = None
        self.games: list[Trial] = []
        self.error: str | None = None

    def load(self, folder: Path) -> None:
        self.path = folder / ".trials.json"
        try:
            games = TrialFile.model_validate_json(self.path.read_bytes()).games
            for item in games:
                item.restore()
        except FileNotFoundError:
            return
        except (OSError, ValueError, IllegalMove, OverflowError) as exc:
            log.warning("最近试下不可用 (%s)", type(exc).__name__)
            self.error = "trial.invalid"
        else:
            self.games = games
            self.error = None

    def save(self, game: GameSession, previous: GameSession | None = None) -> None:
        current = Trial.capture(game)
        if previous is not None and previous.id != current.id:
            games = [current, Trial.capture(previous)]
        else:
            games = [current, *(g for g in self.games if g.id != current.id)][:2]
        if self.path is not None:
            data = TrialFile(version=1, games=games).model_dump_json().encode("utf-8")
            replace_snapshot(self.path, data)
        self.games = games
        self.error = None
