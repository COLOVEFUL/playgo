"""活动局的唯一写入者。命令先判版本，落盘与换局之间不并行。"""

from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from playgo import runtime, settings
from playgo.errors import err_detail, payload_of
from playgo.game import (
    MODE_PVP,
    STATUS_ENDED,
    STATUS_PLAYING,
    STATUS_SCORING,
    GameConfig,
    GameSession,
)
from playgo.katago import Analysis, EngineError
from playgo.records.source import _load_record
from playgo.rules import BLACK, EMPTY, WHITE, IllegalMove
from playgo.sgf import save_record

if TYPE_CHECKING:
    from playgo.inputs import (
        DeadStonesReq,
        GameAction,
        MoveReq,
        NewGameReq,
        ResignReq,
        RestoreTrialReq,
        SwitchReq,
        TakeoverReq,
    )
    from playgo.recovery import Checkpoint

log = logging.getLogger(__name__)


class SessionError(Exception):
    def __init__(self, status: int, detail: dict):
        super().__init__(detail.get("code"))
        self.status = status
        self.detail = detail


def _required_analysis(value: Analysis | None) -> Analysis:
    if value is None:
        raise EngineError(code="engine.exited")
    return value


class SessionCoordinator:
    def __init__(self, state):
        self.state = state
        self.game: GameSession | None = None
        self.revision = uuid.uuid4().hex
        self.ai_task: asyncio.Task | None = None
        self.last_clock = 0.0

    def _guard_switch(self, req, target: GameSession, *, restoring: bool) -> Checkpoint | None:
        """只有正式棋需要用户决定保存或放弃。旧客户端的退出试下决定不删除试下。"""
        old = self.game
        trial = old is not None and old.cfg.takeover
        formal = old is not None and not trial and old.status != STATUS_ENDED
        replacing = (
            not restoring and not target.cfg.takeover and self.state.recovery.paused is not None
        )
        rotating = target.cfg.takeover and bool(self.state.trials.games)
        self.check(
            req.revision, required=req.decision is not None or restoring or trial or rotating
        )
        if self.state.recovery.finishing:
            raise SessionError(409, err_detail("recovery.result_pending"))
        if formal and old and target.cfg.takeover:
            if req.decision != "suspend":
                raise SessionError(409, err_detail("game.conflict"))
            return self.save(old, required=True)
        if formal or replacing:
            if req.decision != "discard":
                raise SessionError(409, err_detail("game.conflict"))
        elif req.decision is not None and not (trial and req.decision == "discard"):
            raise SessionError(409, err_detail("game.stale"))
        return None

    async def switch(self, req, target: GameSession, *, restoring: bool = False) -> dict:
        """新旧试下一次写入。持久化成功前不改暂停状态、不取消 AI、不切换活动棋局。"""
        paused = self._guard_switch(req, target, restoring=restoring)
        old = self.game if self.game and self.game.cfg.takeover else None
        if target.cfg.takeover:
            self.save_trial(target, old, required=True)
            if paused:
                self.state.recovery.paused = paused
                self.state.recovery.recovered = False
        else:
            if old:
                self.save_trial(old, required=True)
            self.save(target, required=True)
            self.state.recovery.paused = None
            self.state.recovery.recovered = False
        return await self.activate(target)

    async def suspend(self, req) -> dict:
        self.check(req.revision, required=True)
        g = self.game
        if g is None:
            raise SessionError(400, err_detail("game.not_started"))
        if g.cfg.takeover or g.status == STATUS_ENDED or self.state.recovery.paused is not None:
            raise SessionError(409, err_detail("game.conflict"))
        self.state.recovery.paused = self.save(g, required=True)
        self.state.recovery.recovered = False
        return await self.activate(None)

    async def restore(self, req) -> dict:
        self.check(req.revision, required=True)
        saved = self.state.recovery.paused
        if saved is None:
            raise SessionError(409, err_detail("game.stale"))
        return await self.switch(req, saved.restore(), restoring=True)

    async def finalize(self) -> None:
        """先固化终局，再存谱和清理。重启时可以没有活动会话。"""
        g = self.game
        store = self.state.recovery
        if store.pending is None and (
            not g or g.status != STATUS_ENDED or g.cfg.takeover or self.state.saved_id == g.id
        ):
            return
        try:
            pending = store.prepare_result(g, runtime.records_dir())
            path = (self.state.record_writer or save_record)(pending.record, runtime.records_dir())
            if self.state.saved_id != pending.game_id:
                self.state.saved_id = pending.game_id
                self.state.saved_file = path.relative_to(runtime.records_dir()).as_posix()
                self.state.notify(
                    {"type": "saved", "path": str(Path("records") / self.state.saved_file)}
                )
                log.info("棋谱已保存: %s", path)
            store.complete_result()
            self.state.refresh_records()
        except (OSError, ValueError):
            log.exception("终局存谱或清理恢复记录失败")
            store.error = "recovery.save_failed"

    def check(self, revision: str | None, *, required: bool = False) -> None:
        if (required or revision is not None) and revision != self.revision:
            raise SessionError(409, err_detail("game.stale"))

    def save(self, g: GameSession, *, required: bool = False) -> Checkpoint | None:
        try:
            return self.state.recovery.write(g)
        except (OSError, ValueError) as exc:
            log.exception("保存未完棋局失败")
            if required:
                raise SessionError(503, err_detail("recovery.save_failed")) from exc
            self.state.recovery.error = "recovery.save_failed"
            return None

    def save_trial(
        self, game: GameSession, previous: GameSession | None = None, *, required: bool = False
    ) -> None:
        try:
            self.state.trials.save(game, previous)
        except (OSError, ValueError) as exc:
            log.exception("保存试下失败")
            if required:
                raise SessionError(503, err_detail("trial.save_failed")) from exc
            self.state.trials.error = "trial.save_failed"

    def periodic_save(self, g: GameSession, now: float) -> None:
        """走时期间记录余时，不使正在等待用户选择的确认失效。"""
        clock = g.clocks[g.to_play]
        if (
            self.game is g
            and g.status == STATUS_PLAYING
            and not g.cfg.takeover
            and not clock.unlimited
            and now - self.state.recovery.last_write >= (1 if clock.in_byo else 10)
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
        if self.ai_task and not self.ai_task.done():
            self.ai_task.cancel()
        self.ai_task = None

    async def activate(self, g: GameSession | None) -> dict:
        """目标已校验且需要的存盘已完成，才交接活动会话。"""
        self.stop_ai()
        self.game = g
        self.revision = uuid.uuid4().hex
        revision = self.revision
        self.state.invalidate_position()
        try:
            await self.state.hints.cancel_stale()
        finally:
            # 交接已经生效，即使请求被取消也要完成广播和 AI 调度。
            if self.game is g:
                self.state.emit_state()
                if g and g.status == STATUS_SCORING and g.score_preview is None:
                    if revision == self.revision:
                        self.state.spawn(self.auto_scoring(g))
                elif self.needs_move() and (self.ai_task is None or self.ai_task.done()):
                    self.schedule_ai()
        # 同一局在等待期间进入读秒也会更新 revision，不视为换局。
        if self.game is not g:
            raise SessionError(409, err_detail("game.stale"))
        if g is None:
            return self.state.view()
        return g.snapshot() | {
            "clocks": g.clock_view(),
            "session": self.state.session_info(),
            **self.state.stamp(),
        }

    def schedule_ai(self) -> None:
        self.stop_ai()
        if not self.needs_move():
            return
        self.ai_task = self.state.spawn(self.ai_move())

    def needs_move(self) -> bool:
        g = self.game
        return bool(
            g
            and g.cfg.mode == "ai"
            and g.status == STATUS_PLAYING
            and g.to_play == g.cfg.ai_color()
        )

    async def ai_move(self) -> None:
        g = self.game
        if not g:
            return
        task = self.ai_task

        def current() -> bool:
            # 同一盘悔棋重走也会重新调度，旧任务不能修改新任务的思考状态。
            return self.game is g and self.ai_task is task

        g.ai_thinking = True
        self.state.emit_state()
        try:
            moves = [(m.color, m.point) for m in g.moves]
            point, _ana = await self.state.engine.pick_move(
                moves,
                g.to_play,
                g.cfg.difficulty,
                size=g.board.size,
                komi=g.cfg.komi,
                style=g.cfg.ai_style,
            )
            if (
                not current()
                or not self.needs_move()
                or moves != [(m.color, m.point) for m in g.moves]
            ):
                return
            if point is None:
                g.pass_move(g.to_play)
            else:
                g.play(g.to_play, point)
            self.changed(g)
            await self.state.hints.cancel_stale()
        except (EngineError, IllegalMove) as e:
            if not current():
                return
            if g.status == STATUS_ENDED:
                self.changed(g)
                await self.finalize()
            log.exception("AI 行棋失败")
            self.state.notify({"type": "error", "error": payload_of(e)})
        finally:
            if current():
                g.ai_thinking = False
                self.state.emit_state()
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
            await self.state.engine.ensure_started()
            if not current():
                return
            ana = await self.state.analyze_current(visits=None, territory=True)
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
        except EngineError:
            log.exception("自动点目失败")
            if not current():
                return
            g.enter_scoring(set())  # 无引擎时手动点目
        self.changed(g)
        self.state.emit_state()

    async def guarded_new_game(self, req: NewGameReq) -> dict:
        """专用入口避免在确认期间服务退回旧协议时无条件创建新局。"""
        self.check(req.revision, required=True)
        return await self.new_game(req)

    async def new_game(self, req: NewGameReq) -> dict:
        local = self.state
        if req.size not in settings.BOARD_SIZES:
            raise SessionError(400, err_detail("game.bad_board_size"))
        difficulty = settings.normalize_difficulty(req.difficulty)
        style = "rank"
        if req.mode == "ai":
            if difficulty not in settings.DIFFICULTY_PRESETS:
                raise SessionError(400, err_detail("game.bad_difficulty"))
            human_installed = local.engine.status()["human_sl"]["installed"]
            # 开局只解析一次。安装模型、切换引擎不会改变正在进行的对局模式。
            style = (
                settings.default_ai_style(human_installed=human_installed)
                if req.ai_style == "auto"
                else req.ai_style
            )
            if style not in {"rank", "human"}:
                raise SessionError(400, err_detail("game.bad_difficulty"))
            if style == "rank" and difficulty != "max" and difficulty not in settings.QUICK_RANKS:
                raise SessionError(400, err_detail("game.quick_rank_unavailable"))
            if style == "human" and difficulty != "max" and not human_installed:
                raise SessionError(400, err_detail("engine.human_model_required"))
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
        return await self.switch(req, GameSession(cfg))

    def _game(
        self, req: GameAction | None = None, *, require_revision: bool = False
    ) -> GameSession:
        self.check(req.revision if req else None, required=require_revision)
        if not self.game:
            raise SessionError(400, err_detail("game.not_started"))
        return self.game

    async def suspend_game(self, req: GameAction) -> dict:
        return await self.suspend(req)

    async def restore_game(self, req: SwitchReq) -> dict:
        return await self.restore(req)

    async def retry_save(self, req: GameAction) -> dict:
        local = self.state
        self.check(req.revision, required=True)
        if local.trials.error == "trial.save_failed" and self.game and self.game.cfg.takeover:
            self.save_trial(self.game, required=True)
            local.emit_state()
            return local.view()
        if local.recovery.error != "recovery.save_failed":
            raise SessionError(409, err_detail("game.conflict"))
        if local.recovery.pending is not None:
            await self.finalize()
        else:
            g = self._game()
            if g.cfg.takeover or g.status == STATUS_ENDED:
                raise SessionError(409, err_detail("game.conflict"))
            self.save(g, required=True)
        local.emit_state()
        return local.view()

    async def _publish_change(self, g: GameSession, *, follow=False):
        """统一提交已校验的人工操作。请求中途断开也完成现局的通知和后续调度。"""
        self.changed(g)
        committed = self.revision
        position = g.position_id() if follow else None
        prior_task = self.ai_task
        if g.status == STATUS_ENDED:
            await self.finalize()
        score = None
        try:
            await self.state.hints.cancel_stale()
        finally:
            if self.game is g:
                self.state.emit_state()
                if follow and g.status == STATUS_SCORING and self.revision == committed:
                    score = self.state.spawn(self.auto_scoring(g))
                elif (
                    follow
                    and g.status == STATUS_PLAYING
                    and g.position_id() == position
                    and self.needs_move()
                    # 跨读秒会改变版本，上一轮任务可能仍在收尾。不能漏排或覆盖新任务。
                    and (self.ai_task is prior_task or self.ai_task is None or self.ai_task.done())
                ):
                    self.schedule_ai()
        if score:
            await asyncio.shield(score)

    async def _move_error(self, g: GameSession, exc: IllegalMove) -> SessionError:
        if exc.code == "game.ended_by_timeout":
            await self._publish_change(g)
        return SessionError(400, err_detail(exc.code, exc.params))

    async def play_move(self, req: MoveReq) -> dict:
        g = self._game(req)
        if self.needs_move():
            raise SessionError(409, err_detail("game.not_your_turn"))
        try:
            g.play(g.to_play, req.point)
        except IllegalMove as e:
            raise await self._move_error(g, e) from e
        await self._publish_change(g, follow=True)
        return {"ok": True}

    async def pass_move(self, req: GameAction | None = None) -> dict:
        g = self._game(req)
        if self.needs_move():
            raise SessionError(409, err_detail("game.not_your_turn"))
        try:
            g.pass_move(g.to_play)
        except IllegalMove as e:
            raise await self._move_error(g, e) from e
        await self._publish_change(g, follow=True)
        return {"ok": True}

    async def request_score(self, req: GameAction | None = None) -> dict:
        """对弈中主动点目：引擎判定死活并给出预览（已在点目则幂等返回）。"""
        g = self._game(req)
        if g.status == STATUS_ENDED:
            raise SessionError(400, err_detail("game.ended"))
        entered = g.request_scoring()
        if g.status == STATUS_ENDED:
            self.stop_ai()
            exc = IllegalMove("超时判负", code="game.ended_by_timeout")
            raise await self._move_error(g, exc)
        if entered:
            self.stop_ai()
            g.ai_thinking = False
            await self._publish_change(g, follow=True)
        return {"ok": True, "score_preview": g.score_preview}

    async def resign(self, req: ResignReq) -> dict:
        g = self._game(req, require_revision=True)
        if g.status == STATUS_ENDED:
            raise SessionError(400, err_detail("game.ended"))
        self.stop_ai()
        g.resign(req.color)
        await self._publish_change(g)
        return {"ok": True, "result": g.result}

    async def undo(self, req: GameAction | None = None) -> dict:
        g = self._game(req)
        n = g.undo()
        if not n:
            return {"ok": False, "undid": 0}
        self.stop_ai()
        g.ai_thinking = False
        self.state.invalidate_position()
        await self._publish_change(g)
        return {"ok": True, "undid": n}

    async def set_dead_stones(self, req: DeadStonesReq) -> dict:
        local = self.state
        g = self._game(req)
        if g.score_preview is None or any(
            not 0 <= p < len(g.board.grid) or not g.board.grid[p] for p in req.points
        ):
            raise SessionError(409, err_detail("game.stale"))
        try:
            g.set_dead_stones(set(req.points))
        except IllegalMove as e:
            raise SessionError(400, err_detail(e.code, e.params)) from e
        self.changed(g)
        local.emit_state()
        return {"ok": True, "score_preview": g.score_preview}

    async def confirm_score(self, req: GameAction | None = None) -> dict:
        g = self._game(req, require_revision=True)
        if g.status == STATUS_SCORING and g.score_preview is None:
            raise SessionError(409, err_detail("game.stale"))
        try:
            g.confirm_score()
        except IllegalMove as e:
            raise SessionError(400, err_detail(e.code, e.params)) from e
        await self._publish_change(g)
        return {"ok": True, "result": g.result}

    async def resume_game(self, req: GameAction | None = None) -> dict:
        """拒绝点目结果，返回对弈（手数不动；若轮到 AI 则重新驱动行棋）。"""
        g = self._game(req)
        if not g.resume():
            raise SessionError(400, err_detail("scoring.not_active"))
        await self._publish_change(g, follow=True)
        return {"ok": True}

    async def restore_trial(self, req: RestoreTrialReq) -> dict:
        """按稳定 ID 恢复，不能让另一页刷新后的第 2 个位置代替原来选中的棋局。"""
        local = self.state
        self.check(req.revision, required=True)
        trial = next((item for item in local.trials.games if item.id == req.id), None)
        if trial is None or (self.game and self.game.id == req.id):
            raise SessionError(409, err_detail("game.stale"))
        return await self.switch(req, trial.restore())

    async def guarded_takeover(self, req: TakeoverReq) -> dict:
        self.check(req.revision, required=True)
        return await self.review_takeover(req)

    async def review_takeover(self, req: TakeoverReq) -> dict:
        """复盘接管：从棋谱第 moves 手的局面起，开一盘黑白皆由玩家执的试下对局。

        不限时、沿用棋谱贴目/棋盘尺寸/对局者名，终局不保存棋谱（cfg.takeover）。
        """
        sgf, _, version = _load_record(req.file)
        if req.record_version != version or not 0 <= req.moves <= len(sgf.moves):
            raise SessionError(409, err_detail("record.stale"))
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
            raise SessionError(400, err_detail(e.code, e.params)) from e
        return await self.switch(req, g)

    async def tick(self):
        local = self.state
        g = self.game
        if not g:
            return
        changed = g.tick()
        now = runtime.now()
        if changed:
            await self._publish_change(g)
        elif now - self.last_clock >= 1.0 and g.status == STATUS_PLAYING:
            self.last_clock = now
            previous = local.recovery.error
            self.periodic_save(g, now)
            local.emit_state(clocks_only=previous == local.recovery.error)

    def prepare_exit(self, req):
        local = self.state
        self.check(req.revision, required=True)
        if local.downloads.busy:
            raise SessionError(409, err_detail("download.busy"))
        if local.recovery.pending is not None:
            raise SessionError(409, err_detail("recovery.result_pending"))
        if local.recovery.error == "recovery.result_invalid":
            raise SessionError(409, err_detail("recovery.result_invalid"))

        # 写盘成功前不打断原局，首次让出事件循环前禁止换局、计时和迟到的应手。
        g = self.game
        if g and g.cfg.takeover:
            self.save_trial(g, required=True)
        elif g and g.status != STATUS_ENDED:
            self.save(g, required=True)
        self.game = None
        self.revision = uuid.uuid4().hex
        self.stop_ai()
