"""FastAPI 入口：对局 API + WebSocket 实时通道 + 前端静态托管。

用法：uv run python -m playgo
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import uuid
from typing import TYPE_CHECKING, Literal

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Request,
    WebSocket,
)
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection  # noqa: TC002

from playgo import runtime, settings
from playgo.contracts import NDJSON, StateReply
from playgo.downloader import DownloadError, DownloadManager, installed, item_ids
from playgo.errors import RecordError, err_detail, payload_of
from playgo.events import EventHub
from playgo.game import (
    MODE_PVP,
    STATUS_ENDED,
    STATUS_PLAYING,
    STATUS_SCORING,
    GameConfig,
    GameSession,
)
from playgo.hint_response import hint_data
from playgo.hints import HintService
from playgo.katago import Analysis, EngineError, EngineManager, package_installed
from playgo.library import RecordIndex
from playgo.local_access import exclusive
from playgo.record_import import EXTENSIONS, import_text
from playgo.records.identity import RecordStamp
from playgo.records.source import _load_record, _read_review_analysis, _record_key
from playgo.recovery import Checkpoint, RecoveryStore
from playgo.review.jobs import ReviewJobs
from playgo.review.routes import ReviewAPI
from playgo.review_quick import ReviewQuickCache
from playgo.rules import BLACK, EMPTY, WHITE, IllegalMove
from playgo.sessions import SessionCoordinator
from playgo.trials import TrialStore
from playgo.variations import variation_stream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from pathlib import Path


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("playgo.main")


async def _require_running(conn: HTTPConnection) -> None:
    if conn.scope.get("method") == "POST":
        version = conn.headers.get("x-playgo-build")
        if (
            settings.BUILD_ID != "source" or version is not None
        ) and version != f"{settings.BUILD_ID}/{settings.PROTOCOL}":
            raise HTTPException(409, err_detail("app.version_mismatch"))
    # FastAPI 读取请求体之后再检查，阻止已建立连接上的迟到请求。
    if current_state().exit_task is not None:
        raise HTTPException(503, err_detail("app.exiting"))


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    with exclusive(runtime.records_dir()):
        await startup()
        try:
            yield
        finally:
            await shutdown()


router = APIRouter()


def _required_analysis(value: Analysis | None) -> Analysis:
    if value is None:
        raise EngineError(code="engine.exited")
    return value


class AppState:
    def __init__(
        self,
        *,
        records: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        engine: EngineManager | None = None,
        recovery: RecoveryStore | None = None,
        trials: TrialStore | None = None,
        record_writer=None,
    ) -> None:
        self.records = records
        self.clock = clock
        self.record_writer = record_writer
        self.sessions = SessionCoordinator(self)
        self.game: GameSession | None = None
        self.recovery = recovery if recovery is not None else RecoveryStore()
        self.trials = trials if trials is not None else TrialStore()
        self.revision = uuid.uuid4().hex
        self.notifications: set[asyncio.Task] = set()
        self.saved_id: str | None = None
        self.saved_file: str | None = None
        self.engine = engine if engine is not None else EngineManager()
        self.hints = HintService()
        if isinstance(self.engine, EngineManager):
            self.engine.on_change = self.engine_changed
        self.downloads = DownloadManager()
        self.events = EventHub()
        self.instance_id = uuid.uuid4().hex
        self.state_seq = 0
        self.request_exit: Callable[[], None] | None = None
        self.exit_task: asyncio.Task | None = None
        self.warmup: asyncio.Task | None = None
        self.ticker: asyncio.Task | None = None
        self._ai_task: asyncio.Task | None = None
        # 缓存键为完整着法序列（悔棋重下同手数也会失效），值为分析结果
        self._hint_cache: tuple[tuple, Analysis] | None = None
        self._terr_cache: tuple[tuple, Analysis] | None = None
        self.quick_cache = ReviewQuickCache()
        self.reviews = ReviewJobs(self)
        self.library: RecordIndex | None = None

    async def engine_changed(self):
        """自动重试、切换和安装共享同一条失效通知，不中止引发重试的实战应答。"""
        self._hint_cache = None
        self._terr_cache = None
        self.quick_cache.clear()
        self.hints.cache.clear()
        await self.hints.cancel_stale()
        await self.broadcast({"type": "engine_restarted", "engine": self.engine.status()})

    def refresh_records(self) -> None:
        if self.library:
            self.library.start(force=True)

    async def broadcast(self, event: dict) -> None:
        await self.events.broadcast(event)

    def stamp(self) -> dict:
        return {"instance_id": self.instance_id, "state_seq": self.state_seq}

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
            **self.stamp(),
            "game": g.snapshot()
            | {
                "clocks": g.clock_view(),
                "saved_file": self.saved_file
                if g.id == self.saved_id and not self.recovery.finishing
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
                        self.spawn(self.auto_scoring(g))
                elif self._ai_needs_move() and (self._ai_task is None or self._ai_task.done()):
                    self.schedule_ai()
        # 同一局在等待期间进入读秒也会更新 revision，不视为换局。
        if self.game is not g:
            raise HTTPException(409, err_detail("game.stale"))
        if g is None:
            return self.view()
        return g.snapshot() | {
            "clocks": g.clock_view(),
            "session": self.session_info(),
            **self.stamp(),
        }

    def spawn(self, coro):
        """所有由当前应用发起的短期工作在关闭时一起收回。"""
        task = asyncio.create_task(coro)
        self.notifications.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task):
        self.notifications.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("后台任务中止", exc_info=error)

    def notify(self, event: dict) -> None:
        self.spawn(self.broadcast(event))

    def emit_state(self, *, clocks_only: bool = False) -> None:
        """构造并广播状态事件（fire-and-forget 任务）。"""
        g = self.game
        self.state_seq += 1
        if clocks_only and g:
            event = {
                **self.stamp(),
                "type": "clocks",
                "revision": self.revision,
                "clocks": g.clock_view(),
                "to_play": g.to_play,
                "status": g.status,
            }
        else:
            event = {"type": "state", **self.view()}
        self.notify(event)

    # ── AI 行棋编排 ─────────────────────────────────────

    def schedule_ai(self) -> None:
        self.stop_ai()
        if not self._ai_needs_move():
            return
        self._ai_task = self.spawn(self._ai_move())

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
                await self.sessions.finalize()
            log.exception("AI 行棋失败: %s", e)
            self.notify({"type": "error", "error": payload_of(e)})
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
            ana = _required_analysis(ana)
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
        position = g.position_id()
        sig = tuple((m.color, m.point) for m in g.moves)
        to_move = g.to_play
        pinned = self.engine.engine
        engine = await self.engine.ensure_started()
        if pinned is not None and engine is not pinned:
            return None
        gpu = engine.is_gpu
        if territory:
            v = visits or (settings.TERRITORY_VISITS if gpu else settings.TERRITORY_VISITS_CPU)
            cache = self._terr_cache
        else:
            v = visits or (settings.HINT_VISITS if gpu else settings.HINT_VISITS_CPU)
            cache = self._hint_cache
        key = (engine, position, v, territory)

        def current() -> bool:
            return self.game is g and g.position_id() == position and self.engine.engine is engine

        if not current():
            return None
        if cache and cache[0] == key:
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
        if not current():
            return None
        if territory:
            self._terr_cache = (key, ana)
        else:
            self._hint_cache = (key, ana)
        return ana


state = AppState()


def current_state() -> AppState:
    return runtime.active.get() or state


async def finalize_game() -> None:
    await current_state().sessions.finalize()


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


class TakeoverReq(SwitchReq):
    file: str
    record_version: str | None = None
    moves: int = Field(strict=True)  # 接管前已重放的手数（0 为起始局面，可能有摆子）
    point: int | None = None  # 点击复盘棋盘时一并落下首手，按钮接管时省略


class VariationReq(BaseModel):
    record_version: str | None = None
    position_id: str | None = None
    game_id: str | None = None
    file: str | None = None
    moves: int = Field(ge=0)
    pv: list[int | None] = Field(min_length=1, max_length=settings.VARIATION_REPLIES + 1)
    limit: Literal[10, 20] = 10
    played: bool = False  # 复盘原谱下一手，首着必须与棋谱相符，允许停一手


# ── REST API ─────────────────────────────────────────────


@router.get("/api/build")
async def build_identity() -> dict:
    return {"app": "PlayGo", "build": settings.BUILD_ID, "protocol": settings.PROTOCOL}


@router.get("/api/state", response_model=StateReply)
async def get_state() -> dict:
    local = current_state()
    return {
        "board_sizes": settings.BOARD_SIZES,
        **local.view(),
        "engine": local.engine.status(),
        "downloading": local.downloads.busy,
    }


@router.post("/api/app/exit")
async def exit_app(req: GameAction, request: Request) -> dict:
    """只有本机同源页面可以请求停止拥有当前应用的服务。"""
    local = current_state()
    host = request.headers.get("host", "")
    if (
        not request.client
        or request.client.host not in {"127.0.0.1", "::1"}
        or not re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?", host)
        or request.headers.get("origin") != f"{request.url.scheme}://{host}"
        or request.headers.get("content-type", "").split(";")[0].strip() != "application/json"
    ):
        raise HTTPException(403, err_detail("app.exit_forbidden"))
    if not local.request_exit:
        raise HTTPException(409, err_detail("app.exit_unavailable"))
    local.check(req.revision, required=True)
    if local.downloads.busy:
        raise HTTPException(409, err_detail("download.busy"))
    if local.recovery.pending is not None:
        raise HTTPException(409, err_detail("recovery.result_pending"))
    if local.recovery.error == "recovery.result_invalid":
        raise HTTPException(409, err_detail("recovery.result_invalid"))

    # 写盘成功前不打断原局，首次让出事件循环前禁止换局、计时和迟到的应手。
    g = local.game
    if g and g.cfg.takeover:
        local.save_trial(g, required=True)
    elif g and g.status != STATUS_ENDED:
        local.save(g, required=True)
    local.game = None
    local.revision = uuid.uuid4().hex
    local.stop_ai()
    local.engine.begin_shutdown()
    local.exit_task = asyncio.create_task(_finish_exit(local.request_exit))
    await asyncio.shield(local.exit_task)
    return {"exiting": True}


@router.post("/api/session/new")
async def guarded_new_game(req: NewGameReq) -> dict:
    """专用入口避免在确认期间服务退回旧协议时无条件创建新局。"""
    current_state().check(req.revision, required=True)
    return await new_game(req)


@router.post("/api/game/new")
async def new_game(req: NewGameReq) -> dict:
    local = current_state()
    if req.size not in settings.BOARD_SIZES:
        raise HTTPException(400, err_detail("game.bad_board_size"))
    difficulty = settings.normalize_difficulty(req.difficulty)
    style = "rank"
    if req.mode == "ai":
        if difficulty not in settings.DIFFICULTY_PRESETS:
            raise HTTPException(400, err_detail("game.bad_difficulty"))
        human_installed = local.engine.status()["human_sl"]["installed"]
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
    return await local.sessions.switch(req, GameSession(cfg))


def _game(req: GameAction | None = None, *, require_revision: bool = False) -> GameSession:
    local = current_state()
    local.check(req.revision if req else None, required=require_revision)
    if not local.game:
        raise HTTPException(400, err_detail("game.not_started"))
    return local.game


@router.post("/api/game/suspend")
async def suspend_game(req: GameAction) -> dict:
    return await current_state().sessions.suspend(req)


@router.post("/api/game/restore")
async def restore_game(req: SwitchReq) -> dict:
    return await current_state().sessions.restore(req)


@router.post("/api/game/retry-save")
async def retry_save(req: GameAction) -> dict:
    local = current_state()
    local.check(req.revision, required=True)
    if local.trials.error == "trial.save_failed" and local.game and local.game.cfg.takeover:
        local.save_trial(local.game, required=True)
        local.emit_state()
        return local.view()
    if local.recovery.error != "recovery.save_failed":
        raise HTTPException(409, err_detail("game.conflict"))
    if local.recovery.pending is not None:
        await local.sessions.finalize()
    else:
        g = _game()
        if g.cfg.takeover or g.status == STATUS_ENDED:
            raise HTTPException(409, err_detail("game.conflict"))
        local.save(g, required=True)
    local.emit_state()
    return local.view()


async def _move_error(g: GameSession, exc: IllegalMove) -> HTTPException:
    local = current_state()
    if exc.code == "game.ended_by_timeout":
        local.changed(g)
        await local.sessions.finalize()
        await local.hints.cancel_stale()
        local.emit_state()
    return HTTPException(400, err_detail(exc.code, exc.params))


@router.post("/api/game/move")
async def play_move(req: MoveReq) -> dict:
    local = current_state()
    g = _game(req)
    if local._ai_needs_move():
        raise HTTPException(409, err_detail("game.not_your_turn"))
    try:
        g.play(g.to_play, req.point)
    except IllegalMove as e:
        raise await _move_error(g, e) from e
    local.changed(g)
    await local.hints.cancel_stale()
    local.emit_state()
    if local.game is not g:
        return {"ok": True}
    local.schedule_ai()
    return {"ok": True}


@router.post("/api/game/pass")
async def pass_move(req: GameAction | None = None) -> dict:
    local = current_state()
    g = _game(req)
    if local._ai_needs_move():
        raise HTTPException(409, err_detail("game.not_your_turn"))
    try:
        g.pass_move(g.to_play)
    except IllegalMove as e:
        raise await _move_error(g, e) from e
    local.changed(g)
    await local.hints.cancel_stale()
    local.emit_state()
    if local.game is not g:
        return {"ok": True}
    if g.status == STATUS_SCORING:
        await local.auto_scoring()
    else:
        local.schedule_ai()
    return {"ok": True}


@router.post("/api/game/score")
async def request_score(req: GameAction | None = None) -> dict:
    """对弈中主动点目：引擎判定死活并给出预览（已在点目则幂等返回）。"""
    local = current_state()
    g = _game(req)
    if g.status == STATUS_ENDED:
        raise HTTPException(400, err_detail("game.ended"))
    entered = g.request_scoring()
    if g.status == STATUS_ENDED:
        local.stop_ai()
        exc = IllegalMove("超时判负", code="game.ended_by_timeout")
        raise await _move_error(g, exc)
    if entered:
        local.stop_ai()
        g.ai_thinking = False
        local.changed(g)
        await local.hints.cancel_stale()
        local.emit_state()
        if local.game is g:
            await local.auto_scoring()
    return {"ok": True, "score_preview": g.score_preview}


@router.post("/api/game/resign")
async def resign(req: ResignReq) -> dict:
    local = current_state()
    g = _game(req, require_revision=True)
    if g.status == STATUS_ENDED:
        raise HTTPException(400, err_detail("game.ended"))
    local.stop_ai()
    g.resign(req.color)
    local.changed(g)
    await local.sessions.finalize()
    await local.hints.cancel_stale()
    local.emit_state()
    return {"ok": True, "result": g.result}


@router.post("/api/game/undo")
async def undo(req: GameAction | None = None) -> dict:
    local = current_state()
    g = _game(req)
    n = g.undo()
    if not n:
        return {"ok": False, "undid": 0}
    local.stop_ai()
    g.ai_thinking = False
    local.changed(g)
    await local.hints.cancel_stale()
    local._hint_cache = None
    local._terr_cache = None
    local.emit_state()
    return {"ok": True, "undid": n}


@router.post("/api/game/dead-stones")
async def set_dead_stones(req: DeadStonesReq) -> dict:
    local = current_state()
    g = _game(req)
    if g.score_preview is None or any(
        not 0 <= p < len(g.board.grid) or not g.board.grid[p] for p in req.points
    ):
        raise HTTPException(409, err_detail("game.stale"))
    try:
        g.set_dead_stones(set(req.points))
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    local.changed(g)
    local.emit_state()
    return {"ok": True, "score_preview": g.score_preview}


@router.post("/api/game/confirm-score")
async def confirm_score(req: GameAction | None = None) -> dict:
    local = current_state()
    g = _game(req, require_revision=True)
    if g.status == STATUS_SCORING and g.score_preview is None:
        raise HTTPException(409, err_detail("game.stale"))
    try:
        g.confirm_score()
    except IllegalMove as e:
        raise HTTPException(400, err_detail(e.code, e.params)) from e
    local.changed(g)
    await local.sessions.finalize()
    await local.hints.cancel_stale()
    local.emit_state()
    return {"ok": True, "result": g.result}


@router.post("/api/game/resume")
async def resume_game(req: GameAction | None = None) -> dict:
    """拒绝点目结果，返回对弈（手数不动；若轮到 AI 则重新驱动行棋）。"""
    local = current_state()
    g = _game(req)
    if not g.resume():
        raise HTTPException(400, err_detail("scoring.not_active"))
    local.changed(g)
    await local.hints.cancel_stale()
    local.emit_state()
    if local.game is not g:
        return {"ok": True}
    local.schedule_ai()
    return {"ok": True}


def _analysis_game(position_id: str | None) -> GameSession:
    g = _game()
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


@router.get("/api/game/hint")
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


@router.get("/api/game/territory")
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


def _library() -> RecordIndex:
    local = current_state()
    if local.library is None or local.library.root != runtime.records_dir():
        local.library = RecordIndex(runtime.records_dir())
    return local.library


@router.get("/api/records")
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
    page = library.page(max(0, offset), min(100, max(1, limit)), current_state().reviews.active)
    return page if meta else page["items"]


@router.post("/api/records/cursor")
async def remember_cursor(req: CursorReq) -> dict:
    library = _library()
    if req.file not in library.entries:
        library.start(force=True)
        if library.task:
            await asyncio.shield(library.task)
    saved = library.remember(req.file, req.record_version, req.moves)
    if saved:
        await library.flush()
        if library.view_error:
            raise HTTPException(503, err_detail("record.cursor_failed"))
    return {"ok": saved}


@router.post("/api/records/import")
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
    folder = runtime.records_dir() / "imported"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{uuid.uuid4().hex}.sgf"
    target.write_text(text, encoding="utf-8", newline="")
    current_state().refresh_records()
    return {"file": target.relative_to(runtime.records_dir()).as_posix()}


@router.get("/api/records/{file_path:path}")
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
        g = _game()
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
            pinned=pinned,
            current=current,
        ),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/api/session/trial")
async def restore_trial(req: RestoreTrialReq) -> dict:
    """按稳定 ID 恢复，不能让另一页刷新后的第 2 个位置代替原来选中的棋局。"""
    local = current_state()
    local.check(req.revision, required=True)
    trial = next((item for item in local.trials.games if item.id == req.id), None)
    if trial is None or (local.game and local.game.id == req.id):
        raise HTTPException(409, err_detail("game.stale"))
    return await local.sessions.switch(req, trial.restore())


@router.post("/api/session/takeover")
async def guarded_takeover(req: TakeoverReq) -> dict:
    current_state().check(req.revision, required=True)
    return await review_takeover(req)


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
    return await current_state().sessions.switch(req, g)


review = ReviewAPI(current_state, review_takeover)
router.include_router(review.router)

# ── 引擎管理 ─────────────────────────────────────────────


@router.get("/api/engines/status")
async def engine_status() -> dict:
    local = current_state()
    st = local.engine.status()
    st["downloading"] = local.downloads.busy
    st["installed"] = {i: installed(i) for i in item_ids()}
    return st


@router.post("/api/engines/download")
async def engine_download(req: DownloadReq) -> dict:
    local = current_state()
    if local.downloads.busy:
        raise HTTPException(409, err_detail("download.busy"))

    loop = asyncio.get_running_loop()

    def on_progress(ev: dict) -> None:
        # 下载回调来自工作线程，只能回到主循环后创建广播任务。
        loop.call_soon_threadsafe(lambda: local.notify({"type": "download", **ev}))

    try:
        local.downloads.start(req.ids, on_progress)
    except DownloadError as e:
        raise HTTPException(409, err_detail(e.code, e.params)) from e

    # 仅成功下载后才重启以拾取新文件。保留显式选择，未选择时按安装状态推导。
    download_task = local.downloads.task
    assert download_task is not None

    async def _after() -> None:
        try:
            await download_task
        except Exception:
            log.exception("引擎下载未完成，保留当前进程")
            await local.broadcast({"type": "engine", "engine": local.engine.status()})
            return
        with contextlib.suppress(Exception):
            await local.hints.cancel_all(replaced=True)
            await local.engine.restart()
        # 引擎重启会杀死在途查询，AI 回合可能无人再驱动——清缓存并补排一次
        local.schedule_ai()

    local.spawn(_after())
    return {"ok": True}


@router.post("/api/engines/select")
async def engine_select(req: SelectReq) -> dict:
    local = current_state()
    pkg = settings.PACKAGES.get(req.id)
    if pkg is None:
        raise HTTPException(400, err_detail("engine.bad_package", {"id": req.id}))
    if not package_installed(pkg):
        raise HTTPException(400, err_detail("engine.package_not_installed", {"id": req.id}))
    try:
        await local.hints.cancel_all(replaced=True)
        await local.engine.select(req.id)
    except EngineError as e:
        raise HTTPException(503, err_detail(e.code, e.params)) from e
    # 新引擎的判断与旧缓存无关；若正值 AI 回合，重启后需要重新驱动
    local.schedule_ai()
    return {"ok": True}


# ── WebSocket ────────────────────────────────────────────


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    local = current_state()
    await local.events.connect(ws, local.view, local.engine.status)


# ── 生命周期 ─────────────────────────────────────────────


async def _ticker() -> None:
    """每 0.5s 驱动计时；状态变化或每秒广播时钟。"""
    local = current_state()
    last_bcast = 0.0
    while True:
        await asyncio.sleep(0.5)
        g = local.game
        if not g:
            continue
        changed = g.tick()
        now = runtime.now()
        if changed:
            local.changed(g)
            if g.status == STATUS_ENDED:
                await local.sessions.finalize()
            await local.hints.cancel_stale()
            local.emit_state()
        elif now - last_bcast >= 1.0 and g.status == STATUS_PLAYING:
            last_bcast = now
            previous = local.recovery.error
            local.periodic_save(g, now)
            local.emit_state(clocks_only=previous == local.recovery.error)


async def startup() -> None:
    local = current_state()
    runtime.records_dir().mkdir(parents=True, exist_ok=True)
    if isinstance(local.engine, EngineManager):
        settings.prepare_engine_dirs()
    local.recovery.load(runtime.records_dir())
    local.trials.load(runtime.records_dir())
    if local.recovery.pending is not None:
        await local.sessions.finalize()
    _library().start()
    local.ticker = asyncio.create_task(_ticker())

    async def _warm_engine() -> None:
        try:
            await local.engine.ensure_started()
            # 预热查询：触发模型加载/OpenCL 调优，并探测引擎实例是否卡死
            # （卡死会被 EngineManager 自动重启重试，避免对局中才暴露）
            await local.engine.analyze(
                [],
                to_move=BLACK,
                max_visits=5,
                size=settings.BOARD_SIZE,
                komi=settings.KOMI,
                timeout=300,
            )
            await local.broadcast({"type": "engine", "engine": local.engine.status()})
        except EngineError as e:
            log.warning("引擎不可用: %s", e)
            await local.broadcast({"type": "engine", "engine": local.engine.status()})

    local.warmup = asyncio.create_task(_warm_engine())


async def _stop_analysis() -> None:
    local = current_state()
    local.engine.begin_shutdown()
    tasks = [job["task"] for job in local.reviews.active.values() if job.get("task")]
    tasks.extend(local.notifications - {asyncio.current_task()})
    tasks.extend(t for t in (local.ticker, local.warmup, local._ai_task) if t)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    # 在协程第一次运行前取消的任务没有机会执行 finally。
    local.reviews.active.clear()
    local.reviews.recent.clear()
    await local.hints.cancel_all()
    await local.engine.shutdown()


async def _finish_exit(stop: Callable[[], None]) -> None:
    """不依赖发起退出的标签页保持连接。先回收引擎，再通知页面和服务。"""
    try:
        await _stop_analysis()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(current_state().broadcast({"type": "exiting"}), timeout=1)
        await current_state().events.close()
    finally:
        stop()


async def shutdown() -> None:
    local = current_state()
    g = local.game
    if local.recovery.pending is not None:
        await local.sessions.finalize()
    elif g and g.cfg.takeover:
        local.save_trial(g)
    elif g and g.status != STATUS_ENDED:
        local.save(g)
    if local.exit_task:
        await asyncio.shield(local.exit_task)
    else:
        await _stop_analysis()
    await local.events.close()
    if local.library:
        await local.library.close(cancel_scan=True)


async def http_exc_handler(_req, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


def create_app(
    *,
    records: Path | None = None,
    clock: Callable[[], float] = time.monotonic,
    engine: EngineManager | None = None,
    recovery: RecoveryStore | None = None,
    trials: TrialStore | None = None,
    record_writer=None,
    _default: bool = False,
) -> FastAPI:
    local = (
        state
        if _default
        else AppState(
            records=records,
            clock=clock,
            engine=engine,
            recovery=recovery,
            trials=trials,
            record_writer=record_writer,
        )
    )
    api = FastAPI(title="弈 · PlayGo", dependencies=[Depends(_require_running)], lifespan=_lifespan)
    api.state.playgo = local
    api.add_middleware(runtime.ApplicationScope, resolve=lambda: state if _default else local)
    api.exception_handler(HTTPException)(http_exc_handler)
    api.include_router(router)
    static = settings.FRONTEND_DIST
    if (static / "assets").is_dir() and (static / "index.html").is_file():
        api.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @api.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-store"})

    return api


app = create_app(_default=True)
