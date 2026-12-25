"""HTTP、WebSocket 与 NDJSON 的首批传输契约。"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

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
    id: str
    saved_at: str
    size: int
    move_count: Count
    status: Literal["playing", "scoring"]
    mode: Literal["pvp", "ai"]
    names: Names
    to_play: Side


class TrialSummary(Wire):
    id: str
    file: str
    source_move: Count
    size: int
    names: Names
    move_count: Count
    last_move: Count | None
    status: Literal["playing", "scoring", "ended"]


class SessionInfo(Wire):
    revision: str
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
    position_id: str
    id: str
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
    instance_id: str
    state_seq: Count


class ClocksEvent(StateStamp):
    type: Literal["clocks"]
    revision: str
    clocks: dict[str, ClockView]
    to_play: Side
    status: Literal["playing", "scoring", "ended"]


class SessionView(StateStamp):
    game: GameState | None
    session: SessionInfo


class StateReply(SessionView):
    board_sizes: list[int]
    engine: dict[str, Any]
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
    engine_id: str | None = None
    record_version: str | None = None
    visits: Count
    budget_visits: Count
    ai_visits: Count
    ownership: list[float]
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
    ownership: list[float]


class Prefix(Wire):
    model_config = ConfigDict(extra="allow")
    file: str
    record_version: str
    model: str
    backend: str
    visits: Count
    perspective: Literal["black"]
    pick_version: int
    positions: list[ReviewPosition]


class ReviewSnapshot(Wire):
    job_id: str = Field(min_length=1)
    file: str
    record_version: str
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
NDJSON: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/x-ndjson": {"schema": {"type": "string"}}}}
}
