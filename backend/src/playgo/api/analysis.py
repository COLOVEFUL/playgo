"""前台推荐、形势及只读推演。"""

from __future__ import annotations

import asyncio
import logging

from fastapi import (
    APIRouter,
    HTTPException,
)
from fastapi.responses import StreamingResponse

from playgo import contracts as wire
from playgo.contracts import NDJSON
from playgo.errors import err_detail
from playgo.game import (
    STATUS_PLAYING,
    GameSession,
)
from playgo.hint_response import hint_data
from playgo.inputs import (
    VariationReq,
)
from playgo.katago import EngineError
from playgo.records.identity import RecordStamp
from playgo.records.source import _load_record
from playgo.runtime import current_state
from playgo.variations import variation_stream

router = APIRouter()
log = logging.getLogger(__name__)


def _current_game() -> GameSession:
    game = current_state().game
    if not game:
        raise HTTPException(400, err_detail("game.not_started"))
    return game


def _analysis_game(position_id: str | None) -> GameSession:
    g = _current_game()
    if position_id is not None and position_id != g.position_id():
        raise HTTPException(409, err_detail("game.stale"))
    return g


@router.get("/api/game/hint/stream", response_class=StreamingResponse, responses=NDJSON)
async def hint_stream(position_id: str | None = None) -> StreamingResponse:
    local = current_state()
    g = _analysis_game(position_id)
    moves = [(m.color, m.point) for m in g.moves]
    return StreamingResponse(
        local.hints.stream(
            local.engine,
            moves,
            to_move=g.to_play,
            size=g.board.size,
            komi=g.cfg.komi,
            initial_stones=g.cfg.initial_stones,
            source=(g.id,),
            pinned=local.engine.engine,
            is_current=lambda: (
                local.game is g
                and g.status == STATUS_PLAYING
                and moves == [(m.color, m.point) for m in g.moves]
            ),
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/api/game/hint", response_model=wire.HintPosition | None, response_model_exclude_unset=True
)
async def hint(previous: bool = False, position_id: str | None = None) -> dict | None:
    local = current_state()
    g = _analysis_game(position_id)
    to_play, move_count = g.to_play, len(g.moves)
    try:
        if previous:
            if not g.moves:
                return None
            history = [(m.color, m.point) for m in g.moves]
            before = await local.hints.previous(
                local.engine,
                history,
                queries=local.queries,
                position=g.position_id(),
                size=g.board.size,
                komi=g.cfg.komi,
                initial_stones=g.cfg.initial_stones,
                is_current=lambda: (
                    local.game is g
                    and g.status == STATUS_PLAYING
                    and history == [(m.color, m.point) for m in g.moves]
                ),
            )
            return hint_data(before, history[-1][0], move_count - 1) if before else None
        ana = await local.analyze_current(territory=False)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    if ana is None:
        raise HTTPException(409, err_detail("game.stale"))
    return hint_data(ana, to_play, move_count)


@router.get(
    "/api/game/territory", response_model=wire.TerritoryData, response_model_exclude_unset=True
)
async def territory(position_id: str | None = None) -> dict:
    g = _analysis_game(position_id)
    move_count = len(g.moves)
    try:
        ana = await current_state().analyze_current(territory=True)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    if ana is None:
        raise HTTPException(409, err_detail("game.stale"))
    identity = getattr(current_state().engine.engine, "instance_id", None)
    return {
        **({"engine_id": identity} if isinstance(identity, str) else {}),
        "move_count": move_count,
        "visits": ana.visits,
        "winrate_black": ana.winrate_black,
        "score_lead_black": ana.score_lead_black,
        "ownership": ana.ownership,
    }


# ── 棋谱库与复盘 ─────────────────────────────────────────


@router.post("/api/hint/variation", response_class=StreamingResponse, responses=NDJSON)
async def hint_variation(req: VariationReq) -> StreamingResponse:
    """只读推演，复盘和对局都从点击时的局面和候选主线出发。"""
    local = current_state()
    pinned = local.engine.engine
    if (req.file is None) == (req.game_id is None):
        raise HTTPException(400, err_detail("move.illegal"))
    if (req.played and req.file is None) or (not req.played and req.pv[0] is None):
        raise HTTPException(400, err_detail("move.illegal"))
    played_color = None
    stamp = None
    if req.file is not None:
        source, path, version = await asyncio.to_thread(_load_record, req.file)
        if version != req.record_version:
            raise HTTPException(409, err_detail("variation.stale"))
        stamp = RecordStamp(path, version, req.moves)
        if req.moves > len(source.moves):
            raise HTTPException(409, err_detail("variation.stale"))
        if req.played:
            if req.moves == len(source.moves) or source.moves[req.moves][1] != req.pv[0]:
                raise HTTPException(409, err_detail("variation.stale"))
            played_color = source.moves[req.moves][0]
        history = source.moves[: req.moves]
        current = None
    else:
        g = _current_game()
        if (
            (req.position_id is not None and req.position_id != g.position_id())
            or g.id != req.game_id
            or g.status != STATUS_PLAYING
            or len(g.moves) != req.moves
        ):
            raise HTTPException(409, err_detail("variation.stale"))
        source = g.cfg
        history = [(m.color, m.point) for m in g.moves]

        def current() -> bool:
            return (
                local.game is g
                and g.status == STATUS_PLAYING
                and history == [(m.color, m.point) for m in g.moves]
            )

    return StreamingResponse(
        variation_stream(
            local.engine,
            history,
            req.pv,
            limit=req.limit,
            size=source.size,
            komi=source.komi,
            initial_stones=source.initial_stones,
            initial_player=source.initial_player,
            played_color=played_color,
            stamp=stamp,
            queries=local.queries,
            scope=("preview", req.game_id, req.position_id, req.played),
            pinned=pinned,
            current=current,
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
