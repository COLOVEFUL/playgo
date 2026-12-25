"""在原谱前缀的独立棋盘上验证重下。估值只使用出题时的引擎和预算。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, FiniteFloat

from playgo import settings
from playgo.analysis_queue import SharedQueries, short_analysis
from playgo.errors import err_detail
from playgo.katago import EngineError
from playgo.review_cache import valid_estimate, valid_pick
from playgo.rules import Board, IllegalMove, opponent

if TYPE_CHECKING:
    from playgo.katago import EngineManager
    from playgo.sgf import SgfGame


class PracticeBasis(BaseModel):
    """题目打开时的黑方原始估值。相同模型和预算重算也可能改变答案。"""

    point: int | None = Field(strict=True)
    before: tuple[FiniteFloat, FiniteFloat]
    best: tuple[FiniteFloat, FiniteFloat]
    after: tuple[FiniteFloat, FiniteFloat]

    def matches(self, before: dict, after: dict, area: int) -> bool:
        if not valid_estimate(before) or not valid_estimate(after):
            return False
        pick = before.get("best")
        if not isinstance(pick, dict) or not valid_pick(pick, area):
            return False
        return self.point == pick["point"] and all(
            expected == (actual["winrate_black"], actual["score_lead_black"])
            for expected, actual in ((self.before, before), (self.best, pick), (self.after, after))
        )


class PracticeReq(BaseModel):
    file: str
    record_version: str
    n: int = Field(strict=True, ge=1)
    point: int | None = Field(strict=True)
    visits: int = Field(strict=True, ge=1)
    model: str
    backend: str
    line: Literal["played", "top"] | None = None
    basis: PracticeBasis | None = None

    def matches(self, data: dict | None, area: int) -> bool:
        if not isinstance(data, dict) or self.basis is None:
            return False
        positions = data.get("positions")
        if not isinstance(positions, list) or len(positions) <= self.n:
            return False
        before, after = positions[self.n - 1 : self.n + 1]
        return bool(
            data.get("record_version") == self.record_version
            and data.get("model") == self.model
            and data.get("backend") == self.backend
            and data.get("visits") == self.visits
            and data.get("perspective") == "black"
            and data.get("pick_version") == 2
            and self.basis.matches(before, after, area)
            and before.get("n") == self.n - 1
            and after.get("n") == self.n
        )


def validate_choice(record: SgfGame, req: PracticeReq) -> dict:
    board = Board(
        record.size,
        record.komi,
        initial_stones=record.initial_stones,
        initial_player=record.initial_player,
    )
    color = record.moves[req.n - 1][0]
    try:
        for side, point in record.moves[: req.n - 1]:
            board.play(side, point)
        if req.basis and req.basis.point is not None and not board.legal(color, req.basis.point):
            raise HTTPException(409, err_detail("practice.unavailable"))
        move = board.play(color, req.point)
    except IllegalMove as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    return {"color": color, "point": req.point, "captured": move.captured}


async def evaluate_choice(
    record: SgfGame,
    req: PracticeReq,
    data: dict,
    manager: EngineManager,
    queries: SharedQueries | None = None,
) -> dict:
    move = validate_choice(record, req)
    positions = data["positions"]
    best = positions[req.n - 1]["best"]
    if req.point == best["point"]:
        estimate = best
    elif req.point == record.moves[req.n - 1][1]:
        estimate = positions[req.n]
    else:
        engine = manager.engine
        if not engine or (
            engine.model.name != req.model
            or engine.backend != req.backend
            or settings.review_visits(is_gpu=engine.is_gpu) != req.visits
        ):
            return {"move": move, "estimate": None}
        try:
            response = await short_analysis(
                engine,
                [*record.moves[: req.n - 1], (move["color"], req.point)],
                queries=queries,
                scope=("choice", req.file, req.record_version, req.model, req.backend, req.n),
                to_move=opponent(move["color"]),
                size=record.size,
                komi=record.komi,
                initial_stones=record.initial_stones,
                max_visits=req.visits,
            )
        except EngineError:
            return {"move": move, "estimate": None}
        if manager.engine is not engine:
            return {"move": move, "estimate": None}
        estimate = {
            "winrate_black": response.winrate_black,
            "score_lead_black": response.score_lead_black,
        }
    return {
        "move": move,
        "estimate": {key: estimate[key] for key in ("winrate_black", "score_lead_black")},
    }
