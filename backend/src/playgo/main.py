"""FastAPI 入口：对局 API + WebSocket 实时通道 + 前端静态托管。

用法：uv run python -m playgo
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import re
import time
import uuid
from typing import TYPE_CHECKING, Literal

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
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
from playgo.library import RecordIndex
from playgo.practice import PracticeReq, evaluate_choice
from playgo.record_import import EXTENSIONS, import_text
from playgo.recovery import Checkpoint, RecoveryStore
from playgo.review_cache import (
    append_position,
    load_prefix,
    read_analysis,
    review_opening,
    valid_position,
    write_complete,
)
from playgo.review_quick import ReviewQuickCache
from playgo.rules import BLACK, EMPTY, WHITE, IllegalMove, opponent
from playgo.sgf import SgfGame, parse_sgf, save_record
from playgo.trials import TrialStore
from playgo.variations import variation_stream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from pathlib import Path

    from playgo.katago import KataGoEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("playgo.main")


async def _require_running() -> None:
    # FastAPI 读取请求体之后再检查，阻止已建立连接上的迟到请求。
    if state.exit_task is not None:
        raise HTTPException(503, err_detail("app.exiting"))


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    await startup()
    try:
        yield
    finally:
        await shutdown()


app = FastAPI(title="弈 · PlayGo", dependencies=[Depends(_require_running)], lifespan=_lifespan)


class AppState:
    def __init__(self) -> None:
        self.game: GameSession | None = None
        self.recovery = RecoveryStore()
        self.trials = TrialStore()
        self.revision = uuid.uuid4().hex
        self._saved_id: str | None = None
        self._saved_file: str | None = None
        self.engine = EngineManager()
        self.hints = HintService()
        self.downloads = DownloadManager()
        self.clients: set[WebSocket] = set()
        self.request_exit: Callable[[], None] | None = None
        self.exit_task: asyncio.Task | None = None
        self.warmup: asyncio.Task | None = None
        self.ticker: asyncio.Task | None = None
        self._ai_task: asyncio.Task | None = None
        # 缓存键为完整着法序列（悔棋重下同手数也会失效），值为分析结果
        self._hint_cache: tuple[tuple[tuple[int, int | None], ...], Analysis] | None = None
        self._terr_cache: tuple[tuple[tuple[int, int | None], ...], Analysis] | None = None
        self._review_hint_cache = ReviewQuickCache()
        self.review_jobs: dict[str, dict] = {}  # file -> {progress, done, ...}
        self.review_lock = asyncio.Lock()
        # 登记和替换只互斥同一谱。后台搜索本身仍由 review_lock 串行化。
        self.review_controls: dict[str, asyncio.Lock] = {}
        self.library: RecordIndex | None = None

    def refresh_records(self) -> None:
        if self.library:
            self.library.start(force=True)

    async def broadcast(self, event: dict) -> None:
        dead = []
        for ws in tuple(self.clients):
            try:
                await ws.send_json(event)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def session_info(self) -> dict:
        return {
            "revision": self.revision,
            "paused": self.recovery.paused.summary() if self.recovery.paused else None,
            "recovered": self.recovery.recovered,
            "finishing": self.recovery.finishing,
            "error": self.recovery.error,
            "trials": [g.summary() for g in self.trials.games],
            "trial_error": self.trials.error,
        }

    def view(self) -> dict:
        g = self.game
        return {
            "game": g.snapshot()
            | {
                "clocks": g.clock_view(),
                "saved_file": self._saved_file
                if g.id == self._saved_id and not self.recovery.finishing
                else None,
            }
            if g
            else None,
            "session": self.session_info(),
        }

    def check(self, revision: str | None, *, required: bool = False) -> None:
        if (required or revision is not None) and revision != self.revision:
            raise HTTPException(409, err_detail("game.stale"))

    def save(self, g: GameSession, *, required: bool = False) -> Checkpoint | None:
        try:
            return self.recovery.write(g)
        except (OSError, ValueError) as exc:
            log.exception("保存未完棋局失败")
            if required:
                raise HTTPException(503, err_detail("recovery.save_failed")) from exc
            self.recovery.error = "recovery.save_failed"
            return None

    def save_trial(
        self, game: GameSession, previous: GameSession | None = None, *, required: bool = False
    ) -> None:
        try:
            self.trials.save(game, previous)
        except (OSError, ValueError) as exc:
            log.exception("保存试下失败")
            if required:
                raise HTTPException(503, err_detail("trial.save_failed")) from exc
            self.trials.error = "trial.save_failed"

    def periodic_save(self, g: GameSession, now: float) -> None:
        """走时期间记录余时，不使正在等待用户选择的确认失效。"""
        clock = g.clocks[g.to_play]
        if (
            self.game is g
            and g.status == STATUS_PLAYING
            and not g.cfg.takeover
            and not clock.unlimited
            and now - self.recovery.last_write >= (1 if clock.in_byo else 10)
        ):
            self.save(g)

    def changed(self, g: GameSession) -> None:
        """在首次让出事件循环前更新版本，避免两个标签页都通过同一次确认。"""
        if self.game is g:
            self.revision = uuid.uuid4().hex
            if g.cfg.takeover:
                self.save_trial(g)
            elif g.status != STATUS_ENDED:
                self.save(g)

    def stop_ai(self) -> None:
        if self._ai_task and not self._ai_task.done():
            self._ai_task.cancel()
        self._ai_task = None

    async def activate(self, g: GameSession | None) -> dict:
        """目标已校验且需要的存盘已完成，才交接活动会话。"""
        self.stop_ai()
        self.game = g
        self.revision = uuid.uuid4().hex
        revision = self.revision
        self._hint_cache = None
        self._terr_cache = None
        try:
            await self.hints.cancel_stale()
        finally:
            # 交接已经生效，即使请求被取消也要完成广播和 AI 调度。
            if self.game is g:
                self.emit_state()
                if g and g.status == STATUS_SCORING and g.score_preview is None:
                    if revision == self.revision:
                        asyncio.ensure_future(self.auto_scoring(g))
                elif self._ai_needs_move() and (self._ai_task is None or self._ai_task.done()):
                    self.schedule_ai()
        # 同一局在等待期间进入读秒也会更新 revision，不视为换局。
        if self.game is not g:
            raise HTTPException(409, err_detail("game.stale"))
        if g is None:
            return self.view()
        return g.snapshot() | {"clocks": g.clock_view(), "session": self.session_info()}

    def emit_state(self, *, clocks_only: bool = False) -> None:
        """构造并广播状态事件（fire-and-forget 任务）。"""
        g = self.game
        if clocks_only and g:
            event = {
                "type": "clocks",
                "revision": self.revision,
                "clocks": g.clock_view(),
                "to_play": g.to_play,
                "status": g.status,
            }
        else:
            event = {"type": "state", **self.view()}
        asyncio.ensure_future(self.broadcast(event))

    # ── AI 行棋编排 ─────────────────────────────────────

    def schedule_ai(self) -> None:
        self.stop_ai()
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
        task = self._ai_task

        def current() -> bool:
            # 同一盘悔棋重走也会重新调度，旧任务不能修改新任务的思考状态。
            return self.game is g and self._ai_task is task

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
            if (
                not current()
                or not self._ai_needs_move()
                or moves != [(m.color, m.point) for m in g.moves]
            ):
                return
            if point is None:
                g.pass_move(g.to_play)
            else:
                g.play(g.to_play, point)
            self.changed(g)
            await self.hints.cancel_stale()
        except (EngineError, IllegalMove) as e:
            if not current():
                return
            if g.status == STATUS_ENDED:
                self.changed(g)
                await finalize_game()
            log.exception("AI 行棋失败: %s", e)
            asyncio.ensure_future(self.broadcast({"type": "error", "error": payload_of(e)}))
        finally:
            if current():
                g.ai_thinking = False
                self.emit_state()
        # 若点目阶段到来（双停一手），触发自动死活判定
        if current() and g.status == STATUS_SCORING:
            await self.auto_scoring()

    # ── 终局自动点目 ─────────────────────────────────────

    async def auto_scoring(self, expected: GameSession | None = None) -> None:
        g = self.game
        if not g or (expected is not None and g is not expected) or g.status != STATUS_SCORING:
            return
        revision = self.revision

        def current() -> bool:
            return self.game is g and g.status == STATUS_SCORING and self.revision == revision

        try:
            await self.engine.ensure_started()
            if not current():
                return
            ana = await self.analyze_current(visits=None, territory=True)
            if not current():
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
            if not current():
                return
            g.enter_scoring(set())  # 无引擎时手动点目
        self.changed(g)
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


class DownloadReq(BaseModel):
    ids: list[str]


class SelectReq(BaseModel):
    id: str  # 对应 settings.PACKAGES 中的引擎包


class CursorReq(BaseModel):
    file: str
    record_version: str
    moves: int = Field(ge=0, strict=True)


class ReviewReq(BaseModel):
    file: str
    force: bool = False  # 自动进入复用合格缓存；手动按钮可强制重算
    record_version: str | None = None
    action: Literal["auto", "pause", "resume", "current"] = "auto"


class TakeoverReq(SwitchReq):
    file: str
    record_version: str | None = None
    moves: int = Field(strict=True)  # 接管前已重放的手数（0 为起始局面，可能有摆子）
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
        **state.view(),
        "engine": state.engine.status(),
        "downloading": state.downloads.busy,
    }


@app.post("/api/app/exit")
async def exit_app(req: GameAction, request: Request) -> dict:
    """只有本机同源页面可以请求停止拥有当前应用的服务。"""
    host = request.headers.get("host", "")
    if (
        not request.client
        or request.client.host not in {"127.0.0.1", "::1"}
        or not re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?", host)
        or request.headers.get("origin") != f"{request.url.scheme}://{host}"
        or request.headers.get("content-type", "").split(";")[0].strip() != "application/json"
    ):
        raise HTTPException(403, err_detail("app.exit_forbidden"))
    if not state.request_exit:
        raise HTTPException(409, err_detail("app.exit_unavailable"))
    state.check(req.revision, required=True)
    if state.downloads.busy:
        raise HTTPException(409, err_detail("download.busy"))
    if state.recovery.pending is not None:
        raise HTTPException(409, err_detail("recovery.result_pending"))
    if state.recovery.error == "recovery.result_invalid":
        raise HTTPException(409, err_detail("recovery.result_invalid"))

    # 写盘成功前不打断原局，首次让出事件循环前禁止换局、计时和迟到的应手。
    g = state.game
    if g and g.cfg.takeover:
        state.save_trial(g, required=True)
    elif g and g.status != STATUS_ENDED:
        state.save(g, required=True)
    state.game = None
    state.revision = uuid.uuid4().hex
    state.stop_ai()
    state.engine.begin_shutdown()
    state.exit_task = asyncio.create_task(_finish_exit(state.request_exit))
    await asyncio.shield(state.exit_task)
    return {"exiting": True}


@app.post("/api/session/new")
async def guarded_new_game(req: NewGameReq) -> dict:
    """专用入口避免在确认期间服务退回旧协议时无条件创建新局。"""
    state.check(req.revision, required=True)
    return await new_game(req)


@app.post("/api/game/new")
async def new_game(req: NewGameReq) -> dict:
    if req.size not in settings.BOARD_SIZES:
        raise HTTPException(400, err_detail("game.bad_board_size"))
    difficulty = settings.normalize_difficulty(req.difficulty)
    style = "rank"
    if req.mode == "ai":
        if difficulty not in settings.DIFFICULTY_PRESETS:
            raise HTTPException(400, err_detail("game.bad_difficulty"))
        human_installed = state.engine.status()["human_sl"]["installed"]
        # 开局只解析一次。安装模型、切换引擎不会改变正在进行的对局模式。
        style = (
            settings.default_ai_style(human_installed=human_installed)
            if req.ai_style == "auto"
            else req.ai_style
        )
        if style not in {"rank", "human"}:
            raise HTTPException(400, err_detail("game.bad_difficulty"))
        if style == "rank" and difficulty != "max" and difficulty not in settings.QUICK_RANKS:
            raise HTTPException(400, err_detail("game.quick_rank_unavailable"))
        if style == "human" and difficulty != "max" and not human_installed:
            raise HTTPException(400, err_detail("engine.human_model_required"))
    ts = settings.TimeSettings.presets().get(req.time_preset, settings.TimeSettings())
    ai_color = BLACK + WHITE - req.human_color if req.mode == "ai" else None
    cfg = GameConfig(
        mode=req.mode,
        size=req.size,
        difficulty=difficulty if req.mode == "ai" else settings.DEFAULT_DIFFICULTY,
        ai_style=style,
        human_color=req.human_color,
        komi=req.komi,
        time=ts,
        black_name="KataGo" if ai_color == BLACK else req.black_name,
        white_name="KataGo" if ai_color == WHITE else req.white_name,
    )
    return await _switch(req, GameSession(cfg))


def _game(req: GameAction | None = None, *, require_revision: bool = False) -> GameSession:
    state.check(req.revision if req else None, required=require_revision)
    if not state.game:
        raise HTTPException(400, err_detail("game.not_started"))
    return state.game


def _guard_switch(req: SwitchReq, target: GameSession, *, restoring: bool) -> Checkpoint | None:
    """只有正式棋需要用户决定保存或放弃。旧客户端的退出试下决定不删除试下。"""
    old = state.game
    trial = old is not None and old.cfg.takeover
    formal = old is not None and not trial and old.status != STATUS_ENDED
    replacing = not restoring and not target.cfg.takeover and state.recovery.paused is not None
    rotating = target.cfg.takeover and bool(state.trials.games)
    state.check(req.revision, required=req.decision is not None or restoring or trial or rotating)
    if state.recovery.finishing:
        raise HTTPException(409, err_detail("recovery.result_pending"))
    if formal and old and target.cfg.takeover:
        if req.decision != "suspend":
            raise HTTPException(409, err_detail("game.conflict"))
        return state.save(old, required=True)
    if formal or replacing:
        if req.decision != "discard":
            raise HTTPException(409, err_detail("game.conflict"))
    elif req.decision is not None and not (trial and req.decision == "discard"):
        raise HTTPException(409, err_detail("game.stale"))
    return None


async def _switch(req: SwitchReq, target: GameSession, *, restoring: bool = False) -> dict:
    """新旧试下一次写入。持久化成功前不改暂停状态、不取消 AI、不切换活动棋局。"""
    paused = _guard_switch(req, target, restoring=restoring)
    old = state.game if state.game and state.game.cfg.takeover else None
    if target.cfg.takeover:
        state.save_trial(target, old, required=True)
        if paused:
            state.recovery.paused = paused
            state.recovery.recovered = False
    else:
        if old:
            state.save_trial(old, required=True)
        state.save(target, required=True)
        state.recovery.paused = None
        state.recovery.recovered = False
    return await state.activate(target)


@app.post("/api/game/suspend")
async def suspend_game(req: GameAction) -> dict:
    state.check(req.revision, required=True)
    g = _game()
    if g.cfg.takeover or g.status == STATUS_ENDED or state.recovery.paused is not None:
        raise HTTPException(409, err_detail("game.conflict"))
    state.recovery.paused = state.save(g, required=True)
    state.recovery.recovered = False
    return await state.activate(None)


@app.post("/api/game/restore")
async def restore_game(req: SwitchReq) -> dict:
    state.check(req.revision, required=True)
    saved = state.recovery.paused
    if saved is None:
        raise HTTPException(409, err_detail("game.stale"))
    return await _switch(req, saved.restore(), restoring=True)


@app.post("/api/game/retry-save")
async def retry_save(req: GameAction) -> dict:
    state.check(req.revision, required=True)
    if state.trials.error == "trial.save_failed" and state.game and state.game.cfg.takeover:
        state.save_trial(state.game, required=True)
        state.emit_state()
        return state.view()
    if state.recovery.error != "recovery.save_failed":
        raise HTTPException(409, err_detail("game.conflict"))
    if state.recovery.pending is not None:
        await finalize_game()
    else:
        g = _game()
        if g.cfg.takeover or g.status == STATUS_ENDED:
            raise HTTPException(409, err_detail("game.conflict"))
        state.save(g, required=True)
    state.emit_state()
    return state.view()


async def _move_error(g: GameSession, exc: IllegalMove) -> HTTPException:
    if exc.code == "game.ended_by_timeout":
        state.changed(g)
        await finalize_game()
        await state.hints.cancel_stale()
        state.emit_state()
    return HTTPException(400, err_detail(exc.code, exc.params))


@app.post("/api/game/move")
async def play_move(req: MoveReq) -> dict:
    g = _game(req)
    if state._ai_needs_move():
        raise HTTPException(409, err_detail("game.not_your_turn"))
    try:
        g.play(g.to_play, req.point)
    except IllegalMove as e:
        raise await _move_error(g, e) from e
    state.changed(g)
    await state.hints.cancel_stale()
    state.emit_state()
    if state.game is not g:
        return {"ok": True}
    state.schedule_ai()
    return {"ok": True}


@app.post("/api/game/pass")
async def pass_move(req: GameAction | None = None) -> dict:
    g = _game(req)
    if state._ai_needs_move():
        raise HTTPException(409, err_detail("game.not_your_turn"))
    try:
        g.pass_move(g.to_play)
    except IllegalMove as e:
        raise await _move_error(g, e) from e
    state.changed(g)
    await state.hints.cancel_stale()
    state.emit_state()
    if state.game is not g:
        return {"ok": True}
    if g.status == STATUS_SCORING:
        await state.auto_scoring()
    else:
        state.schedule_ai()
    return {"ok": True}


@app.post("/api/game/score")
async def request_score(req: GameAction | None = None) -> dict:
    """对弈中主动点目：引擎判定死活并给出预览（已在点目则幂等返回）。"""
    g = _game(req)
    if g.status == STATUS_ENDED:
        raise HTTPException(400, err_detail("game.ended"))
    entered = g.request_scoring()
    if g.status == STATUS_ENDED:
        state.stop_ai()
        exc = IllegalMove("超时判负", code="game.ended_by_timeout")
        raise await _move_error(g, exc)
    if entered:
        state.stop_ai()
        g.ai_thinking = False
        state.changed(g)
        await state.hints.cancel_stale()
        state.emit_state()
        if state.game is g:
            await state.auto_scoring()
    return {"ok": True, "score_preview": g.score_preview}


@app.post("/api/game/resign")
async def resign(req: ResignReq) -> dict:
    g = _game(req, require_revision=True)
    if g.status == STATUS_ENDED:
        raise HTTPException(400, err_detail("game.ended"))
    state.stop_ai()
    g.resign(req.color)
    state.changed(g)
    await finalize_game()
    await state.hints.cancel_stale()
    state.emit_state()
    return {"ok": True, "result": g.result}


@app.post("/api/game/undo")
async def undo(req: GameAction | None = None) -> dict:
    g = _game(req)
    n = g.undo()
    if not n:
        return {"ok": False, "undid": 0}
    state.stop_ai()
    g.ai_thinking = False
    state.changed(g)
    await state.hints.cancel_stale()
    state._hint_cache = None
    state._terr_cache = None
    state.emit_state()
    return {"ok": True, "undid": n}


@app.post("/api/game/dead-stones")
async def set_dead_stones(req: DeadStonesReq) -> dict:
    g = _game(req)
    if g.score_preview is None or any(
        not 0 <= p < len(g.board.grid) or not g.board.grid[p] for p in req.points
    ):
        raise HTTPException(409, err_detail("game.stale"))
    try:
        g.set_dead_stones(set(req.points))
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    state.changed(g)
    state.emit_state()
    return {"ok": True, "score_preview": g.score_preview}


@app.post("/api/game/confirm-score")
async def confirm_score(req: GameAction | None = None) -> dict:
    g = _game(req, require_revision=True)
    if g.status == STATUS_SCORING and g.score_preview is None:
        raise HTTPException(409, err_detail("game.stale"))
    try:
        g.confirm_score()
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    state.changed(g)
    await finalize_game()
    await state.hints.cancel_stale()
    state.emit_state()
    return {"ok": True, "result": g.result}


@app.post("/api/game/resume")
async def resume_game(req: GameAction | None = None) -> dict:
    """拒绝点目结果，返回对弈（手数不动；若轮到 AI 则重新驱动行棋）。"""
    g = _game(req)
    if not g.resume():
        raise HTTPException(400, err_detail("scoring.not_active"))
    state.changed(g)
    await state.hints.cancel_stale()
    state.emit_state()
    if state.game is not g:
        return {"ok": True}
    state.schedule_ai()
    return {"ok": True}


async def finalize_game() -> None:
    """先固化终局，再存谱和清理。重启时可以没有活动会话。"""
    g = state.game
    store = state.recovery
    if store.pending is None and (
        not g or g.status != STATUS_ENDED or g.cfg.takeover or state._saved_id == g.id
    ):
        return
    try:
        pending = store.prepare_result(g, settings.RECORDS_DIR)
        path = save_record(pending.record, settings.RECORDS_DIR)
        if state._saved_id != pending.game_id:
            state._saved_id = pending.game_id
            state._saved_file = path.relative_to(settings.RECORDS_DIR).as_posix()
            asyncio.ensure_future(
                state.broadcast(
                    {"type": "saved", "path": str(path.relative_to(settings.PROJECT_DIR))}
                )
            )
            log.info("棋谱已保存: %s", path)
        store.complete_result()
        state.refresh_records()
    except (OSError, ValueError):
        log.exception("终局存谱或清理恢复记录失败")
        store.error = "recovery.save_failed"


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
        "visits": ana.visits,
        "winrate_black": ana.winrate_black,
        "score_lead_black": ana.score_lead_black,
        "ownership": ana.ownership,
    }


# ── 棋谱库与复盘 ─────────────────────────────────────────


def _library() -> RecordIndex:
    if state.library is None or state.library.root != settings.RECORDS_DIR:
        state.library = RecordIndex(settings.RECORDS_DIR)
    return state.library


@app.get("/api/records")
async def records(
    offset: int = 0, limit: int = 30, meta: bool = False, refresh: bool = False
) -> dict | list[dict]:
    library = _library()
    library.start(force=refresh, verify=refresh)
    if not library.first.is_set():
        if meta:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(library.first.wait(), 0.07)
        else:
            await library.first.wait()
    page = library.page(max(0, offset), min(100, max(1, limit)), state.review_jobs)
    return page if meta else page["items"]


@app.post("/api/records/cursor")
async def remember_cursor(req: CursorReq) -> dict:
    library = _library()
    if req.file not in library.entries:
        library.start(force=True)
        if library.task:
            await asyncio.shield(library.task)
    return {"ok": library.remember(req.file, req.record_version, req.moves)}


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
    state.refresh_records()
    return {"file": target.relative_to(settings.RECORDS_DIR).as_posix()}


def _record_path(file_path: str) -> Path:
    """校验真实文件，并合并相对路径里的分隔符和点目录。"""
    folder = settings.RECORDS_DIR.resolve()
    f = (folder / file_path.replace("\\", "/")).resolve()
    if not f.is_relative_to(folder) or not f.is_file() or f.suffix.lower() != ".sgf":
        raise HTTPException(404, err_detail("record.not_found"))
    return f


def _record_key(path: Path) -> str:
    return path.relative_to(settings.RECORDS_DIR.resolve()).as_posix()


def _read_record(file_path: str) -> tuple[bytes, Path, str]:
    f = _record_path(file_path)
    try:
        raw = f.read_bytes()
    except OSError as exc:
        raise HTTPException(404, err_detail("record.not_found")) from exc
    return raw, f, hashlib.sha256(raw).hexdigest()


def _parse_record(raw: bytes) -> SgfGame:
    try:
        return parse_sgf(raw)
    except RecordError as exc:
        raise HTTPException(400, err_detail(exc.code, exc.params)) from exc
    except (ValueError, LookupError) as exc:
        raise HTTPException(400, err_detail("record.invalid_sgf")) from exc


def _load_record(file_path: str) -> tuple[SgfGame, Path, str]:
    raw, path, version = _read_record(file_path)
    return _parse_record(raw), path, version


@app.get("/api/records/{file_path:path}")
async def record_detail(file_path: str) -> dict:
    g, f, version = await asyncio.to_thread(_load_record, file_path)
    file_path = _record_key(f)
    analysis = await asyncio.to_thread(_read_review_analysis, f, g)
    if analysis and analysis.get("record_version", version) != version:
        analysis = None
    return {
        "file": file_path,
        "record_version": version,
        "player_color": g.player_color
        if not file_path.replace("\\", "/").startswith("imported/")
        else None,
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


def _read_review_analysis(f: Path, game: SgfGame) -> dict | None:
    return read_analysis(f, review_opening(game), game.size, len(game.moves) + 1)


@app.get("/api/review/hint/stream")
async def review_hint_stream(file: str, moves: int) -> StreamingResponse:
    sgf, path, _ = _load_record(file)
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


def _check_quick_source(file: str, path: Path, version: str) -> None:
    # 同一份字节已解析过。仅在内容变化时重验新谱，区分损坏与正常换谱。
    raw, current, digest = _read_record(file)
    if current != path or digest != version:
        _parse_record(raw)
        raise HTTPException(409, err_detail("record.stale"))


def _quick_visits(manager: EngineManager, engine: KataGoEngine) -> int:
    if state.exit_task is not None:
        raise HTTPException(503, err_detail("app.exiting"))
    if manager is not state.engine or not manager.is_current(engine):
        raise HTTPException(503, err_detail("engine.exited"))
    return settings.HINT_VISITS if engine.is_gpu else settings.HINT_VISITS_CPU


@app.get("/api/review/hint")
async def review_hint(file: str, moves: int, record_version: str, response: Response) -> dict:
    """原谱前缀的单次补算。文件版本取自打开详情时读取的原始字节。"""
    sgf, path, version = await asyncio.to_thread(_load_record, file)
    if version != record_version or not 0 <= moves <= len(sgf.moves):
        raise HTTPException(409, err_detail("record.stale"))
    cache = state._review_hint_cache
    manager = state.engine
    try:
        engine = await manager.ensure_started()
        visits = _quick_visits(manager, engine)
        key = (path, version, moves, visits)
        data = cache.get(engine, key)
        if data is None:
            hist = list(sgf.moves[:moves])
            to_move = opponent(hist[-1][0]) if hist else sgf.initial_player
            ana = await manager.analyze(
                hist,
                to_move=to_move,
                max_visits=visits,
                size=sgf.size,
                komi=sgf.komi,
                initial_stones=sgf.initial_stones,
            )
            data = _hint_data(ana, to_move, moves) | {"record_version": version}
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    # 即使命中缓存，等待引擎就绪期间也可能换谱。终检之后直到发布不再让出执行权。
    await asyncio.to_thread(_check_quick_source, file, path, version)
    if _quick_visits(manager, engine) != visits:
        raise HTTPException(503, err_detail("engine.exited"))
    cache.remember(engine, key, data)
    response.headers["Cache-Control"] = "no-store"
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
        source, _, _ = _load_record(req.file)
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


@app.post("/api/session/trial")
async def restore_trial(req: RestoreTrialReq) -> dict:
    """按稳定 ID 恢复，不能让另一页刷新后的第 2 个位置代替原来选中的棋局。"""
    state.check(req.revision, required=True)
    trial = next((item for item in state.trials.games if item.id == req.id), None)
    if trial is None or (state.game and state.game.id == req.id):
        raise HTTPException(409, err_detail("game.stale"))
    return await _switch(req, trial.restore())


@app.post("/api/session/takeover")
async def guarded_takeover(req: TakeoverReq) -> dict:
    state.check(req.revision, required=True)
    return await review_takeover(req)


@app.post("/api/review/takeover")
async def review_takeover(req: TakeoverReq) -> dict:
    """复盘接管：从棋谱第 moves 手的局面起，开一盘黑白皆由玩家执的试下对局。

    不限时、沿用棋谱贴目/棋盘尺寸/对局者名，终局不保存棋谱（cfg.takeover）。
    """
    sgf, _, version = _load_record(req.file)
    if req.record_version != version or not 0 <= req.moves <= len(sgf.moves):
        raise HTTPException(409, err_detail("record.stale"))
    n = req.moves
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
    g.review_version = version
    try:
        g.seed_moves(list(sgf.moves[:n]))
        # 首手也在临时对局上校验，非法时保留当前对局和在途 AI。
        if req.point is not None:
            g.play(g.to_play, req.point)
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    return await _switch(req, g)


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


@app.post("/api/review/practice", response_model=None)
async def practice(req: PracticeReq) -> dict | StreamingResponse:
    sgf, path, version = _load_record(req.file)
    if version != req.record_version or req.n > len(sgf.moves):
        raise HTTPException(409, err_detail("record.stale"))
    data = state.review_jobs.get(_record_key(path), {}).get("analysis")
    if not req.matches(data, sgf.size**2):
        # 重算期间旧完整缓存仍可匹配原题；两者都不符时禁止静默改题。
        data = await asyncio.to_thread(_read_review_analysis, path, sgf)
    if not data or not req.matches(data, sgf.size**2):
        raise HTTPException(409, err_detail("practice.unavailable"))
    if req.line is None:
        result = await evaluate_choice(sgf, req, data, state.engine)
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
            current=lambda: state.engine.engine is engine,
        ),
        media_type="application/x-ndjson",
    )


def _review_progress(job: dict) -> dict:
    return {
        "status": job["status"],
        "progress": job["progress"],
        "total": job["total"],
        "eta": job.get("eta"),
        "record_version": job["version"],
    }


async def _review_status(file: str, job: dict, *, snapshot: bool = False) -> None:
    event = {"type": "review_status", "file": file, **_review_progress(job)}
    if snapshot:
        event["analysis"] = job.get("analysis")
    await state.broadcast(event)


def _review_matches(data: dict | None, metadata: dict, game: SgfGame) -> bool:
    if not data or not isinstance(data.get("positions"), list):
        return False
    return (
        all(data.get(k) == v for k, v in metadata.items() if k not in {"visits", "file"})
        and str(data.get("file")).replace("\\", "/") == metadata["file"].replace("\\", "/")
        and type(data.get("visits")) is int
        and data["visits"] >= metadata["visits"]
        and len(data["positions"]) == len(game.moves) + 1
        and all(valid_position(p, n, game.size**2) for n, p in enumerate(data["positions"]))
    )


def _verify_source(path: Path, version: str) -> None:
    if hashlib.sha256(path.read_bytes()).hexdigest() != version:
        raise RecordError(code="record.stale")


def _check_review(job: dict, path: Path) -> None:
    if state.engine.engine is not job["engine"]:
        raise EngineError(code="engine.exited")
    stat = path.stat()
    if stat.st_mtime_ns != job["mtime"] or stat.st_size != job["size"]:
        raise RecordError(code="record.stale")


async def _review_write(func, *args):
    # 取消协程不会中断文件线程。完成本次写入才允许后继任务复用相同临时路径。
    write = asyncio.create_task(asyncio.to_thread(func, *args))
    try:
        return await asyncio.shield(write)
    except asyncio.CancelledError:
        await write
        raise


def _check_positions(valid: bool) -> None:
    if not valid:
        raise EngineError(code="review.invalid_result")


async def _advance_review(
    job: dict, game: SgfGame, path: Path, partial: Path, metadata: dict
) -> None:
    engine = job["engine"]
    total = job["total"]
    times: list[float] = []
    while job["progress"] < total:
        await job["gate"].wait()
        if state.review_lock.locked():
            job["status"] = "queued"
            await _review_status(metadata["file"], job)
        async with state.review_lock:
            if not job["gate"].is_set():
                continue
            if job["status"] == "queued":
                job["status"] = "running"
                await _review_status(metadata["file"], job)
            while job["progress"] < total and job["gate"].is_set():
                _check_review(job, path)
                n = job["progress"]
                start = time.monotonic()
                ana = await engine.analyze(
                    list(game.moves[:n]),
                    to_move=opponent(game.moves[n - 1][0]) if n else game.initial_player,
                    max_visits=metadata["visits"],
                    size=game.size,
                    komi=game.komi,
                    initial_stones=game.initial_stones,
                    priority=-100,
                    strict_review=True,
                )
                _check_review(job, path)
                position = {
                    "n": n,
                    "winrate_black": ana.winrate_black,
                    "score_lead_black": ana.score_lead_black,
                    "best": _review_pick(ana),
                    "ownership": ana.ownership,
                }
                _check_positions(valid_position(position, n, game.size**2))
                # 先验证未经舍入的原始值，避免越界值和布尔值被取整为合法归属。
                position["ownership"] = [round(v, 3) for v in ana.ownership]
                await _review_write(append_position, partial, metadata, position)
                _check_review(job, path)
                job["analysis"]["positions"].append(position)
                job["progress"] = n + 1
                times.append(time.monotonic() - start)
                if len(times) >= 3:
                    job["eta"] = round(sum(times[-12:]) / min(12, len(times)) * (total - n - 1))
                await state.broadcast(
                    {
                        "type": "review_progress",
                        **_review_progress(job),
                        "file": metadata["file"],
                        "model": metadata["model"],
                        "backend": metadata["backend"],
                        "visits": metadata["visits"],
                        "done": n + 1,
                        "position": position,
                    }
                )


async def _run_review(job: dict, req: ReviewReq, game: SgfGame, path: Path) -> None:
    try:
        engine = job["engine"] = await state.engine.ensure_started()
        _check_review(job, path)
        metadata = {
            "file": req.file,
            "visits": settings.review_visits(is_gpu=engine.is_gpu),
            "perspective": "black",
            "pick_version": 2,
            "model": engine.model.name,
            "backend": engine.backend,
            "record_mtime_ns": job["mtime"],
            "record_size": job["size"],
            "record_version": job["version"],
            "opening": review_opening(game),
        }
        partial = path.with_suffix(".analysis.partial.ndjson")
        total = job["total"]
        cached = None if req.force else await asyncio.to_thread(_read_review_analysis, path, game)
        prefix = (
            []
            if req.force
            else await asyncio.to_thread(load_prefix, partial, metadata, total, game.size)
        )
        if prefix or not _review_matches(cached, metadata, game):
            data = metadata | {"positions": prefix}
            job.update(analysis=data, progress=len(prefix))
            if prefix:
                await _review_status(req.file, job, snapshot=True)
            await _advance_review(job, game, path, partial, metadata)
            output = path.with_suffix(".analysis.json")
            _check_positions(_review_matches(data, metadata, game))
            temporary = await _review_write(write_complete, output, data)
            await asyncio.to_thread(_verify_source, path, job["version"])
            _check_review(job, path)
            temporary.replace(output)
            with contextlib.suppress(OSError):
                partial.unlink(missing_ok=True)
        job.update(done=True, status="done", progress=total)
        state.refresh_records()
        job.pop("analysis", None)
        await state.broadcast(
            {
                "type": "review_done",
                "file": req.file,
                "total": total,
                "record_version": job["version"],
            }
        )
    except Exception as exc:
        log.exception("复盘分析失败: %s", exc)
        job.update(error=str(exc), status="error")
        job.pop("analysis", None)
        await state.broadcast(
            {
                "type": "review_error",
                "file": req.file,
                "error": payload_of(exc),
                "record_version": job["version"],
            }
        )


@app.post("/api/review/analyze")
async def review_analyze(req: ReviewReq) -> dict:
    key = _record_key(_record_path(req.file))
    async with state.review_controls.setdefault(key, asyncio.Lock()):
        return await _submit_review(req.model_copy(update={"file": key}))


async def _submit_review(req: ReviewReq) -> dict:
    sgf, path, version = _load_record(req.file)
    if req.record_version is not None and req.record_version != version:
        raise HTTPException(409, err_detail("record.stale"))
    job = state.review_jobs.get(req.file)
    pause = req.action in {"pause", "current"}
    if job and job.get("task") and not job["task"].done():
        if job["version"] != version or (
            job["status"] == "paused"
            and (
                req.force
                or (
                    req.action == "resume"
                    and job.get("engine") is not None
                    and job["engine"] is not state.engine.engine
                )
            )
        ):
            job["task"].cancel()
            await asyncio.gather(job["task"], return_exceptions=True)
            # 取消期间文件可能再次被外部替换，不能把旧请求套到新内容。
            sgf, path, version = _load_record(req.file)
            if req.record_version is not None and req.record_version != version:
                raise HTTPException(409, err_detail("record.stale"))
        else:
            if pause:
                job["gate"].clear()
                job["status"] = "paused"
            elif req.action == "resume" and job["status"] == "paused":
                job["status"] = "queued" if state.review_lock.locked() else "running"
                job["gate"].set()
            if req.action != "auto":
                await _review_status(req.file, job)
            return {
                "ok": True,
                "already_running": True,
                **_review_progress(job),
                "analysis": job.get("analysis"),
            }
    if pause:
        return {"ok": True, "status": "done" if job and job.get("done") else "paused"}
    stat = path.stat()
    gate = asyncio.Event()
    gate.set()
    job = {
        "progress": 0,
        "done": False,
        "total": len(sgf.moves) + 1,
        "status": "queued" if state.review_lock.locked() else "running",
        "gate": gate,
        "version": version,
        "mtime": stat.st_mtime_ns,
        "size": stat.st_size,
    }
    state.review_jobs[req.file] = job
    job["task"] = asyncio.create_task(_run_review(job, req, sgf, path))
    return {"ok": True, **_review_progress(job)}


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
        await ws.send_json({"type": "state", **state.view()})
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
            state.changed(g)
            if g.status == STATUS_ENDED:
                await finalize_game()
            await state.hints.cancel_stale()
            state.emit_state()
        elif now - last_bcast >= 1.0 and g.status == STATUS_PLAYING:
            last_bcast = now
            previous = state.recovery.error
            state.periodic_save(g, now)
            state.emit_state(clocks_only=previous == state.recovery.error)


async def startup() -> None:
    state.recovery.load(settings.RECORDS_DIR)
    state.trials.load(settings.RECORDS_DIR)
    if state.recovery.pending is not None:
        await finalize_game()
    _library().start()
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

    state.warmup = asyncio.create_task(_warm_engine())


async def _stop_analysis() -> None:
    state.engine.begin_shutdown()
    tasks = [job["task"] for job in state.review_jobs.values() if job.get("task")]
    tasks.extend(t for t in (state.ticker, state.warmup, state._ai_task) if t)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await state.hints.cancel_all()
    await state.engine.shutdown()


async def _finish_exit(stop: Callable[[], None]) -> None:
    """不依赖发起退出的标签页保持连接。先回收引擎，再通知页面和服务。"""
    try:
        await _stop_analysis()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(state.broadcast({"type": "exiting"}), timeout=1)
    finally:
        stop()


async def shutdown() -> None:
    g = state.game
    if state.recovery.pending is not None:
        await finalize_game()
    elif g and g.cfg.takeover:
        state.save_trial(g)
    elif g and g.status != STATUS_ENDED:
        state.save(g)
    if state.exit_task:
        await asyncio.shield(state.exit_task)
    else:
        await _stop_analysis()
    if state.library:
        await state.library.close(cancel_scan=True)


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
