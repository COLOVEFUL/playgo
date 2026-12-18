"""按需展示候选变化。复用已搜索到的主线，只有短线才从末尾继续分析。"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from playgo import settings
from playgo.errors import PlayGoError, payload_of
from playgo.katago import EngineError
from playgo.rules import Board, opponent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from playgo.katago import Analysis, EngineManager
    from playgo.rules import InitialStones


def _continuation(analysis: Analysis) -> list[int | None]:
    if analysis.top_is_pass:
        return [None]
    if not analysis.best_moves:
        raise EngineError(code="engine.not_ready")
    best = analysis.best_moves[0]
    return best.get("pv") or [best["point"]]


async def variation_stream(
    manager: EngineManager,
    history: list[tuple[int, int | None]],
    pv: list[int | None],
    *,
    limit: int,
    size: int,
    komi: float,
    initial_stones: InitialStones,
    initial_player: int,
    played_color: int | None = None,
    current: Callable[[], bool] | None = None,
) -> AsyncIterator[str]:
    # 独立棋盘保留原谱的劫历史，提子与实战共用同一规则。绝不写入 GameSession。
    board = Board(size, komi, initial_stones=initial_stones, initial_player=initial_player)
    moves = history.copy()
    steps: list[dict] = []
    engine = None
    try:
        for color, point in history:
            board.play(color, point)
        # 实战变化按原谱执子，即使导入的棋谱有同色连续着手也要保留。
        turn = played_color or (opponent(history[-1][0]) if history else initial_player)
        while current is None or current():
            for point in pv:
                result = board.play(turn, point)
                steps.append({"color": turn, "point": point, "captured": result.captured})
                moves.append((turn, point))
                turn = opponent(turn)
                if len(steps) == limit + 1 or board.is_over_by_passes():
                    yield json.dumps({"moves": steps, "done": True}) + "\n"
                    return
            yield json.dumps({"moves": steps, "done": False}) + "\n"
            if engine is None:
                engine = await manager.ensure_started()
            if manager.engine is not engine:
                raise EngineError(code="engine.exited")
            if current and not current():
                return
            # 续算同一条线，不另起引擎，也不把局部结果回写主局面的推荐或曲线。
            analysis = await engine.analyze(
                moves.copy(),
                to_move=turn,
                size=size,
                komi=komi,
                initial_stones=initial_stones,
                max_visits=settings.HINT_VISITS if engine.is_gpu else settings.HINT_VISITS_CPU,
                timeout=15,
            )
            if manager.engine is not engine:
                raise EngineError(code="engine.exited")
            pv = _continuation(analysis)
    except PlayGoError as exc:
        yield json.dumps({"error": payload_of(exc)}) + "\n"
