"""复盘 HTTP 边界。业务状态由当前应用注入。"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse

from playgo import contracts as wire
from playgo import settings
from playgo.analysis_queue import on_engine
from playgo.contracts import NDJSON, PracticeReply, ReviewControlReply, ReviewQuickHint
from playgo.errors import err_detail
from playgo.hint_response import hint_data
from playgo.hints import start_bound
from playgo.katago import EngineError, EngineManager, KataGoEngine
from playgo.practice import PracticeReq, evaluate_choice
from playgo.records.identity import RecordStamp
from playgo.records.source import (
    _load_record,
    _parse_record,
    _read_record,
    _read_review_analysis,
    _record_key,
)
from playgo.review.jobs import ReviewReq  # noqa: TC001
from playgo.rules import opponent
from playgo.variations import variation_stream

if TYPE_CHECKING:
    from pathlib import Path


def _check_quick_source(file: str, path: Path, version: str) -> None:
    # 同一份字节已解析过。仅在内容变化时重验新谱，区分损坏与正常换谱。
    raw, current, digest = _read_record(file)
    if current != path or digest != version:
        _parse_record(raw)
        raise HTTPException(409, err_detail("record.stale"))


class ReviewAPI:
    def __init__(self, current, takeover):
        self.current = current
        self.router = APIRouter(prefix="/api/review")
        self.router.get("/hint/stream", response_class=StreamingResponse, responses=NDJSON)(
            self.review_hint_stream
        )
        self.router.get("/hint", response_model=ReviewQuickHint, response_model_exclude_unset=True)(
            self.review_hint
        )
        self.router.post("/practice", response_model=PracticeReply, responses=NDJSON)(self.practice)
        self.router.post("/takeover", response_model=wire.GameReply)(takeover)
        self.router.post(
            "/analyze", response_model=ReviewControlReply, response_model_exclude_unset=True
        )(self.review_analyze)
        self.router.get(
            "/snapshot", response_model=ReviewControlReply, response_model_exclude_unset=True
        )(self.review_snapshot)

    async def review_analyze(self, req: ReviewReq):
        return await self.current().reviews.submit(req)

    async def review_snapshot(self, file: str, record_version: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return await self.current().reviews.get(file, record_version)

    async def review_hint_stream(
        self, file: str, moves: int, record_version: str
    ) -> StreamingResponse:
        state = self.current()
        pinned = state.engine.engine
        sgf, path, version = await asyncio.to_thread(_load_record, file)
        if version != record_version or not 0 <= moves <= len(sgf.moves):
            raise HTTPException(409, err_detail("record.stale"))
        n = moves
        hist = list(sgf.moves[:n])
        return StreamingResponse(
            state.hints.stream(
                state.engine,
                hist,
                to_move=opponent(hist[-1][0]) if hist else sgf.initial_player,
                size=sgf.size,
                komi=sgf.komi,
                initial_stones=sgf.initial_stones,
                source=(path, version, sgf.initial_player),
                stamp=RecordStamp(path, version, n),
                pinned=pinned,
                is_current=lambda: True,
            ),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    def _quick_visits(self, manager: EngineManager, engine: KataGoEngine) -> int:
        state = self.current()
        if state.exit_task is not None:
            raise HTTPException(503, err_detail("app.exiting"))
        if manager is not state.engine or not manager.is_current(engine):
            raise HTTPException(503, err_detail("engine.exited"))
        return settings.HINT_VISITS if engine.is_gpu else settings.HINT_VISITS_CPU

    async def review_hint(
        self, file: str, moves: int, record_version: str, response: Response
    ) -> dict:
        """原谱前缀的单次补算。文件版本取自打开详情时读取的原始字节。"""
        state = self.current()
        pinned = state.engine.engine
        sgf, path, version = await asyncio.to_thread(_load_record, file)
        if version != record_version or not 0 <= moves <= len(sgf.moves):
            raise HTTPException(409, err_detail("record.stale"))
        cache = state.quick_cache
        manager = state.engine
        try:
            engine = await start_bound(manager, pinned)
            visits = self._quick_visits(manager, engine)
            key = (path, version, moves, visits)
            data = cache.get(engine, key)
            if data is None:
                hist = list(sgf.moves[:moves])
                to_move = opponent(hist[-1][0]) if hist else sgf.initial_player
                ana = await state.queries.get(
                    ("quick", id(engine), *key),
                    lambda: on_engine(
                        manager,
                        engine,
                        hist,
                        to_move=to_move,
                        max_visits=visits,
                        size=sgf.size,
                        komi=sgf.komi,
                        initial_stones=sgf.initial_stones,
                    ),
                )
                data = hint_data(ana, to_move, moves) | {"record_version": version}
        except EngineError as e:
            raise HTTPException(503, err_detail(e.code, e.params)) from e
        # 即使命中缓存，等待引擎就绪期间也可能换谱。终检之后直到发布不再让出执行权。
        await asyncio.to_thread(_check_quick_source, file, path, version)
        if self._quick_visits(manager, engine) != visits:
            raise HTTPException(503, err_detail("engine.exited"))
        cache.remember(engine, key, data)
        response.headers["Cache-Control"] = "no-store"
        return data

    async def practice(self, req: PracticeReq) -> dict | StreamingResponse:
        state = self.current()
        pinned = state.engine.engine
        sgf, path, version = _load_record(req.file)
        if version != req.record_version or req.n > len(sgf.moves):
            raise HTTPException(409, err_detail("record.stale"))
        req = req.model_copy(update={"file": _record_key(path)})
        data = state.reviews.active.get(req.file, {}).get("analysis")
        if not req.matches(data, sgf.size**2):
            # 重算期间旧完整缓存仍可匹配原题；两者都不符时禁止静默改题。
            data = await asyncio.to_thread(_read_review_analysis, path, sgf)
        if not data or not req.matches(data, sgf.size**2):
            raise HTTPException(409, err_detail("practice.unavailable"))
        if req.line is None:
            result = await evaluate_choice(sgf, req, data, state.engine, state.queries)
            if _load_record(req.file)[2] != version:
                raise HTTPException(409, err_detail("record.stale"))
            return result
        color, played = sgf.moves[req.n - 1]
        first = played if req.line == "played" else data["positions"][req.n - 1]["best"]["point"]
        if req.point != first:
            raise HTTPException(409, err_detail("practice.unavailable"))
        engine = state.engine.engine
        if not engine or engine.model.name != req.model or engine.backend != req.backend:
            raise HTTPException(409, err_detail("practice.unavailable"))
        return StreamingResponse(
            variation_stream(
                state.engine,
                sgf.moves[: req.n - 1],
                [first],
                limit=10,
                size=sgf.size,
                komi=sgf.komi,
                initial_stones=sgf.initial_stones,
                initial_player=sgf.initial_player,
                played_color=color,
                stamp=RecordStamp(path, version, req.n - 1),
                queries=state.queries,
                scope=("practice", req.line, req.model, req.backend, req.visits),
                pinned=pinned,
                current=lambda: state.engine.engine is engine,
            ),
            media_type="application/x-ndjson",
        )
