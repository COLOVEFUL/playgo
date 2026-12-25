"""HTTP、WebSocket 与 NDJSON 的传输契约。"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

Count = Annotated[int, Field(ge=0, strict=True)]
Rate = Annotated[float, Field(ge=0, le=1)]
Side = Literal[1, 2]


class Wire(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")


class ErrPayload(Wire):
    code: str
    args: dict[str, Any]


class Failure(Wire):
    error: ErrPayload


class Names(Wire):
    black: str
    white: str


class PausedGame(Wire):
    id: str = Field(min_length=1)
    saved_at: str
    size: int
    move_count: Count
    status: Literal["playing", "scoring"]
    mode: Literal["pvp", "ai"]
    names: Names
    to_play: Side


class TrialSummary(Wire):
    id: str = Field(min_length=1)
    file: str
    source_move: Count
    size: int
    names: Names
    move_count: Count
    last_move: Count | None
    status: Literal["playing", "scoring", "ended"]


class SessionInfo(Wire):
    revision: str = Field(min_length=1)
    paused: PausedGame | None
    recovered: bool
    finishing: bool
    error: str | None
    trials: list[TrialSummary]
    trial_error: str | None


class LineMove(Wire):
    color: Side
    point: Count | None
    captured: list[Count]


class MoveInfo(LineMove):
    n: Count
    clock_left: float


class ClockView(Wire):
    main: float
    byo_periods: int
    byo_left: float
    in_byo: bool
    unlimited: bool
    display: float


class Timing(Wire):
    main: int
    byo: int
    periods: int


class Captures(Wire):
    black: int
    white: int


class Source(Wire):
    file: str
    moves: Count
    version: str | None


class ScorePreview(Wire):
    black_area: float
    white_area: float
    winner: int
    margin: float
    ownership: list[int]


class Result(Wire):
    winner: int | None
    reason: str
    margin: float
    sgf_result: str


class GameState(Wire):
    position_id: str = Field(min_length=1)
    id: str = Field(min_length=1)
    mode: Literal["pvp", "ai"]
    difficulty: str
    ai_style: Literal["rank", "human"]
    human_color: int
    ai_color: Side | None
    komi: float
    takeover: bool
    review_source: Source | None
    time: Timing
    names: Names
    status: Literal["playing", "scoring", "ended"]
    to_play: Side
    board: list[int]
    size: int
    moves: list[MoveInfo]
    captures: Captures
    last_move: Count | None
    clocks: dict[str, ClockView]
    result: Result | None
    dead_stones: list[int]
    score_preview: ScorePreview | None
    ai_thinking: bool
    saved_file: str | None


class StateStamp(Wire):
    instance_id: str = Field(min_length=1)
    state_seq: Count


class ClocksEvent(StateStamp):
    type: Literal["clocks"]
    revision: str = Field(min_length=1)
    clocks: dict[str, ClockView]
    to_play: Side
    status: Literal["playing", "scoring", "ended"]


class SessionView(StateStamp):
    game: GameState | None
    session: SessionInfo


PackageId = Literal["cpu", "gpu", "transformer", "tensorrt"]
Backend = Literal["eigen", "opencl", "tensorrt"]
Ownership = list[Annotated[float, Field(ge=-1, le=1)]]


class EngineDescription(Wire):
    engine_id: str = Field(min_length=1, pattern=r"\S")
    exe: str
    model: str
    backend: Backend
    version: str | None
    gpu: bool
    human_model: str | None


class DownloadItem(Wire):
    id: str = Field(min_length=1)
    size_mb: float


class EnginePackageInfo(Wire):
    id: PackageId
    backend: Backend
    gpu: bool
    model: str
    installed: bool
    active: bool
    missing: list[DownloadItem]
    size_mb: float


class HumanModel(Wire):
    model: str
    installed: bool
    loaded: bool
    size_mb: float


class Difficulty(Wire):
    id: str = Field(min_length=1)
    strategy: Literal["human", "best"]
    visits: Count
    cpu_visits: Count
    quick: bool


class EngineStatus(Wire):
    available: bool
    starting: bool
    default_ai_style: Literal["rank", "human"]
    engine: EngineDescription | None
    human_sl: HumanModel
    difficulties: list[Difficulty]
    selected: PackageId
    packages: list[EnginePackageInfo]


class EngineReply(EngineStatus):
    downloading: bool
    installed: dict[str, bool]


class BuildIdentity(Wire):
    app: Literal["PlayGo"]
    build: str
    protocol: int


class ExitReply(Wire):
    exiting: Literal[True]


class GameReply(GameState, StateStamp):
    session: SessionInfo


class Ack(Wire):
    ok: bool


class UndoReply(Ack):
    undid: Count


class ScoreReply(Ack):
    score_preview: ScorePreview | None


class ResultReply(Ack):
    result: Result


class FileReply(Wire):
    file: str


class RecordHeader(FileReply):
    date: str
    black: str
    white: str
    size: int = Field(ge=2, le=19)
    komi: float
    result: str
    record_version: str = Field(min_length=1)


class RecordItem(RecordHeader):
    cursor: Count | None
    analyzed: bool
    analysis_status: Literal["queued", "running", "paused", "done", "error", "none"]
    moves: Count


class Catalog(Wire):
    items: list[RecordItem]
    total: Count
    invalid: Count
    scanned: Count
    found: Count
    revision: Count
    scanning: bool
    error: bool


class Stone(Wire):
    point: Count
    color: Side


class RecordMove(Wire):
    point: Count | None
    color: Side


class Problem(Wire):
    detail: ErrPayload


ERRORS: dict[int | str, dict[str, Any]] = {
    status: {"model": Problem} for status in (400, 403, 404, 409, 413, 503)
}


class StateReply(SessionView):
    board_sizes: list[int]
    engine: EngineStatus
    downloading: bool


class StateEvent(SessionView):
    type: Literal["state"]


class Estimate(Wire):
    winrate_black: Rate
    score_lead_black: float


class HintMove(Estimate):
    point: Count
    order: Count
    pv: list[Count | None] = Field(default_factory=list)
    prior: float | None = None


class HintPosition(Estimate):
    to_play: Side
    move_count: Count
    recommend_pass: bool
    pass_winrate_black: Rate | None
    pass_score_lead_black: float | None
    moves: list[HintMove]


class ReviewQuickHint(HintPosition):
    record_version: str = Field(min_length=1)


class HintFrame(HintPosition):
    trace_id: str | None = None
    engine_id: str = Field(min_length=1, pattern=r"\S")
    record_version: str | None = None
    visits: Count
    budget_visits: Count
    ai_visits: Count
    ownership: Ownership
    thinking: bool
    stop_reason: Literal["visits", "idle", "error"] | None
    retained: bool = False

    @model_validator(mode="after")
    def check_final(self):
        if self.thinking != (self.stop_reason is None):
            msg = "推荐流终态与停止原因不符"
            raise ValueError(msg)
        return self


class VariationFrame(Wire):
    record_version: str | None = None
    move_count: Count | None = None
    moves: list[LineMove]
    done: bool


class PracticeReply(Wire):
    move: LineMove
    estimate: Estimate | None


class Pick(Wire):
    point: Count | None
    winrate_black: Rate | None
    score_lead_black: float | None


class ReviewPosition(Estimate):
    n: Count
    best: Pick | None
    ownership: Ownership


class Opening(Wire):
    komi: float
    player: Side
    stones: list[list[int]]


class Prefix(Wire):
    opening: Opening | None = None
    record_mtime_ns: int | None = None
    record_size: Count | None = None
    file: str
    record_version: str = Field(min_length=1)
    model: str
    backend: str
    visits: Count
    perspective: Literal["black"]
    pick_version: int
    positions: list[ReviewPosition]


class ReviewSnapshot(Wire):
    job_id: str = Field(min_length=1)
    file: str
    record_version: str = Field(min_length=1)
    status: Literal["queued", "running", "paused", "done", "error"]
    progress: Count
    total: int = Field(ge=1)
    seq: Count
    eta: int | None = None
    visits: int | None = None
    model: str | None = None
    backend: str | None = None
    analysis: Prefix | None = None
    error: ErrPayload | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.progress > self.total or (self.status == "done" and self.progress != self.total):
            msg = "整谱进度越界"
            raise ValueError(msg)
        if self.analysis and (
            self.analysis.record_version != self.record_version
            or self.analysis.file != self.file
            or len(self.analysis.positions) != self.progress
            or any(p.n != i for i, p in enumerate(self.analysis.positions))
        ):
            msg = "整谱前缀不连续或来源不符"
            raise ValueError(msg)
        return self


class Idle(Wire):
    kind: Literal["idle"]
    status: Literal["paused", "done"]


class JobReply(Wire):
    kind: Literal["job"]
    job: ReviewSnapshot
    already_running: bool = False


ReviewControlReply = Annotated[Idle | JobReply, Field(discriminator="kind")]


class StatusEvent(Wire):
    type: Literal["review_status"]
    job: ReviewSnapshot


class ProgressEvent(Wire):
    type: Literal["review_progress"]
    job: ReviewSnapshot
    position: ReviewPosition


class DoneEvent(Wire):
    type: Literal["review_done"]
    job: ReviewSnapshot


class ErrorEvent(Wire):
    type: Literal["review_error"]
    job: ReviewSnapshot
    error: ErrPayload


ReviewEvent = Annotated[
    StatusEvent | ProgressEvent | DoneEvent | ErrorEvent, Field(discriminator="type")
]
review_event = TypeAdapter(ReviewEvent)


class ReviewAnalysis(Wire):
    # 旧缓存只保证黑方视角、完整手数与可靠的根估值。禁止借当前模型或预算补全其来源。
    perspective: Literal["black"]
    positions: list[ReviewPosition]
    file: str | None = None
    record_version: str | None = None
    model: str | None = None
    backend: str | None = None
    visits: Count | None = None
    pick_version: Count | None = None
    opening: Opening | None = None
    record_mtime_ns: int | None = None
    record_size: Count | None = None


class RecordDetail(RecordHeader):
    initial_player: Side
    initial_stones: list[Stone]
    player_color: Side | None
    takeover_with_move: bool
    moves: list[RecordMove]
    analysis: ReviewAnalysis | None


class TerritoryData(Estimate):
    engine_id: str = Field(min_length=1, pattern=r"\S")
    move_count: Count
    visits: Count
    ownership: Ownership


class ExitEvent(Wire):
    type: Literal["exiting"]


class SavedEvent(Wire):
    type: Literal["saved"]
    path: str


class FaultEvent(Failure):
    type: Literal["error"]


class EngineEvent(Wire):
    type: Literal["engine", "engine_restarted"]
    engine: EngineStatus


class DownloadEvent(Wire):
    type: Literal["download"]
    id: str = Field(min_length=1)
    phase: Literal["downloading", "extracting", "done", "error"]
    pct: float | None = None
    got_mb: float | None = None
    total_mb: float | None = None
    speed_kbps: float | None = None
    error: ErrPayload | None = None


class Pong(Wire):
    type: Literal["pong"]
    t: float


WsEvent = Annotated[
    StateEvent
    | ClocksEvent
    | StatusEvent
    | ProgressEvent
    | DoneEvent
    | ErrorEvent
    | ExitEvent
    | SavedEvent
    | FaultEvent
    | EngineEvent
    | DownloadEvent
    | Pong,
    Field(discriminator="type"),
]
ws_event = TypeAdapter(WsEvent)
hint_line = TypeAdapter(HintFrame | Failure)
variation_line = TypeAdapter(VariationFrame | Failure)

NDJSON: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/x-ndjson": {"schema": {"type": "string"}}}}
}


def cached_analysis(data: dict) -> dict | None:
    # 上游已检查谱源、局面、黑方视角和连续手数。仅序列化受支持的字段。
    projection = {k: v for k, v in data.items() if k in ReviewAnalysis.model_fields}
    projection["positions"] = [
        {
            "ownership": [],
            "best": None,
            **{k: v for k, v in entry.items() if k in ReviewPosition.model_fields},
        }
        for entry in data["positions"]
    ]
    try:
        return ReviewAnalysis.model_validate(projection, strict=True).model_dump(exclude_unset=True)
    except ValidationError:
        return None


class DiagnosticSample(Wire):
    event: Literal[
        "enqueue",
        "queue",
        "first",
        "finish",
        "late",
        "timeout",
        "error",
        "cancel",
        "busy",
        "accepted",
        "paint",
    ]
    kind: Literal["play", "hint", "query", "review"]
    ms: float = Field(ge=0)
    backend: Backend | None = None
    id: str | None = Field(default=None, pattern="^[0-9a-f]{12}$")


class DiagnosticView(Wire):
    remaining: Count
    counts: dict[str, Count]
    recent: list[DiagnosticSample]
    samples: list[DiagnosticSample]


class DiagnosticRequest(Wire):
    seconds: int = Field(strict=True, ge=0, le=600)


class BrowserSample(Wire):
    id: str = Field(pattern="^[0-9a-f]{12}$")
    accepted: float = Field(strict=True, ge=0, le=120000)
    paint: float = Field(strict=True, ge=0, le=120000)
