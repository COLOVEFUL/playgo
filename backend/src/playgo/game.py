"""对局状态机：行棋轮转、计时读秒、悔棋、终局流程。

服务端权威 —— 前端只发送意图（落子/停一手/认输/悔棋/死活标记），
状态与计时由本模块管理与广播。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from playgo import runtime, settings
from playgo.rules import BLACK, WHITE, Board, IllegalMove, InitialStones, opponent
from playgo.sgf import SgfGame, result_string

MODE_PVP = "pvp"
MODE_AI = "ai"

STATUS_PLAYING = "playing"
STATUS_SCORING = "scoring"
STATUS_ENDED = "ended"


@dataclass
class GameConfig:
    mode: str = MODE_PVP  # pvp | ai
    difficulty: str = settings.DEFAULT_DIFFICULTY  # ai 模式
    ai_style: str = "rank"  # rank=快速估计，human=官方人类棋风
    human_color: int = BLACK  # ai 模式下人类执子
    komi: float = settings.KOMI
    size: int = settings.BOARD_SIZE  # 开局时确定，悔棋重建棋盘也沿用此值
    time: settings.TimeSettings = field(default_factory=settings.TimeSettings)
    black_name: str = "Black"
    white_name: str = "White"
    takeover: bool = False  # 复盘接管试下：黑白皆由玩家执，终局不存谱
    review_source: tuple[str, int] | None = None  # 原棋谱与接管手数，供前端返回复盘
    initial_stones: InitialStones = ()
    initial_player: int = BLACK

    def new_board(self) -> Board:
        return Board(
            self.size,
            self.komi,
            initial_stones=self.initial_stones,
            initial_player=self.initial_player,
        )

    def ai_color(self) -> int | None:
        return opponent(self.human_color) if self.mode == MODE_AI else None


@dataclass
class MoveRecord:
    n: int
    color: int
    point: int | None  # None = 停一手
    captured: list[int]
    clock_left: float  # 落子后该方剩余时间（秒；-1 不计时）


class PlayerClock:
    __slots__ = ("byo_left", "in_byo", "main", "periods_left", "unlimited")

    def __init__(self, ts: settings.TimeSettings) -> None:
        self.unlimited = ts.main_seconds <= 0
        self.main = float(ts.main_seconds)
        self.periods_left = ts.byo_periods
        self.byo_left = float(ts.byo_seconds)  # 当前读秒周期剩余；每次轮到重新满额
        self.in_byo = False

    def snapshot(self) -> dict:
        return {
            "main": self.main,
            "byo_periods": self.periods_left,
            "byo_left": self.byo_left,
            "in_byo": self.in_byo,
            "unlimited": self.unlimited,
        }


class GameSession:
    def __init__(self, cfg: GameConfig) -> None:
        self.id = uuid4().hex  # 同一秒内反复接管也必须视为新对局
        self.cfg = cfg
        self.review_version: str | None = None  # 仅用于试下，不改变正式局存档格式。
        self.board = cfg.new_board()
        self.moves: list[MoveRecord] = []
        self.to_play = cfg.initial_player
        self.status = STATUS_PLAYING
        self.result: dict | None = None
        self.clocks = {
            BLACK: PlayerClock(cfg.time),
            WHITE: PlayerClock(cfg.time),
        }
        self._turn_started: float = runtime.now()
        self.dead_stones: set[int] = set()
        self.score_preview: dict | None = None
        self.ai_thinking = False

    # ── 快照 ─────────────────────────────────────────────

    def position_id(self) -> str:
        """棋局实例和完整前缀的身份，不因时钟跳动改变。"""
        basis = (
            self.id,
            self.cfg.size,
            self.cfg.komi,
            self.cfg.initial_player,
            self.cfg.initial_stones,
            self.status,
            self.to_play,
            [(m.color, m.point) for m in self.moves],
        )
        return hashlib.sha256(json.dumps(basis).encode()).hexdigest()

    def snapshot(self) -> dict:
        return {
            "position_id": self.position_id(),
            "id": self.id,
            "mode": self.cfg.mode,
            "difficulty": self.cfg.difficulty,
            "ai_style": self.cfg.ai_style,
            "human_color": self.cfg.human_color,
            "ai_color": self.cfg.ai_color(),
            "komi": self.cfg.komi,
            "takeover": self.cfg.takeover,
            "review_source": (
                {
                    "file": self.cfg.review_source[0],
                    "moves": self.cfg.review_source[1],
                    "version": self.review_version,
                }
                if self.cfg.review_source
                else None
            ),
            "time": {
                "main": self.cfg.time.main_seconds,
                "byo": self.cfg.time.byo_seconds,
                "periods": self.cfg.time.byo_periods,
            },
            "names": {"black": self.cfg.black_name, "white": self.cfg.white_name},
            "status": self.status,
            "to_play": self.to_play,
            "board": list(self.board.grid),
            "size": self.board.size,
            "moves": [
                {
                    "n": m.n,
                    "color": m.color,
                    "point": m.point,
                    "captured": m.captured,
                    "clock_left": m.clock_left,
                }
                for m in self.moves
            ],
            "captures": {"black": self.board.captures[BLACK], "white": self.board.captures[WHITE]},
            "last_move": self.moves[-1].point if self.moves else None,
            "clocks": {str(c): self.clocks[c].snapshot() for c in (BLACK, WHITE)},
            "result": self.result,
            "dead_stones": sorted(self.dead_stones),
            "score_preview": self.score_preview,
            "ai_thinking": self.ai_thinking,
        }

    # ── 行棋 ─────────────────────────────────────────────

    def _check_turn(self, color: int) -> None:
        if self.status != STATUS_PLAYING:
            msg = "对局已结束"
            raise IllegalMove(msg, code="game.ended")
        if color != self.to_play:
            msg = "还没轮到这一方行棋"
            raise IllegalMove(msg, code="game.not_your_turn")

    def _advance_clock(self, color: int, now: float) -> None:
        current = self.clocks[color]
        projected = self.clock_at_pause(color, now)
        current.main = projected.main
        current.in_byo = projected.in_byo
        current.byo_left = projected.byo_left
        current.periods_left = projected.periods_left
        self._turn_started = now
        if current.in_byo and current.byo_left <= 0:
            current.periods_left = 0
            self._end(opponent(color), "timeout")

    def play(self, color: int, point: int) -> MoveRecord:
        self._check_turn(color)
        self._advance_clock(color, runtime.now())
        if self.status == STATUS_ENDED:  # 落子瞬间恰好超时
            msg = "超时判负"
            raise IllegalMove(msg, code="game.ended_by_timeout")
        r = self.board.play(color, point)
        return self._record(color, r.point, r.captured)

    def pass_move(self, color: int) -> MoveRecord:
        self._check_turn(color)
        self._advance_clock(color, runtime.now())
        if self.status == STATUS_ENDED:
            msg = "超时判负"
            raise IllegalMove(msg, code="game.ended_by_timeout")
        self.board.play(color, None)
        rec = self._record(color, None, [])
        # 试下允许连续停一手推演，只在主动请求时点目。
        if not self.cfg.takeover and self.board.is_over_by_passes():
            self.status = STATUS_SCORING  # 等待引擎点目/玩家确认
        return rec

    def _record(self, color: int, point: int | None, captured: list[int]) -> MoveRecord:
        clock = self.clocks[color]
        # 只在合法着手或停着真正成立后重置，禁着仍在同一读秒周期。
        if clock.in_byo:
            clock.byo_left = float(self.cfg.time.byo_seconds)
        left = clock.byo_left if clock.in_byo else clock.main
        left_out = -1.0 if clock.unlimited else left
        rec = MoveRecord(len(self.moves) + 1, color, point, captured, left_out)
        self.moves.append(rec)
        self.to_play = opponent(color)
        self._after_move()
        return rec

    def _after_move(self) -> None:
        """钩子：由 main.py 触发 AI 思考 / 广播。"""

    def resign(self, color: int) -> None:
        if self.status == STATUS_ENDED:
            return
        self._advance_clock(self.to_play, runtime.now())
        if self.status != STATUS_ENDED:
            self._end(opponent(color), "resign")

    # ── 悔棋 ─────────────────────────────────────────────

    def undo(self) -> int:
        """悔棋：试下退到上次实际落子之前，普通双人退一手，人机退到人类行棋。

        返回退掉的手数；0 表示无法悔棋（点目阶段先 resume 返回对弈）。
        """
        if self.status != STATUS_PLAYING or not self.moves:
            return 0
        count = 0
        if self.cfg.takeover:
            # 试下可以连续停一手。只跳过末尾的停着，历史里仅有停着时回到起始盘面。
            while self.moves:
                count += 1
                if self.moves.pop().point is not None:
                    break
        elif self.cfg.mode == MODE_AI:
            human = self.cfg.human_color
            if not any(m.color == human for m in self.moves):
                return 0  # 人类还没下过子，无可悔
            # 先撤掉末尾连续的 AI 手，再撤掉人类最后一手 → 轮到人类重下
            while self.moves and self.moves[-1].color != human:
                self.moves.pop()
                count += 1
            self.moves.pop()
            count += 1
        else:
            self.moves.pop()
            count = 1
        self._rebuild()
        return count

    def _rebuild(self) -> None:
        """按剩余手数重放棋盘。"""
        self.board = self.cfg.new_board()
        for m in self.moves:
            self.board.play(m.color, m.point)
        self.to_play = opponent(self.moves[-1].color) if self.moves else self.cfg.initial_player
        self._turn_started = runtime.now()

    def seed_moves(self, moves: list[tuple[int, int | None]]) -> None:
        """复盘接管：以棋谱前缀开局（黑白轮转由棋谱保证；非法谱抛 IllegalMove）。

        建议配合不限时（free）时钟使用——接管后的手数不计时。
        """
        for color, point in moves:
            r = self.board.play(color, point)
            self.moves.append(MoveRecord(len(self.moves) + 1, color, point, r.captured, -1.0))
        self.to_play = opponent(moves[-1][0]) if moves else self.cfg.initial_player
        self._turn_started = runtime.now()

    # ── 计时驱动 ─────────────────────────────────────────

    def tick(self) -> bool:
        """周期调用：检查当前行棋方是否超时。返回状态是否变化。"""
        if self.status != STATUS_PLAYING:
            return False
        clock = self.clocks[self.to_play]
        if clock.unlimited:
            return False
        now = runtime.now()
        if now - self._turn_started < (clock.byo_left if clock.in_byo else clock.main):
            return False
        self._advance_clock(self.to_play, now)
        return True

    def clock_at_pause(self, color: int, now: float) -> PlayerClock:
        """按同一个时刻投影余时。即使下一次 tick 尚未执行，也结转跨周期用时。"""
        clock = self.clocks[color]
        if color != self.to_play or self.status != STATUS_PLAYING or clock.unlimited:
            return clock
        remaining = PlayerClock(self.cfg.time)
        remaining.periods_left = clock.periods_left
        elapsed = max(0.0, now - self._turn_started)
        remaining.main = max(0.0, clock.main - elapsed)
        if not remaining.main:
            remaining.in_byo = True
            remaining.byo_left = clock.byo_left - (elapsed - clock.main)
            while remaining.byo_left <= 0 and remaining.periods_left > 1:
                remaining.byo_left += self.cfg.time.byo_seconds
                remaining.periods_left -= 1
            # 最后一个周期恰好耗尽时不赠送新周期，恢复后由计时器结算超时。
            remaining.byo_left = max(0.0, remaining.byo_left)
        return remaining

    def clock_view(self) -> dict:
        """实时剩余时间（含未结算的本手耗时）。"""
        out = {}
        for c in (BLACK, WHITE):
            clock = self.clocks[c]
            if clock.unlimited:
                out[str(c)] = {**clock.snapshot(), "display": -1}
                continue
            if c == self.to_play and self.status == STATUS_PLAYING:
                elapsed = runtime.now() - self._turn_started
                if clock.in_byo:
                    disp = max(clock.byo_left - elapsed, 0.0)
                else:
                    disp = max(clock.main - elapsed, 0.0)
            else:
                disp = clock.byo_left if clock.in_byo else clock.main
            out[str(c)] = {**clock.snapshot(), "display": disp}
        return out

    # ── 终局点目 ─────────────────────────────────────────

    def request_scoring(self) -> bool:
        """对弈中主动点目：立即进入点目阶段（无需双停一手）。

        死子判定与预览由随后的引擎分析给出（enter_scoring）；
        返回是否发生状态转移（已在点目/已终局时为 False，幂等）。
        """
        if self.status != STATUS_PLAYING:
            return False
        # 主动点目没有落子，冻结本手已用时间，保留尚未用完的读秒。
        self._advance_clock(self.to_play, runtime.now())
        if self.status == STATUS_ENDED:
            return False
        self.status = STATUS_SCORING
        self.dead_stones = set()
        self.score_preview = None  # 引擎判定完成前不给出预览
        return True

    def resume(self) -> bool:
        """拒绝点目结果：返回对弈。手数不动，点目审查时间不计入时钟。"""
        if self.status != STATUS_SCORING:
            return False
        self.status = STATUS_PLAYING
        self.dead_stones.clear()
        self.score_preview = None
        self._turn_started = runtime.now()
        return True

    def enter_scoring(self, dead_stones: set[int]) -> None:
        """双方停一手后，用引擎 ownership 给出死子判定与点目预览。"""
        self.status = STATUS_SCORING
        self.dead_stones = dead_stones
        self._refresh_score()

    def set_dead_stones(self, points: set[int]) -> None:
        if self.status != STATUS_SCORING:
            msg = "不在点目阶段"
            raise IllegalMove(msg, code="scoring.not_active")
        self.dead_stones = points
        self._refresh_score()

    def _refresh_score(self) -> None:
        s = self.board.score(self.dead_stones)
        # 文案由前端按 winner/margin/black_area/white_area 本地化组合
        self.score_preview = {
            "black_area": s.black_area,
            "white_area": s.white_area,
            "winner": s.winner,
            "margin": s.margin,
            "ownership": s.ownership,  # 1黑 2白 0中立（点目视角）
        }

    def confirm_score(self) -> dict:
        """确认点目 → 终局。"""
        if self.status != STATUS_SCORING:
            msg = "不在点目阶段"
            raise IllegalMove(msg, code="scoring.not_active")
        s = self.board.score(self.dead_stones)
        self._end(s.winner, "score", s.margin)
        return self.result or {}

    def _end(self, winner: int | None, reason: str, margin: float = 0.0) -> None:
        self.status = STATUS_ENDED
        self.ai_thinking = False
        self.result = {
            "winner": winner,
            "reason": reason,
            "margin": margin,
            "sgf_result": result_string(winner, reason, margin),
        }

    def to_sgf(self) -> SgfGame:
        cfg = self.cfg
        names = {
            BLACK: cfg.black_name,
            WHITE: cfg.white_name,
        }
        ai_color = cfg.ai_color()
        if ai_color:
            names[ai_color] = f"KataGo ({cfg.difficulty}, {cfg.ai_style})"
        return SgfGame(
            size=self.board.size,
            komi=cfg.komi,
            black_name=names[BLACK],
            white_name=names[WHITE],
            date=datetime.now().strftime("%Y-%m-%d"),
            result=(self.result or {}).get("sgf_result", "?"),
            main_time=cfg.time.main_seconds,
            byo_seconds=cfg.time.byo_seconds,
            byo_periods=cfg.time.byo_periods,
            moves=[(m.color, m.point) for m in self.moves],
            time_left=[m.clock_left for m in self.moves],
            initial_stones=cfg.initial_stones,
            initial_player=cfg.initial_player,
            player_color=cfg.human_color if cfg.mode == MODE_AI else None,
        )
