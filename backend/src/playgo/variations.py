"""按需展示候选变化。复用已搜索到的主线，只有短线才从末尾继续分析。"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from playgo import settings
from playgo.analysis_queue import SharedQueries, short_analysis
from playgo.contracts import variation_line
from playgo.errors import PlayGoError, payload_of
from playgo.katago import EngineError
from playgo.rules import Board, opponent

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable

    from playgo.katago import Analysis, EngineManager, KataGoEngine
    from playgo.records.identity import RecordStamp
    from playgo.rules import InitialStones


def _continuation(analysis: Analysis) -> list[int | None]:
    if analysis.top_is_pass:
        return [None]
    if not analysis.best_moves:
        raise EngineError(code="engine.not_ready")
    best = analysis.best_moves[0]
    return best.get("pv") or [best["point"]]


async def _line(manager, engine, stamp, steps, *, done: bool) -> str:
    if stamp:
        await stamp.check()
    if engine is not None and manager.engine is not engine:
        raise EngineError(code="engine.exited")
    frame = {"moves": steps, "done": done}
    tagged = stamp.tag(frame) if stamp else frame
    variation_line.validate_python(tagged, strict=True)
    return json.dumps(tagged, allow_nan=False) + "\n"


async def _started(manager, engine, stamp):
    if stamp:
        await stamp.check()
    if engine is not None and engine is not manager.engine:
        raise EngineError(code="engine.exited")
    started = await manager.ensure_started()
    if stamp:
        await stamp.check()
    if (engine is not None and started is not engine) or manager.engine is not started:
        raise EngineError(code="engine.exited")
    return started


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
    stamp: RecordStamp | None = None,
    pinned: KataGoEngine | None = None,
    queries: SharedQueries | None = None,
    scope: tuple = (),
) -> AsyncIterator[str]:
    # 独立棋盘保留原谱的劫历史，提子与实战共用同一规则。绝不写入 GameSession。
    board = Board(size, komi, initial_stones=initial_stones, initial_player=initial_player)
    moves = history.copy()
    steps: list[dict] = []
    engine = pinned if pinned is not None else manager.engine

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
                    yield await _line(manager, engine, stamp, steps, done=True)
                    return
            yield await _line(manager, engine, stamp, steps, done=False)
            if current and not current():
                return
            engine = await _started(manager, engine, stamp)
            if current and not current():
                return
            # 续算同一条线，不另起引擎，也不把局部结果回写主局面的推荐或曲线。
            analysis = await short_analysis(
                engine,
                moves.copy(),
                queries=queries,
                scope=("variation", *scope, stamp),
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
        error = {"error": payload_of(exc)}
        variation_line.validate_python(error, strict=True)
        yield json.dumps(error) + "\n"
