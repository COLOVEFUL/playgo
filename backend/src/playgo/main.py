"""FastAPI 入口：对局 API + WebSocket 实时通道 + 前端静态托管。

用法：uv run uvicorn playgo.main:app --port 8900
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from typing import TYPE_CHECKING, Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from playgo import settings
from playgo.downloader import DownloadError, DownloadManager, installed, item_ids
from playgo.errors import RecordError, err_detail, payload_of
from playgo.game import (
    MODE_PVP,
    STATUS_ENDED,
    STATUS_PLAYING,
    STATUS_SCORING,
    GameConfig,
    GameSession,
)
from playgo.hints import HintService
from playgo.katago import Analysis, EngineError, EngineManager, package_installed
from playgo.record_import import EXTENSIONS, import_text
from playgo.rules import BLACK, EMPTY, WHITE, IllegalMove, opponent
from playgo.sgf import SgfGame, list_records, parse_sgf, save_record
from playgo.variations import variation_stream

if TYPE_CHECKING:
    from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("playgo.main")

app = FastAPI(title="弈 · PlayGo")


class AppState:
    def __init__(self) -> None:
        self.game: GameSession | None = None
        self.engine = EngineManager()
        self.hints = HintService()
        self.downloads = DownloadManager()
        self.clients: set[WebSocket] = set()
        self.ticker: asyncio.Task | None = None
        self._ai_task: asyncio.Task | None = None
        # 缓存键为完整着法序列（悔棋重下同手数也会失效），值为分析结果
        self._hint_cache: tuple[tuple[tuple[int, int | None], ...], Analysis] | None = None
        self._terr_cache: tuple[tuple[tuple[int, int | None], ...], Analysis] | None = None
        # 同一引擎的复盘快搜按 (file, 手数) 复用，切换或升级引擎时清空。
        self._review_hint_cache: dict[tuple[str, int], dict] = {}
        self.review_jobs: dict[str, dict] = {}  # file -> {progress, done, ...}

    async def broadcast(self, event: dict) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(event)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def emit_state(self, *, clocks_only: bool = False) -> None:
        """构造并广播状态事件（fire-and-forget 任务）。"""
        if not self.game:
            return
        snap = self.game.snapshot()
        event = {
            "type": "clocks",
            "clocks": self.game.clock_view(),
            "to_play": snap["to_play"],
            "status": snap["status"],
        }
        if clocks_only:
            asyncio.ensure_future(self.broadcast(event))
            return
        snap["clocks"] = self.game.clock_view()
        asyncio.ensure_future(self.broadcast({"type": "state", "game": snap}))

    # ── AI 行棋编排 ─────────────────────────────────────

    def schedule_ai(self) -> None:
        if self._ai_task and not self._ai_task.done():
            self._ai_task.cancel()
        if not self._ai_needs_move():
            return
        self._ai_task = asyncio.create_task(self._ai_move())

    def _ai_needs_move(self) -> bool:
        g = self.game
        return bool(
            g
            and g.cfg.mode == "ai"
            and g.status == STATUS_PLAYING
            and g.to_play == g.cfg.ai_color()
        )

    async def _ai_move(self) -> None:
        g = self.game
        if not g:
            return
        g.ai_thinking = True
        self.emit_state()
        try:
            moves = [(m.color, m.point) for m in g.moves]
            point, _ana = await self.engine.pick_move(
                moves,
                g.to_play,
                g.cfg.difficulty,
                size=g.board.size,
                komi=g.cfg.komi,
                style=g.cfg.ai_style,
            )
            if self.game is not g or not self._ai_needs_move():  # 期间被悔棋/新对局
                return
            if point is None:
                g.pass_move(g.to_play)
            else:
                g.play(g.to_play, point)
            await self.hints.cancel_stale()
        except (EngineError, IllegalMove) as e:
            log.exception("AI 行棋失败: %s", e)
            asyncio.ensure_future(self.broadcast({"type": "error", "error": payload_of(e)}))
        finally:
            if g:
                g.ai_thinking = False
            self.emit_state()
        # 若点目阶段到来（双停一手），触发自动死活判定
        if g and g.status == STATUS_SCORING:
            await self.auto_scoring()

    # ── 终局自动点目 ─────────────────────────────────────

    async def auto_scoring(self) -> None:
        g = self.game
        if not g or g.status != STATUS_SCORING:
            return
        try:
            await self.engine.ensure_started()
            if self.game is not g or g.status != STATUS_SCORING:
                return
            ana = await self.analyze_current(visits=None, territory=True)
            if self.game is not g or g.status != STATUS_SCORING:
                return  # 判定期间玩家已"继续对弈"，不拉回点目
            assert ana is not None
            dead: set[int] = set()
            for p, occ in enumerate(g.board.grid):
                if occ == EMPTY:
                    continue
                own = ana.ownership[p]
                if (occ == BLACK and own < -0.25) or (occ == WHITE and own > 0.25):
                    dead.add(p)
            g.enter_scoring(dead)
        except EngineError as e:
            log.exception("自动点目失败: %s", e)
            if g.status == STATUS_SCORING:
                g.enter_scoring(set())  # 无引擎时手动点目
        self.emit_state()

    async def analyze_current(
        self, *, visits: int | None = None, territory: bool = False
    ) -> Analysis | None:
        """分析当前局面（按完整着法序列缓存）。visits=None 时按用途取默认。"""
        g = self.game
        if not g:
            return None
        sig = tuple((m.color, m.point) for m in g.moves)
        to_move = g.to_play
        engine = await self.engine.ensure_started()
        gpu = engine.is_gpu
        if territory:
            v = visits or (settings.TERRITORY_VISITS if gpu else settings.TERRITORY_VISITS_CPU)
            cache = self._terr_cache
        else:
            v = visits or (settings.HINT_VISITS if gpu else settings.HINT_VISITS_CPU)
            cache = self._hint_cache
        if self.game is g and cache and cache[0] == sig:
            return cache[1]
        moves = list(sig)
        ana = await self.engine.analyze(
            moves,
            to_move=to_move,
            max_visits=v,
            size=g.board.size,
            komi=g.cfg.komi,
            initial_stones=g.cfg.initial_stones,
        )
        # 接管/悔棋期间完成的旧查询不能污染新对局（尺寸、贴目可能不同）。
        if self.game is not g or sig != tuple((m.color, m.point) for m in g.moves):
            return ana
        if territory:
            self._terr_cache = (sig, ana)
        else:
            self._hint_cache = (sig, ana)
        return ana


state = AppState()


# ── 请求模型 ─────────────────────────────────────────────


class NewGameReq(BaseModel):
    mode: str = "pvp"  # pvp | ai
    size: int = Field(default=settings.BOARD_SIZE, strict=True)
    difficulty: str = settings.DEFAULT_DIFFICULTY
    ai_style: str = "rank"
    human_color: int = BLACK
    time_preset: str = "standard"  # standard | blitz | long | free
    komi: float = settings.KOMI
    black_name: str = "Black"
    white_name: str = "White"


class MoveReq(BaseModel):
    point: int


class ResignReq(BaseModel):
    color: int


class DeadStonesReq(BaseModel):
    points: list[int]


class DownloadReq(BaseModel):
    ids: list[str]


class SelectReq(BaseModel):
    id: str  # 对应 settings.PACKAGES 中的引擎包


class ReviewReq(BaseModel):
    file: str
    force: bool = False  # 自动进入复用合格缓存；手动按钮可强制重算


class TakeoverReq(BaseModel):
    file: str
    moves: int  # 接管前已重放的手数（0 为起始局面，可能有摆子）
    point: int | None = None  # 点击复盘棋盘时一并落下首手，按钮接管时省略


class VariationReq(BaseModel):
    game_id: str | None = None
    file: str | None = None
    moves: int = Field(ge=0)
    pv: list[int | None] = Field(min_length=1, max_length=settings.VARIATION_REPLIES + 1)
    limit: Literal[10, 20] = 10
    played: bool = False  # 复盘原谱下一手，首着必须与棋谱相符，允许停一手


# ── REST API ─────────────────────────────────────────────


@app.get("/api/state")
async def get_state() -> dict:
    return {
        "board_sizes": settings.BOARD_SIZES,
        "game": state.game.snapshot() | {"clocks": state.game.clock_view()} if state.game else None,
        "engine": state.engine.status(),
        "downloading": state.downloads.busy,
    }


@app.post("/api/game/new")
async def new_game(req: NewGameReq) -> dict:
    if req.size not in settings.BOARD_SIZES:
        raise HTTPException(400, err_detail("game.bad_board_size"))
    difficulty = settings.normalize_difficulty(req.difficulty)
    if req.mode == "ai":
        if difficulty not in settings.DIFFICULTY_PRESETS:
            raise HTTPException(400, err_detail("game.bad_difficulty"))
        if req.ai_style not in {"rank", "human"}:
            raise HTTPException(400, err_detail("game.bad_difficulty"))
        if (
            req.ai_style == "rank"
            and difficulty != "max"
            and difficulty not in settings.QUICK_RANKS
        ):
            raise HTTPException(400, err_detail("game.quick_rank_unavailable"))
        if (
            req.ai_style == "human"
            and difficulty != "max"
            and not state.engine.status()["human_sl"]["installed"]
        ):
            raise HTTPException(400, err_detail("engine.human_model_required"))
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()
    ts = settings.TimeSettings.presets().get(req.time_preset, settings.TimeSettings())
    ai_color = BLACK + WHITE - req.human_color if req.mode == "ai" else None
    cfg = GameConfig(
        mode=req.mode,
        size=req.size,
        difficulty=difficulty if req.mode == "ai" else settings.DEFAULT_DIFFICULTY,
        ai_style=req.ai_style,
        human_color=req.human_color,
        komi=req.komi,
        time=ts,
        black_name="KataGo" if ai_color == BLACK else req.black_name,
        white_name="KataGo" if ai_color == WHITE else req.white_name,
    )
    state.game = GameSession(cfg)
    await state.hints.cancel_stale()
    state._hint_cache = None
    state._terr_cache = None
    state.emit_state()
    state.schedule_ai()  # AI 执黑先走
    return state.game.snapshot() | {"clocks": state.game.clock_view()}


def _game() -> GameSession:
    if not state.game:
        raise HTTPException(400, err_detail("game.not_started"))
    return state.game


@app.post("/api/game/move")
async def play_move(req: MoveReq) -> dict:
    g = _game()
    try:
        g.play(g.to_play, req.point)
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    await state.hints.cancel_stale()
    state.emit_state()
    state.schedule_ai()
    return {"ok": True}


@app.post("/api/game/pass")
async def pass_move() -> dict:
    g = _game()
    try:
        g.pass_move(g.to_play)
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    await state.hints.cancel_stale()
    state.emit_state()
    if g.status == STATUS_SCORING:
        await state.auto_scoring()
    else:
        state.schedule_ai()
    return {"ok": True}


@app.post("/api/game/score")
async def request_score() -> dict:
    """对弈中主动点目：引擎判定死活并给出预览（已在点目则幂等返回）。"""
    g = _game()
    if g.status == STATUS_ENDED:
        raise HTTPException(400, err_detail("game.ended"))
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()  # 在途 AI 行棋作废（点目阶段其回复本就会被丢弃）
        g.ai_thinking = False
    if g.request_scoring():
        await state.hints.cancel_stale()
        state.emit_state()
        await state.auto_scoring()
    return {"ok": True, "score_preview": g.score_preview}


@app.post("/api/game/resign")
async def resign(req: ResignReq) -> dict:
    g = _game()
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()
    g.resign(req.color)
    await state.hints.cancel_stale()
    await finalize_game()
    state.emit_state()
    return {"ok": True, "result": g.result}


@app.post("/api/game/undo")
async def undo() -> dict:
    g = _game()
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()
        g.ai_thinking = False
    n = g.undo()
    await state.hints.cancel_stale()
    state._hint_cache = None
    state._terr_cache = None
    state.emit_state()
    return {"ok": bool(n), "undid": n}


@app.post("/api/game/dead-stones")
async def set_dead_stones(req: DeadStonesReq) -> dict:
    g = _game()
    try:
        g.set_dead_stones(set(req.points))
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    state.emit_state()
    return {"ok": True, "score_preview": g.score_preview}


@app.post("/api/game/confirm-score")
async def confirm_score() -> dict:
    g = _game()
    try:
        g.confirm_score()
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    await state.hints.cancel_stale()
    await finalize_game()
    state.emit_state()
    return {"ok": True, "result": g.result}


@app.post("/api/game/resume")
async def resume_game() -> dict:
    """拒绝点目结果，返回对弈（手数不动；若轮到 AI 则重新驱动行棋）。"""
    g = _game()
    if not g.resume():
        raise HTTPException(400, err_detail("scoring.not_active"))
    await state.hints.cancel_stale()
    state.emit_state()
    state.schedule_ai()
    return {"ok": True}


async def finalize_game() -> None:
    """终局：保存 SGF 并广播（复盘接管试下不存谱，避免半盘推演污染棋谱库）。"""
    g = state.game
    if not g or g.status != STATUS_ENDED:
        return
    if g.cfg.takeover:
        return
    path = save_record(g.to_sgf(), settings.RECORDS_DIR)
    asyncio.ensure_future(
        state.broadcast({"type": "saved", "path": str(path.relative_to(settings.PROJECT_DIR))})
    )
    log.info("棋谱已保存: %s", path)


@app.get("/api/game/hint/stream")
async def hint_stream() -> StreamingResponse:
    g = _game()
    moves = [(m.color, m.point) for m in g.moves]
    return StreamingResponse(
        state.hints.stream(
            state.engine,
            moves,
            to_move=g.to_play,
            size=g.board.size,
            komi=g.cfg.komi,
            initial_stones=g.cfg.initial_stones,
            source=(g.id,),
            is_current=lambda: (
                state.game is g
                and g.status == STATUS_PLAYING
                and moves == [(m.color, m.point) for m in g.moves]
            ),
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def _hint_data(ana: Analysis, to_play: int, move_count: int) -> dict:
    return {
        "to_play": to_play,
        "move_count": move_count,
        "winrate_black": ana.winrate_black,
        "score_lead_black": ana.score_lead_black,
        "recommend_pass": ana.top_is_pass,
        "pass_winrate_black": ana.pass_winrate_black,
        "pass_score_lead_black": ana.pass_score_lead_black,
        "moves": [
            {
                "point": m["point"],
                "pv": m.get("pv") or [m["point"]],
                "winrate_black": m["winrate_black"],
                "score_lead_black": m["score_lead_black"],
                "order": m["order"],
            }
            for m in ana.best_moves[: settings.HINT_MOVE_COUNT]
        ],
    }


@app.get("/api/game/hint")
async def hint(previous: bool = False) -> dict | None:
    g = _game()
    to_play, move_count = g.to_play, len(g.moves)
    try:
        if previous:
            if not g.moves:
                return None
            history = [(m.color, m.point) for m in g.moves]
            before = await state.hints.previous(
                state.engine,
                history,
                size=g.board.size,
                komi=g.cfg.komi,
                initial_stones=g.cfg.initial_stones,
                is_current=lambda: (
                    state.game is g
                    and g.status == STATUS_PLAYING
                    and history == [(m.color, m.point) for m in g.moves]
                ),
            )
            return _hint_data(before, history[-1][0], move_count - 1) if before else None
        ana = await state.analyze_current(territory=False)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    assert ana is not None
    return _hint_data(ana, to_play, move_count)


@app.get("/api/game/territory")
async def territory() -> dict:
    g = _game()
    move_count = len(g.moves)
    try:
        ana = await state.analyze_current(territory=True)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    assert ana is not None
    return {
        "move_count": move_count,
        "winrate_black": ana.winrate_black,
        "score_lead_black": ana.score_lead_black,
        "ownership": ana.ownership,
    }


# ── 棋谱库与复盘 ─────────────────────────────────────────


@app.get("/api/records")
async def records() -> list[dict]:
    return list_records(settings.RECORDS_DIR)


@app.post("/api/records/import")
async def import_record(request: Request, filename: str) -> dict:
    """接收原始文件，不依赖 multipart；校验成功才以 SGF 写入独立棋谱库路径。"""
    extension = filename.lower().rpartition(".")[2]
    if "." not in filename or extension not in EXTENSIONS:
        raise HTTPException(400, err_detail("record.bad_extension"))
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > settings.RECORD_IMPORT_MAX_BYTES:
            raise HTTPException(413, err_detail("record.too_large", {"max_mb": 2}))
        raw.extend(chunk)
    try:
        text = import_text(bytes(raw), extension)
    except RecordError as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    except (ValueError, LookupError, OverflowError) as exc:
        raise HTTPException(400, err_detail("record.invalid_sgf")) from exc
    folder = settings.RECORDS_DIR / "imported"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4().hex}.sgf"
    target.write_text(text, encoding="utf-8", newline="")
    return {"file": target.relative_to(settings.RECORDS_DIR).as_posix()}


def _load_record(file_path: str) -> tuple[SgfGame, Path]:
    """按库内相对路径读棋谱；不存在或非 .sgf 抛 404。"""
    folder = settings.RECORDS_DIR.resolve()
    f = (folder / file_path).resolve()
    if not f.is_relative_to(folder) or not f.is_file() or f.suffix.lower() != ".sgf":
        raise HTTPException(404, err_detail("record.not_found"))
    try:
        return parse_sgf(f.read_bytes()), f
    except RecordError as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    except (ValueError, LookupError) as exc:
        raise HTTPException(400, err_detail("record.invalid_sgf")) from exc


@app.get("/api/records/{file_path:path}")
async def record_detail(file_path: str) -> dict:
    g, f = _load_record(file_path)
    analysis = _read_review_analysis(f, g)
    return {
        "file": file_path,
        "takeover_with_move": True,  # 旧服务会静默忽略 point，前端据此启用点击试下
        "size": g.size,
        "komi": g.komi,
        "black": g.black_name,
        "white": g.white_name,
        "result": g.result,
        "date": g.date,
        "initial_stones": [{"color": c, "point": p} for c, p in g.initial_stones],
        "initial_player": g.initial_player,
        "moves": [{"color": c, "point": p} for c, p in g.moves],
        "analysis": analysis,
    }


def _review_opening(game: SgfGame) -> dict | None:
    # 旧版可能把野狐贴目当作 375 目，或忽略开局摆子。普通对局仍可复用原来的缓存。
    if game.from_fox or game.initial_stones or game.handicap or game.initial_player != BLACK:
        return {
            "komi": game.komi,
            "player": game.initial_player,
            "stones": [list(stone) for stone in game.initial_stones],
        }
    return None


def _read_review_analysis(f: Path, game: SgfGame) -> dict | None:
    try:
        data = json.loads(f.with_suffix(".analysis.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # 缺失/损坏的缓存当作未分析
    # 旧版按行棋方翻转的数据无效；低预算数据可暂时展示，自动分析会升级。
    if not isinstance(data, dict) or data.get("perspective") != "black":
        return None
    return data if data.get("opening") == _review_opening(game) else None


@app.get("/api/review/hint/stream")
async def review_hint_stream(file: str, moves: int) -> StreamingResponse:
    sgf, path = _load_record(file)
    n = max(0, min(moves, len(sgf.moves)))
    hist = list(sgf.moves[:n])
    return StreamingResponse(
        state.hints.stream(
            state.engine,
            hist,
            to_move=opponent(hist[-1][0]) if hist else sgf.initial_player,
            size=sgf.size,
            komi=sgf.komi,
            initial_stones=sgf.initial_stones,
            source=(file, path.stat().st_mtime_ns),
            is_current=lambda: True,
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.get("/api/review/hint")
async def review_hint(file: str, moves: int) -> dict:
    """复盘推荐：对棋谱第 moves 手后的局面实时分析（无需整谱深度复盘）。

    供玩家逐手对照"我下的"与"AI 认为的正着"；响应结构同 /api/game/hint。
    棋谱不可变，同一引擎按 (file, moves) 复用快搜结果。
    """
    sgf, _f = _load_record(file)
    n = max(0, min(moves, len(sgf.moves)))
    cached = state._review_hint_cache.get((file, n))
    if cached:
        return cached
    hist = list(sgf.moves[:n])
    to_move = opponent(hist[-1][0]) if hist else sgf.initial_player
    try:
        engine = await state.engine.ensure_started()
        v = settings.HINT_VISITS if engine.is_gpu else settings.HINT_VISITS_CPU
        ana = await state.engine.analyze(
            hist,
            to_move=to_move,
            max_visits=v,
            size=sgf.size,
            komi=sgf.komi,
            initial_stones=sgf.initial_stones,
        )
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    data = _hint_data(ana, to_move, n)
    state._review_hint_cache[(file, n)] = data
    return data


@app.post("/api/hint/variation")
async def hint_variation(req: VariationReq) -> StreamingResponse:
    """只读推演，复盘和对局都从点击时的局面和候选主线出发。"""
    if (req.file is None) == (req.game_id is None):
        raise HTTPException(400, err_detail("move.illegal"))
    if (req.played and req.file is None) or (not req.played and req.pv[0] is None):
        raise HTTPException(400, err_detail("move.illegal"))
    played_color = None
    if req.file is not None:
        source, _ = _load_record(req.file)
        if req.moves > len(source.moves):
            raise HTTPException(409, err_detail("variation.stale"))
        if req.played:
            if req.moves == len(source.moves) or source.moves[req.moves][1] != req.pv[0]:
                raise HTTPException(409, err_detail("variation.stale"))
            played_color = source.moves[req.moves][0]
        history = source.moves[: req.moves]
        current = None
    else:
        g = _game()
        if g.id != req.game_id or g.status != STATUS_PLAYING or len(g.moves) != req.moves:
            raise HTTPException(409, err_detail("variation.stale"))
        source = g.cfg
        history = [(m.color, m.point) for m in g.moves]

        def current() -> bool:
            return (
                state.game is g
                and g.status == STATUS_PLAYING
                and history == [(m.color, m.point) for m in g.moves]
            )

    return StreamingResponse(
        variation_stream(
            state.engine,
            history,
            req.pv,
            limit=req.limit,
            size=source.size,
            komi=source.komi,
            initial_stones=source.initial_stones,
            initial_player=source.initial_player,
            played_color=played_color,
            current=current,
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.post("/api/review/takeover")
async def review_takeover(req: TakeoverReq) -> dict:
    """复盘接管：从棋谱第 moves 手的局面起，开一盘黑白皆由玩家执的试下对局。

    不限时、沿用棋谱贴目/棋盘尺寸/对局者名，终局不保存棋谱（cfg.takeover）。
    """
    sgf, _f = _load_record(req.file)
    n = max(0, min(req.moves, len(sgf.moves)))
    cfg = GameConfig(
        mode=MODE_PVP,
        komi=sgf.komi,
        size=sgf.size,
        time=settings.TimeSettings.presets()["free"],
        black_name=sgf.black_name,
        white_name=sgf.white_name,
        takeover=True,
        review_source=(req.file, n),
        initial_stones=sgf.initial_stones,
        initial_player=sgf.initial_player,
    )
    g = GameSession(cfg)
    try:
        g.seed_moves(list(sgf.moves[:n]))
        # 首手也在临时对局上校验，非法时保留当前对局和在途 AI。
        if req.point is not None:
            g.play(g.to_play, req.point)
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()
    state.game = g
    await state.hints.cancel_stale()
    state._hint_cache = None
    state._terr_cache = None
    state.emit_state()
    return g.snapshot() | {"clocks": g.clock_view()}


def _review_pick(ana: Analysis) -> dict | None:
    """保留一选自身的胜率和目差。停一手为一选时不能把次选落点存成一选。"""
    if ana.top_is_pass:
        return {
            "point": None,
            "winrate_black": ana.pass_winrate_black,
            "score_lead_black": ana.pass_score_lead_black,
        }
    pick = next((move for move in ana.best_moves if move.get("order") == 0), None)
    if pick is None:
        return None
    return {key: pick[key] for key in ("point", "winrate_black", "score_lead_black")}


@app.post("/api/review/analyze")
async def review_analyze(req: ReviewReq) -> dict:
    sgf, f = _load_record(req.file)
    job_key = req.file
    job: dict = state.review_jobs.get(job_key, {})
    if job and not job.get("done") and job.get("task") and not job["task"].done():
        return {
            "ok": True,
            "already_running": True,
            "progress": job["progress"],
            "analysis": job.get("analysis"),
        }
    job = {"progress": 0, "done": False}
    state.review_jobs[job_key] = job

    def check_engine(engine) -> None:
        if state.engine.engine is not engine:
            raise EngineError(code="engine.exited")

    async def _run() -> None:
        try:
            engine = await state.engine.ensure_started()
            visits = settings.review_visits(is_gpu=engine.is_gpu)
            moves = sgf.moves
            total = len(moves) + 1
            metadata = {
                "file": job_key,
                "visits": visits,
                "perspective": "black",
                "pick_version": 2,  # 旧缓存缺少一选目差，且可能将停一手的次选存成一选
                "model": engine.model.name,
                "backend": engine.backend,
                "record_mtime_ns": f.stat().st_mtime_ns,
            }
            cached = _read_review_analysis(f, sgf)
            if (
                not req.force
                and cached
                and all(
                    cached.get(key) == value
                    for key, value in metadata.items()
                    if key not in {"visits", "file"}
                )
                and str(cached.get("file")).replace("\\", "/") == job_key.replace("\\", "/")
                and cached.get("visits", 0) >= visits
                and len(cached.get("positions", [])) == total
            ):
                job.update(done=True, progress=total)
                await state.broadcast({"type": "review_done", "file": job_key, "total": total})
                return
            data: dict = metadata | {"opening": _review_opening(sgf), "positions": []}
            job["analysis"] = data
            hist: list[tuple[int, int | None]] = []
            to_move = sgf.initial_player
            for i in range(total):
                # 一轮复盘绑定同一实例，避免切换引擎后混合不同模型的曲线。
                check_engine(engine)
                ana = await engine.analyze(
                    hist,
                    to_move=to_move,
                    max_visits=visits,
                    size=sgf.size,
                    komi=sgf.komi,
                    initial_stones=sgf.initial_stones,
                )
                check_engine(engine)
                data["positions"].append(
                    {
                        "n": i,
                        "winrate_black": ana.winrate_black,
                        "score_lead_black": ana.score_lead_black,
                        "best": _review_pick(ana),
                        "ownership": [round(v, 3) for v in ana.ownership],
                    }
                )
                if i < len(moves):
                    c, p = moves[i]
                    hist.append((c, p))
                    to_move = BLACK + WHITE - c
                job["progress"] = i + 1
                await state.broadcast(
                    {
                        "type": "review_progress",
                        "file": job_key,
                        "done": i + 1,
                        "total": total,
                        "visits": visits,
                        "position": data["positions"][-1],
                    }
                )
            check_engine(engine)
            # 完整计算成功后原子替换缓存，中断不能破坏之前的有效曲线。
            output = f.with_suffix(".analysis.json")
            temporary = output.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(output)
            job["done"] = True
            job.pop("analysis", None)
            await state.broadcast({"type": "review_done", "file": job_key, "total": total})
        except Exception as e:
            log.exception("复盘分析失败: %s", e)
            job["error"] = str(e)
            job.pop("analysis", None)
            await state.broadcast({"type": "review_error", "file": job_key, "error": payload_of(e)})

    job["task"] = asyncio.create_task(_run())
    return {"ok": True}


# ── 引擎管理 ─────────────────────────────────────────────


@app.get("/api/engines/status")
async def engine_status() -> dict:
    st = state.engine.status()
    st["downloading"] = state.downloads.busy
    st["installed"] = {i: installed(i) for i in item_ids()}
    return st


@app.post("/api/engines/download")
async def engine_download(req: DownloadReq) -> dict:
    if state.downloads.busy:
        raise HTTPException(409, err_detail("download.busy"))

    loop = asyncio.get_running_loop()

    def on_progress(ev: dict) -> None:
        # 下载回调来自工作线程，只能回到主循环后创建广播任务。
        loop.call_soon_threadsafe(
            lambda: asyncio.create_task(state.broadcast({"type": "download", **ev}))
        )

    try:
        state.downloads.start(req.ids, on_progress)
    except DownloadError as e:
        raise HTTPException(409, err_detail(e.code, e.params)) from e

    # 仅成功下载后才重启以拾取新文件。保留显式选择，未选择时按安装状态推导。
    download_task = state.downloads.task
    assert download_task is not None

    async def _after() -> None:
        try:
            await download_task
        except Exception:
            log.exception("引擎下载未完成，保留当前进程")
            await state.broadcast({"type": "engine", "engine": state.engine.status()})
            return
        with contextlib.suppress(Exception):
            await state.hints.cancel_all()
            await state.engine.restart()
        # 引擎重启会杀死在途查询，AI 回合可能无人再驱动——清缓存并补排一次
        state._hint_cache = None
        state._terr_cache = None
        state._review_hint_cache.clear()
        state.schedule_ai()
        await state.broadcast({"type": "engine_restarted", "engine": state.engine.status()})

    asyncio.create_task(_after())
    return {"ok": True}


@app.post("/api/engines/select")
async def engine_select(req: SelectReq) -> dict:
    pkg = settings.PACKAGES.get(req.id)
    if pkg is None:
        raise HTTPException(400, err_detail("engine.bad_package", {"id": req.id}))
    if not package_installed(pkg):
        raise HTTPException(400, err_detail("engine.package_not_installed", {"id": req.id}))
    try:
        await state.hints.cancel_all()
        await state.engine.select(req.id)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    # 新引擎的判断与旧缓存无关；若正值 AI 回合，重启后需要重新驱动
    state._hint_cache = None
    state._terr_cache = None
    state._review_hint_cache.clear()
    state.schedule_ai()
    await state.broadcast({"type": "engine_restarted", "engine": state.engine.status()})
    return {"ok": True}


# ── WebSocket ────────────────────────────────────────────


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    state.clients.add(ws)
    try:
        if state.game:
            snap = state.game.snapshot()
            snap["clocks"] = state.game.clock_view()
            await ws.send_json({"type": "state", "game": snap})
        await ws.send_json({"type": "engine", "engine": state.engine.status()})
        while True:
            msg = await ws.receive_json()
            match msg.get("type"):
                case "ping":
                    await ws.send_json({"type": "pong", "t": time.time()})
    except WebSocketDisconnect:
        pass
    finally:
        state.clients.discard(ws)


# ── 生命周期 ─────────────────────────────────────────────


async def _ticker() -> None:
    """每 0.5s 驱动计时；状态变化或每秒广播时钟。"""
    last_bcast = 0.0
    while True:
        await asyncio.sleep(0.5)
        g = state.game
        if not g:
            continue
        changed = g.tick()
        now = time.monotonic()
        if changed:
            await state.hints.cancel_stale()
            if g.status == STATUS_ENDED:
                await finalize_game()
            state.emit_state()
        elif now - last_bcast >= 1.0 and g.status == STATUS_PLAYING:
            last_bcast = now
            state.emit_state(clocks_only=True)


@app.on_event("startup")
async def startup() -> None:
    state.ticker = asyncio.create_task(_ticker())

    async def _warm_engine() -> None:
        try:
            await state.engine.ensure_started()
            # 预热查询：触发模型加载/OpenCL 调优，并探测引擎实例是否卡死
            # （卡死会被 EngineManager 自动重启重试，避免对局中才暴露）
            await state.engine.analyze(
                [],
                to_move=BLACK,
                max_visits=5,
                size=settings.BOARD_SIZE,
                komi=settings.KOMI,
                timeout=300,
            )
            await state.broadcast({"type": "engine", "engine": state.engine.status()})
        except EngineError as e:
            log.warning("引擎不可用: %s", e)
            await state.broadcast({"type": "engine", "engine": state.engine.status()})

    asyncio.create_task(_warm_engine())


@app.on_event("shutdown")
async def shutdown() -> None:
    if state.ticker:
        state.ticker.cancel()
    if state._ai_task and not state._ai_task.done():
        state._ai_task.cancel()
    await state.hints.cancel_all()
    await state.engine.shutdown()


# ── 前端静态托管 ─────────────────────────────────────────


if settings.FRONTEND_DIST.exists():
    app.mount(
        "/assets",
        StaticFiles(directory=settings.FRONTEND_DIST / "assets"),
        name="assets",
    )

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(settings.FRONTEND_DIST / "index.html")


@app.exception_handler(HTTPException)
async def http_exc_handler(_req, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
