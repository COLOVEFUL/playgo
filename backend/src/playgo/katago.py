"""KataGo Analysis Engine 子进程封装。

一个引擎进程服务所有需求：AI 行棋（按难度控制 visits 与采样）、
AI 推荐（top-N 候选）、形势判断（ownership 热力）、复盘批量分析。
坐标转换：内部 x 从左、y 从上；KataGo 用字母（跳 I）+ 从底部数的行号。
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import os
import random
import re
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, TypeVar

from playgo import settings
from playgo.analysis_queue import EngineError, QueueClosed, Scheduler
from playgo.diagnostics import Diagnostics
from playgo.downloader import installed, item_size
from playgo.rules import BLACK, Board
from playgo.strength import quick_move

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path

    from playgo.rules import InitialStones

log = logging.getLogger("playgo.katago")

KATA_LETTERS = "ABCDEFGHJKLMNOPQRST"  # 跳过 I

T = TypeVar("T")


def to_kata_coords(point: int, size: int = 19) -> str:
    x, y = point % size, point // size
    return f"{KATA_LETTERS[x]}{size - y}"


def from_kata_coords(s: str, size: int = 19) -> int:
    x = KATA_LETTERS.index(s[0].upper())
    y = size - int(s[1:])
    if x >= size or not 0 <= y < size:
        msg = f"坐标越界: {s}"
        raise ValueError(msg)
    return y * size + x


def _numeric(value: object, low: float = -math.inf, high: float = math.inf) -> bool:
    try:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and low <= value <= high
        )
    except OverflowError:
        return False


def _estimate(info: dict) -> bool:
    return (
        isinstance(info, dict)
        and _numeric(info.get("winrate"), 0, 1)
        and _numeric(info.get("scoreLead"))
    )


def _check_reply(data: dict, size: int, to_move: int, expected_turn: int | None) -> None:
    """校验原始报告。ID 只负责路由，手数、行棋方和数值仍要与查询相符。"""
    root = data.get("rootInfo")
    if not isinstance(root, dict) or not _estimate(root):
        raise EngineError(code="review.invalid_result")
    if expected_turn is not None and (
        type(data.get("turnNumber")) is not int
        or data["turnNumber"] != expected_turn
        or root.get("currentPlayer") != ("B" if to_move == BLACK else "W")
    ):
        raise EngineError(code="review.invalid_result")
    own = data.get("ownership")
    moves = data.get("moveInfos", [])
    visits = root.get("visits", 0)
    if (
        not isinstance(own, list)
        or len(own) != size**2
        or not all(_numeric(v, -1, 1) for v in own)
        or not isinstance(moves, list)
        or type(visits) is not int
        or visits < 0
    ):
        raise EngineError(code="review.invalid_result")
    for info in moves:
        _check_move(info, size)


def _check_move(info: dict, size: int) -> None:
    if not _estimate(info) or type(info.get("order", 0)) is not int or info.get("order", 0) < 0:
        raise EngineError(code="review.invalid_result")
    move = info.get("move")
    if not isinstance(move, str):
        raise EngineError(code="review.invalid_result")
    if move.lower() != "pass":
        try:
            from_kata_coords(move, size)
        except (IndexError, ValueError) as exc:
            raise EngineError(code="review.invalid_result") from exc


def _principal_variation(info: dict, point: int, size: int) -> list[int | None]:
    """KataGo 的 pv 从候选本身开始。截断异常尾部，不能跳过一手导致黑白错位。"""
    line: list[int | None] = [point]
    pv = info.get("pv")
    if not isinstance(pv, list) or not pv or pv[0] != info["move"]:
        return line
    for move in pv[1 : settings.VARIATION_REPLIES + 1]:
        if not isinstance(move, str):
            break
        try:
            line.append(None if move.lower() == "pass" else from_kata_coords(move, size))
        except (ValueError, IndexError):
            break
    return line


@dataclass
class Analysis:
    """一次局面分析的归一化结果（一律“黑方视角”：胜率>0 为黑优）。

    引擎输出本身即黑方视角（启动时已钉死 reportAnalysisWinratesAs=BLACK），
    这里不做任何翻转；to_move 仅记录该局面轮谁走，供上层参考。
    """

    to_move: int  # 分析局面下该谁走（不参与胜率换算）
    winrate_black: float  # 0..1
    score_lead_black: float  # 目差（黑领先为正）
    ownership: list[float]  # +黑 -白，len=size*size
    best_moves: list[dict] = field(default_factory=list)
    # pv 为从候选自身开始的落点数组，None 表示停一手。
    visits: int = 0
    human_policy: list[float] = field(default_factory=list)
    policy: list[float] = field(default_factory=list)
    top_is_pass: bool = False  # 保留搜索第一候选的 pass，推荐列表仍只包含落点
    pass_winrate_black: float | None = None  # 停一手也有独立的落子后胜率
    pass_score_lead_black: float | None = None
    trace_id: str | None = None


class KataGoEngine:
    """单进程 analysis 引擎。所有方法线程安全（内部 asyncio 锁）。"""

    def __init__(
        self, exe: Path, model: Path, backend: str, *, closing: asyncio.Event | None = None
    ) -> None:
        self.exe = exe
        self.instance_id = uuid.uuid4().hex
        self._closing = closing
        self.model = model
        self.backend = backend
        self.version: str | None = None  # 按运行中进程的输出识别，允许旧版离线启动
        human_path = settings.DOWNLOADED_DIR / settings.HUMAN_MODEL_NAME
        self.human_model = human_path if human_path.exists() else None
        self.proc: asyncio.subprocess.Process | None = None
        self.scheduler = Scheduler()
        self.diagnostics = Diagnostics()
        self._cancelled: dict[str, tuple[float, str]] = {}
        self._pending: dict[str, asyncio.Future[dict]] = {}
        self._progress: dict[str, Callable[[dict], None]] = {}
        self._reader: asyncio.Task | None = None
        self._watcher: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self.ready = False
        self.failed_reason: str | None = None
        self._any_response_seen = False
        self._ready_line_seen = False
        self._stderr_tail: list[str] = []
        self.num_threads = 12 if self.is_gpu else 2

    @property
    def is_gpu(self) -> bool:
        return self.backend in {"opencl", "tensorrt"}

    def describe(self) -> dict:
        return {
            "engine_id": self.instance_id,
            "exe": str(self.exe),
            "model": self.model.name,
            "backend": self.backend,
            "version": self.version,
            "gpu": self.is_gpu,
            "human_model": self.human_model.name if self.human_model else None,
        }

    async def start(self) -> None:
        """启动并等待就绪。失败抛 EngineError。"""
        async with self._lock:
            if self.ready:
                return
            cfg = self.exe.parent / "analysis_example.cfg"
            overrides = ",".join(
                [
                    f"logDir={settings.LOGS_DIR.as_posix()}",
                    # 官方 cfg（v1.13+）默认 reportAnalysisWinratesAs=BLACK：winrate/scoreLead/
                    # ownership 一律黑方视角。显式钉死，防止未来 cfg 变更悄悄改变视角语义。
                    "reportAnalysisWinratesAs=BLACK",
                    "logToStderr=true",
                    "logToStdout=false",
                    "logAllGTPCommunication=false",
                    "allowResignation=false",
                    # 推荐可持续搜索数万次，留出第二个并行位置给形势判断或整谱复盘。
                    "numAnalysisThreads=2",
                    f"numSearchThreadsPerAnalysisThread={self.num_threads}",
                    f"maxVisits={settings.ENGINE_MAX_VISITS}",
                ]
            )
            cmd = [
                str(self.exe),
                "analysis",
                "-config",
                str(cfg),
                "-model",
                str(self.model),
                "-override-config",
                overrides,
            ]
            if self.human_model:
                cmd.extend(["-human-model", str(self.human_model)])
            env = None
            if self.backend == "tensorrt":
                env = os.environ.copy()
                paths = [str(path) for path in settings.nvidia_dirs()]
                env["PATH"] = os.pathsep.join([*paths, env.get("PATH", "")])
            log.info("启动引擎: %s", " ".join(cmd))
            try:
                self.proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    env=env,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    # KataGo 的单行 JSON 响应可达数百 KB（visits 大/PV 长时），
                    # 默认 64KB 行上限会让 readline 抛错杀死读取任务 → 引擎"失聪"
                    limit=2**22,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                )
            except OSError as e:
                msg = f"引擎启动失败: {e}"
                self.failed_reason = msg
                raise EngineError(msg, code="engine.start_failed", params={"detail": str(e)}) from e

            self._reader = asyncio.create_task(self._read_stdout())
            self._watcher = asyncio.create_task(self._read_stderr())

            # 首次 OpenCL 调优和 TensorRT 构建可能耗时数分钟，与分析查询时限无关。
            ready_timeout = 600 if self.is_gpu else 120
            try:
                await asyncio.wait_for(self._wait_ready(), timeout=ready_timeout)
            except TimeoutError:
                await self.stop()
                msg = f"引擎就绪超时（{ready_timeout}s）"
                self.failed_reason = msg
                raise EngineError(
                    msg, code="engine.ready_timeout", params={"seconds": ready_timeout}
                ) from None
            self.ready = True
            log.info("引擎就绪: %s", self.describe())

    async def _wait_ready(self) -> None:
        """等待就绪：stderr 出现就绪标记，或 stdout 收到任何 JSON。"""
        while self.proc and self.proc.returncode is None:
            if self._closing and self._closing.is_set():
                raise EngineError(code="engine.exited")
            if self._ready_line_seen or self._any_response_seen:
                return
            await asyncio.sleep(0.1)
        if self.proc and self.proc.returncode is not None:
            tail = "\n".join(self._stderr_tail)
            msg = f"引擎进程退出(code={self.proc.returncode}): {tail[-800:]}"
            self.failed_reason = msg
            raise EngineError(
                msg,
                code="engine.exited",
                params={"code": self.proc.returncode, "tail": tail[-800:]},
            )

    _any_response_seen = False
    _ready_line_seen = False

    async def _read_stdout(self) -> None:
        assert self.proc
        assert self.proc.stdout
        try:
            while True:
                line = await self.proc.stdout.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").strip()
                if text:
                    self._handle_stdout_line(text)
        except Exception:
            # 读取任务死亡 = 引擎从此"失聪"，必须显式记录而非静默退出
            log.exception("引擎 stdout 读取任务异常")
        finally:
            self.ready = False
            self.scheduler.close()
            # 进程结束或读取异常：唤醒所有等待者
            for fut in self._pending.values():
                if not fut.done():
                    msg = "引擎进程已退出"
                    fut.set_exception(EngineError(msg, code="engine.exited"))

    def _handle_stdout_line(self, text: str) -> None:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return  # 表头等非 JSON 行
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            return
        self._any_response_seen = True
        fut = self._pending.get(data.get("id"))
        if not fut or fut.done():
            if not data.get("isDuringSearch") and (late := self._cancelled.pop(data["id"], None)):
                self.diagnostics.emit("late", late[1], data["id"], time.monotonic() - late[0])
            return
        if data.get("isDuringSearch"):
            callback = self._progress.get(data.get("id"))
            if callback:
                try:
                    callback(data)
                except (
                    EngineError,
                    TypeError,
                    ValueError,
                    OverflowError,
                    KeyError,
                    IndexError,
                ) as exc:
                    # 仅结束这次查询，保持读管道可为其他请求服务。
                    fut.set_exception(EngineError(str(exc), code="review.invalid_result"))
                    self._terminate(data["id"])
            return
        if "warning" in data and "rootInfo" not in data:
            log.warning("引擎告警: %s", data)
            return  # 告警行可能带查询 id，不能当结果
        fut.set_result(data)

    async def _read_stderr(self) -> None:
        assert self.proc
        assert self.proc.stderr
        while True:
            line = await self.proc.stderr.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="replace").strip()
            if text:
                self._stderr_tail.append(text)
                del self._stderr_tail[:-30]  # 只留末尾 30 行供排错
                if self.version is None:
                    match = re.search(r"\bKataGo (v\d+\.\d+\.\d+)", text)
                    if match:
                        self.version = match[1]
                if "Started, ready to begin handling requests" in text:
                    self._ready_line_seen = True
                log.debug("[katago] %s", text)

    async def stop(self) -> None:
        self.ready = False
        self.scheduler.close()
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(EngineError("引擎进程已退出", code="engine.exited"))
        if self.proc:
            if self.proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    self.proc.kill()
            # 保持读取管道直到子进程退出，避免积压的输出阻塞 wait。
            await self.proc.wait()
        readers = [task for task in (self._reader, self._watcher) if task]
        for task in readers:
            task.cancel()
        await asyncio.gather(*readers, return_exceptions=True)
        self.proc = None

    def auto_timeout(self, max_visits: int) -> float:
        """按 visits 与后端估算单次查询超时：GPU 快，CPU(Eigen) 慢。"""
        per_visit = 0.12 if self.is_gpu else 2.5
        return max(60.0, 30.0 + max_visits * per_visit)

    async def analyze(
        self,
        moves: list[tuple[int, int | None]],
        *,
        to_move: int,
        max_visits: int,
        size: int = 19,
        komi: float = settings.KOMI,
        initial_stones: InitialStones = (),
        timeout: float | None = 0.0,
        human_profile: str | None = None,
        include_policy: bool = False,
        max_time: float | None = None,
        priority: int = 0,
        strict_review: bool = False,
        on_update: Callable[[Analysis], None] | None = None,
    ) -> Analysis:
        """分析当前局面。moves 为已落子的历史（不含即将走的一手）。

        timeout<=0 时按 visits/后端自动估算（困难档 800 visits 在 GPU 上
        也可能超过固定 60s）；None 禁用总时限，仅供上层自行监测进展的推荐流使用。
        """
        if not self.ready:
            msg = "引擎未就绪"
            raise EngineError(msg, code="engine.not_ready")
        if timeout is not None and timeout <= 0:
            timeout = self.auto_timeout(max_visits)
        rid = uuid.uuid4().hex[:12]
        payload: dict = {
            "id": rid,
            "priority": priority,
            # 停一手必须以 "pass" 传给引擎：丢掉会破坏黑白轮转，分析出错误局面
            "moves": [
                ["B" if c == BLACK else "W", to_kata_coords(p, size) if p is not None else "pass"]
                for c, p in moves
            ],
            "initialStones": [
                ["B" if c == BLACK else "W", to_kata_coords(p, size)] for c, p in initial_stones
            ],
            "analyzeTurns": [len(moves)],
            # 多搜索线程收尾可能多走 num_threads-1 visits，硬上限预留收尾空间。
            "maxVisits": min(max(1, max_visits), settings.ENGINE_MAX_VISITS - self.num_threads),
            "includeOwnership": True,
            "boardXSize": size,
            "boardYSize": size,
            "rules": "chinese",
            "komi": komi,
            "initialPlayer": "B" if (moves[0][0] if moves else to_move) == BLACK else "W",
        }
        if human_profile or include_policy:
            payload["includePolicy"] = True
        if human_profile:
            payload["overrideSettings"] = {
                "humanSLProfile": human_profile,
                "ignorePreRootHistory": False,
            }
        if max_time is not None:
            payload.setdefault("overrideSettings", {})["maxTime"] = max_time
        if on_update:
            payload["analysisPVLen"] = settings.VARIATION_REPLIES
            payload["reportDuringSearchEvery"] = settings.HINT_REPORT_SECONDS
        kind = (
            "play"
            if priority >= 100
            else "review"
            if priority < 0
            else "hint"
            if on_update
            else "query"
        )
        return await self._scheduled(
            payload,
            to_move,
            size,
            on_update=on_update,
            timeout=timeout,
            kind=kind,
            strict_review=strict_review,
        )

    async def _scheduled(
        self,
        payload: dict,
        to_move: int,
        size: int,
        *,
        on_update: Callable[[Analysis], None] | None,
        timeout: float | None,
        kind: str,
        strict_review: bool,
    ) -> Analysis:
        rid = payload["id"]
        priority = payload["priority"]
        queued = time.monotonic()
        diag = self.diagnostics
        diag.emit("enqueue", kind, rid, backend=self.backend)
        try:
            async with self.scheduler.slot(
                priority, on_update is not None and timeout is None, timeout
            ):
                started = time.monotonic()
                diag.emit("queue", kind, rid, started - queued)
                first = True

                def report(analysis: Analysis):
                    nonlocal first
                    if first and analysis.visits > 0:
                        first = False
                        diag.emit("first", kind, rid, time.monotonic() - started)
                        if diag.enabled and kind == "hint":
                            analysis.trace_id = rid
                    if on_update:
                        on_update(analysis)

                if on_update:
                    self._progress[rid] = lambda data: report(
                        self._normalize(
                            data, to_move, size, expected_turn=payload["analyzeTurns"][0]
                        )
                    )
                result = await self._query(
                    payload, to_move, size, strict_review=strict_review, timeout=timeout, kind=kind
                )
                if first:
                    diag.emit("first", kind, rid, time.monotonic() - started)
                    if diag.enabled and kind == "hint":
                        result.trace_id = rid
                diag.emit("finish", kind, rid, time.monotonic() - started)
                return result
        except asyncio.CancelledError:
            diag.emit("cancel", kind, rid, time.monotonic() - queued)
            raise
        except EngineError as exc:
            outcome = (
                "timeout"
                if "timeout" in exc.code
                else "busy"
                if exc.code == "engine.queue_full"
                else "error"
            )
            diag.emit(outcome, kind, rid, time.monotonic() - queued)
            raise

    async def _query(
        self,
        payload: dict,
        to_move: int,
        size: int,
        *,
        strict_review: bool,
        timeout: float | None,
        kind: str,
    ) -> Analysis:
        rid = payload["id"]
        fut: asyncio.Future[dict] = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        try:
            assert self.proc
            assert self.proc.stdin
            self.proc.stdin.write((json.dumps(payload) + "\n").encode())
            await self.proc.stdin.drain()
            data = await asyncio.wait_for(fut, timeout)
        except TimeoutError:
            log.warning("引擎查询超时，耗时上限 %ss", timeout)
            msg = f"分析超时({timeout}s)"
            raise EngineError(
                msg, code="engine.analyze_timeout", params={"timeout": timeout}
            ) from None
        finally:
            # 超时/HTTP 断开也必须终止引擎工作，不能只丢弃 Python future。
            if not fut.done() or fut.cancelled():
                if len(self._cancelled) >= 64:
                    self._cancelled.pop(next(iter(self._cancelled)))
                self._cancelled[rid] = (time.monotonic(), kind)
                self._terminate(rid)
            self._pending.pop(rid, None)
            self._progress.pop(rid, None)

        if "error" in data or data.get("noResults"):
            msg = "引擎无可用分析结果"
            raise EngineError(msg, code="engine.not_ready")
        return self._normalize(
            data,
            to_move,
            size,
            strict_review=strict_review,
            expected_turn=payload["analyzeTurns"][0],
        )

    def _terminate(self, rid: str) -> None:
        if self.proc and getattr(self.proc, "returncode", None) is None and self.proc.stdin:
            payload = {"id": uuid.uuid4().hex, "action": "terminate", "terminateId": rid}
            with contextlib.suppress(OSError, RuntimeError):
                self.proc.stdin.write((json.dumps(payload) + "\n").encode())

    def _normalize(
        self,
        data: dict,
        to_move: int,
        size: int,
        *,
        strict_review: bool = False,
        expected_turn: int | None = None,
    ) -> Analysis:
        """归一化引擎输出。启动已钉死 reportAnalysisWinratesAs=BLACK，
        winrate/scoreLead/ownership 本身即黑方视角（+黑 −白），直接透传。

        历史 bug：曾以为输出是“行棋方视角”而按 to_move 翻转，导致所有轮白走
        的局面胜率/归属被反向（复盘曲线在 50% 上下锯齿、白回合形势判断黑白颠倒）。
        可用 rootInfo.currentPlayer 核对行棋方，但视角本身不再依赖 to_move。
        """
        _check_reply(data, size, to_move, expected_turn)
        if strict_review and data.get("isDuringSearch"):
            raise EngineError(code="review.invalid_result")
        root = data["rootInfo"]
        ownership = list(data["ownership"])
        best: list[dict] = []
        ordered = sorted(data.get("moveInfos", []), key=lambda m: m.get("order", 99))
        passing = next((m for m in ordered if m.get("move", "").lower() == "pass"), {})
        for m in ordered:
            mv = m.get("move", "")
            if not mv or mv.lower() == "pass":
                continue
            try:
                point = from_kata_coords(mv, size)
            except (ValueError, IndexError):
                continue
            best.append(
                {
                    "point": point,
                    "order": m.get("order", 99),
                    "prior": m.get("prior", 0.0),
                    "winrate_black": m["winrate"],
                    "score_lead_black": m["scoreLead"],
                    "pv": _principal_variation(m, point, size),
                }
            )
        return Analysis(
            to_move=to_move,
            winrate_black=root["winrate"],
            score_lead_black=root["scoreLead"],
            ownership=ownership,
            best_moves=best,
            visits=root.get("visits", 0),
            human_policy=list(data.get("humanPolicy") or []),
            policy=list(data.get("policy") or []),
            top_is_pass=bool(ordered and ordered[0].get("move", "").lower() == "pass"),
            pass_winrate_black=passing.get("winrate"),
            pass_score_lead_black=passing.get("scoreLead"),
        )

    # ── AI 行棋（按难度） ────────────────────────────────

    async def pick_move(
        self,
        moves: list[tuple[int, int | None]],
        to_move: int,
        difficulty: str,
        *,
        size: int = 19,
        komi: float = settings.KOMI,
        style: str = "human",
    ) -> tuple[int | None, Analysis]:
        """按难度选点。返回 (落点(None=停一手), 分析结果)。"""
        difficulty = settings.normalize_difficulty(difficulty)
        if difficulty not in settings.DIFFICULTY_PRESETS:
            msg = "未知难度"
            raise EngineError(msg, code="game.bad_difficulty")
        preset = settings.DIFFICULTY_PRESETS[difficulty]
        human = preset["pick"] == "human" and style == "human"
        quick = preset["pick"] == "human" and style == "rank"
        if style not in {"rank", "human"} or (quick and difficulty not in settings.QUICK_RANKS):
            msg = "快速模式不支持此段级位"
            raise EngineError(msg, code="game.quick_rank_unavailable")
        if human and not self.human_model:
            msg = "缺少人类棋风模型"
            raise EngineError(msg, code="engine.human_model_required")
        if human and size not in settings.BOARD_SIZES:
            msg = "不支持的对局路数"
            raise EngineError(msg, code="game.bad_board_size")
        visits = preset["cpu_visits"] if not self.is_gpu else preset["visits"]
        if quick:
            visits = 1
        ana = await self.analyze(
            moves,
            to_move=to_move,
            max_visits=visits,
            size=size,
            komi=komi,
            human_profile=preset["profile"] if human else None,
            priority=100,
            include_policy=quick,
        )
        legal = None
        if human or quick:
            board = Board(size=size, komi=komi)
            for color, point in moves:
                board.play(color, point)
            legal = set(board.legal_moves(to_move))
        if quick:
            if (
                len(ana.policy) != size * size + 1
                or not all(math.isfinite(w) for w in ana.policy)
                or not any(w > 0 for w in ana.policy)
            ):
                msg = "无有效策略"
                raise EngineError(msg, code="engine.policy_missing")
            assert legal is not None
            return quick_move(ana.policy, legal, difficulty, model=self.model.name), ana
        point = self._choose(ana, preset, legal, size=size)
        return point, ana

    def _choose(
        self,
        ana: Analysis,
        preset: dict,
        legal: set[int] | None = None,
        *,
        size: int = settings.BOARD_SIZE,
    ) -> int | None:
        if preset["pick"] == "human":
            msg = "无有效人类策略"
            # 缺字段/模型不兼容必须报错，绝不静默用超强主网络替代目标等级。
            if len(ana.human_policy) != size * size + 1:
                raise EngineError(msg, code="engine.human_policy_missing")
            if ana.top_is_pass:
                return None
            choices = [
                (p, weight)
                for p, weight in enumerate(ana.human_policy[:-1])
                if math.isfinite(weight) and weight > 0 and (legal is None or p in legal)
            ]
            if not choices:
                if legal:
                    raise EngineError(msg, code="engine.human_policy_missing")
                return None
            points, weights = zip(*choices, strict=True)
            return random.choices(points, weights=weights, k=1)[0]
        if ana.top_is_pass or not ana.best_moves:
            return None
        return ana.best_moves[0]["point"]


# ── 引擎包选择持久化（backend/engines/choice.json）──────────────────
# 显式选择始终优先；没写过选择时按磁盘上已装好的包推导。


def _choice_path() -> Path:
    return settings.ENGINES_DIR / "choice.json"


def read_choice() -> str | None:
    """读取用户显式选择的引擎包 id；无文件/损坏/非法值 → None（不回写）。"""
    try:
        data = json.loads(_choice_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("engine")
    return value if value in settings.PACKAGES else None


def write_choice(pkg_id: str) -> None:
    """原子写入用户选择（tmp + replace；Windows 下 rename 不覆盖已存在目标）。"""
    path = _choice_path()
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"engine": pkg_id}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def package_installed(pkg: settings.EnginePackage) -> bool:
    """旧 CPU、GPU 包可离线运行，missing 仍提示补齐新版引擎或模型。"""
    return (
        pkg.runtime_exe.is_file()
        and pkg.runtime_model.is_file()
        and (pkg.backend != "tensorrt" or all(installed(i) for i in pkg.items))
    )


def _default_choice() -> str:
    for key in settings.ENGINE_PRIORITY:
        pkg = settings.PACKAGES.get(key)
        if pkg and package_installed(pkg):
            return key
    return "cpu"


class EngineManager:
    """用户选择优先，依次尝试其他已安装的包，回落不改写用户选择。"""

    def __init__(self) -> None:
        self.engine: KataGoEngine | None = None
        self._starting: asyncio.Task | None = None
        self.selected_id: str = read_choice() or _default_choice()
        self.on_change: Callable[[], Awaitable[None]] | None = None
        self._restart_lock = asyncio.Lock()
        self._stopping: asyncio.Event | None = None
        self._closing = asyncio.Event()
        self.diagnostics = Diagnostics()

    def begin_shutdown(self) -> None:
        """同步禁止再次启动，让正在等待模型就绪的进程尽快交回控制权。"""
        self._closing.set()

    def is_current(self, engine: KataGoEngine) -> bool:
        """异步查询返回时，拒绝已关停或被替换的实例。"""
        return (
            self.engine is engine
            and self._stopping is None
            and not self._closing.is_set()
            and engine.ready
        )

    def _check_running(self) -> None:
        if self._closing.is_set():
            raise EngineError(code="engine.exited")

    def _ordered_packages(self) -> list[settings.EnginePackage]:
        """TensorRT 启动失败时优先用 OpenCL 加载相同的 Transformer 权重。"""
        selected = settings.PACKAGES[self.selected_id]
        cands = [selected]
        for key in settings.ENGINE_PRIORITY:
            other = settings.PACKAGES.get(key)
            if other and key != selected.id and package_installed(other):
                cands.append(other)
        return cands

    def _package_view(self, pkg: settings.EnginePackage) -> dict:
        """单包状态视图（缺失项 + 汇总量，供前端渲染包卡片）。"""
        missing: list[dict] = [
            {"id": i, "size_mb": item_size(i)} for i in pkg.items if not installed(i)
        ]
        return {
            "id": pkg.id,
            "backend": pkg.backend,
            "gpu": pkg.backend != "eigen",
            "model": pkg.runtime_model.name,
            "installed": package_installed(pkg),
            "active": bool(
                self.engine
                and self.engine.backend == pkg.backend
                and self.engine.model == pkg.runtime_model
            ),
            "missing": missing,
            "size_mb": sum(m["size_mb"] for m in missing),
        }

    def status(self) -> dict:
        human_installed = installed("human-model")
        return {
            "available": self.engine.ready if self.engine else False,
            "starting": self._starting is not None and self.engine is None,
            "engine": self.engine.describe() if self.engine else None,
            "selected": self.selected_id,
            "default_ai_style": settings.default_ai_style(human_installed=human_installed),
            "packages": [self._package_view(p) for p in settings.PACKAGES.values()],
            "human_sl": {
                "model": settings.HUMAN_MODEL_NAME,
                "installed": human_installed,
                "loaded": bool(self.engine and self.engine.ready and self.engine.human_model),
                "size_mb": item_size("human-model"),
            },
            "difficulties": [
                {
                    "id": rank,
                    "strategy": preset["pick"],
                    "visits": preset["visits"],
                    "cpu_visits": preset["cpu_visits"],
                    "quick": rank in settings.QUICK_RANKS or rank == "max",
                }
                for rank, preset in settings.DIFFICULTY_PRESETS.items()
            ],
        }

    async def ensure_started(self) -> KataGoEngine:
        """启动选中（或兜底）引擎（幂等）。无任何可用引擎时抛 EngineError。"""
        self._check_running()
        while self._stopping is not None:
            await self._stopping.wait()
            self._check_running()
        if self.engine and self.engine.ready:
            return self.engine
        if self._starting:
            return await asyncio.shield(self._starting)
        cands = [
            KataGoEngine(p.runtime_exe, p.runtime_model, p.backend, closing=self._closing)
            for p in self._ordered_packages()
            if package_installed(p)
        ]
        if not cands:
            msg = "未找到可用引擎，请先下载"
            raise EngineError(msg, code="engine.not_installed")

        async def _start() -> KataGoEngine:
            last_err: Exception | None = None
            for cand in cands:
                self._check_running()
                try:
                    cand.diagnostics = self.diagnostics
                    await cand.start()
                    self._check_running()
                    previous = self.engine
                    self.engine = cand
                    if previous is not None and self.on_change:
                        await self.on_change()
                    return cand
                except EngineError as e:  # 选中包失败则回退另一包
                    await cand.stop()
                    self._check_running()
                    last_err = e
                    log.warning("引擎 %s 启动失败: %s", cand.backend, e)
            msg = f"所有引擎启动失败: {last_err}"
            raise EngineError(msg, code="engine.all_failed", params={"detail": str(last_err)})

        self._starting = asyncio.create_task(_start())
        self._starting.add_done_callback(self._start_finished)
        # 请求限时结束/浏览器断开不可取消半启动进程；保留任务直至真正完成。
        return await asyncio.shield(self._starting)

    def _start_finished(self, task: asyncio.Task) -> None:
        if self._starting is task:
            self._starting = None
        if not task.cancelled():
            task.exception()  # 所有等待者已离开时也收取启动异常，避免未检索警告

    async def restart(
        self, *, select_id: str | None = None, failed: KataGoEngine | None = None
    ) -> KataGoEngine:
        """重建引擎（下载补齐文件/实例疑似卡死时）。select/_after/自愈重试共用，串行执行。"""
        async with self._restart_lock:
            self._check_running()
            # 切换引擎会唤醒旧进程的挂起查询。等到锁时新实例已就绪，不能再杀一次。
            if failed is not None and failed is not self.engine:
                return await self.ensure_started()
            if select_id is not None:
                write_choice(select_id)
            self.selected_id = read_choice() or _default_choice()
            if self._starting:
                # 等在途启动收尾，绝不 cancel——cancel 会孤儿化半启动的子进程
                with contextlib.suppress(BaseException):
                    await asyncio.shield(self._starting)
            if self.engine:
                signal = self._stopping = asyncio.Event()
                try:
                    # 等旧进程确实退出后再允许其他窗口发起启动。
                    await self.engine.stop()
                    self.engine = None
                finally:
                    self._stopping = None
                    signal.set()
            try:
                return await self.ensure_started()
            finally:
                if self.on_change and not self._closing.is_set():
                    await self.on_change()

    async def select(self, pkg_id: str) -> KataGoEngine:
        """切换引擎包：持久化选择 → 停旧 → 启新（选中包启动失败回落另一已装包，
        选择不回写撤销——保留用户意图，状态里 selected != active 供前端提示）。"""
        return await self.restart(select_id=pkg_id)

    # ── 带自愈的查询入口：超时/进程退出=实例疑似卡死或被切换重启，重启后重试一次 ──

    async def _retry_on_wedge(self, query: Callable[[KataGoEngine], Awaitable[T]]) -> T:
        for attempt in (1, 2):
            engine = await self.ensure_started()
            try:
                return await query(engine)
            except EngineError as e:
                if (
                    self._closing.is_set()
                    or isinstance(e, QueueClosed)
                    or e.code not in ("engine.analyze_timeout", "engine.exited")
                    or attempt == 2
                ):
                    raise
                log.warning("引擎无响应/已退出，检查当前实例后重试: %s", e)
                await self.restart(failed=engine)
        raise EngineError(msg="unreachable", code="engine.not_ready")

    async def analyze(
        self,
        moves: list[tuple[int, int | None]],
        *,
        to_move: int,
        max_visits: int,
        size: int = 19,
        komi: float = settings.KOMI,
        initial_stones: InitialStones = (),
        timeout: float = 0.0,
    ) -> Analysis:
        return await self._retry_on_wedge(
            lambda engine: engine.analyze(
                moves,
                to_move=to_move,
                max_visits=max_visits,
                size=size,
                komi=komi,
                initial_stones=initial_stones,
                timeout=timeout,
            )
        )

    async def pick_move(
        self,
        moves: list[tuple[int, int | None]],
        to_move: int,
        difficulty: str,
        *,
        size: int = 19,
        komi: float = settings.KOMI,
        style: str = "human",
    ) -> tuple[int | None, Analysis]:
        if (
            style == "human"
            and settings.normalize_difficulty(difficulty) != "max"
            and installed("human-model")
        ):
            engine = await self.ensure_started()
            if not engine.human_model:
                # 文件刚下载完成、完成钩子尚未重启的窗口内也能正确加载。
                await self.restart()
        return await self._retry_on_wedge(
            lambda engine: engine.pick_move(
                moves, to_move, difficulty, size=size, komi=komi, style=style
            )
        )

    async def shutdown(self) -> None:
        self.begin_shutdown()
        async with self._restart_lock:
            # 不取消创建子进程的协程。候选拿到进程句柄后会检查退出信号并回收。
            if self._starting:
                await asyncio.gather(asyncio.shield(self._starting), return_exceptions=True)
            if self.engine:
                await self.engine.stop()
                self.engine = None
