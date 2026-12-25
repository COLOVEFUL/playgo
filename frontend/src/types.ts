/** 与后端对应的 DTO 类型。 */

export const BLACK = 1;
export const WHITE = 2;

export interface ClockView {
  main: number;
  byo_periods: number;
  byo_left: number;
  in_byo: boolean;
  unlimited: boolean;
  display: number; // 实时显示用剩余秒
}

export interface MoveInfo {
  n: number;
  color: number;
  point: number | null;
  captured: number[];
  clock_left: number;
}

/** 后端统一错误载荷：稳定码 + 插值参数（文案由前端按语言组合）。 */
export interface ErrPayload {
  code: string;
  args: Record<string, unknown>;
}

export interface ScorePreview {
  black_area: number;
  white_area: number;
  winner: number;
  margin: number;
  ownership: number[];
}

export interface GameResult {
  winner: number | null;
  reason: string;
  margin: number;
  sgf_result: string;
}

export interface GameState {
  saved_file?: string | null;
  id: string;
  mode: "pvp" | "ai";
  difficulty: string;
  ai_style: "rank" | "human";
  human_color: number;
  ai_color: number | null;
  komi: number;
  /** 复盘接管试下：黑白皆由玩家执，不限时，终局不存谱 */
  takeover?: boolean;
  review_source?: { file: string; moves: number; version?: string | null } | null;
  time: { main: number; byo: number; periods: number };
  names: { black: string; white: string };
  status: "playing" | "scoring" | "ended";
  to_play: number;
  board: number[];
  size: number;
  moves: MoveInfo[];
  captures: { black: number; white: number };
  last_move: number | null;
  clocks: Record<string, ClockView>;
  result: GameResult | null;
  dead_stones: number[];
  score_preview: ScorePreview | null;
  ai_thinking: boolean;
}

/** 黑方视角的落子后估计。停一手、实战补算和旧缓存可能缺少数据。 */
export interface MoveEstimate {
  winrate_black: number | null;
  score_lead_black: number | null;
}

export interface HintMove extends MoveEstimate {
  point: number;
  pv?: (number | null)[]; // 候选本身和后续主线，null 为停一手
  winrate_black: number; // 黑方视角（落该手后）；展示按玩家棋色（= to_play）翻转
  score_lead_black: number;
  order: number;
}

export type VariationMove = Pick<MoveInfo, "color" | "point" | "captured">;

/** 由复盘页合并原谱下一手、实时候选和落子后分析得到，不占 A–E 名额。 */
export interface PlayedMove extends MoveEstimate {
  source?: "live" | "full" | "quick";
  n: number;
  color: number;
  point: number | null;
  pv: (number | null)[];
  failed: boolean;
}

/** 落子前的根局面与各候选落子后的估计，单次分析和推荐流共用。 */
export interface HintPosition {
  to_play: number;
  move_count: number;
  winrate_black: number;
  score_lead_black: number;
  recommend_pass: boolean;
  pass_winrate_black?: number | null; // 旧服务的 pass 只给出是否一选
  pass_score_lead_black?: number | null;
  moves: HintMove[];
}

/** 仅原谱单次快搜带内容版本，推荐流与对局接口不使用此类型。 */
export interface ReviewQuickHint extends HintPosition {
  record_version: string;
}

export interface HintData extends HintPosition {
  retained?: boolean;
  visits: number;
  budget_visits: number;
  ai_visits: number;
  thinking: boolean;
  stop_reason: "visits" | "idle" | "error" | null;
  ownership?: number[]; // 新版推荐流提供当前局面的黑方视角归属
}

/** 上一手已经落在棋盘上，胜率取实时根局面；评价另需当时的候选。 */
export interface PositionHints extends HintData {
  previous?: {
    color: number;
    point: number | null;
    before: HintPosition | ReviewPosition | "pending" | "failed" | "legacy" | "stale";
  };
}

export interface TerritoryData {
  move_count: number;
  visits?: number;
  winrate_black: number;
  score_lead_black: number;
  ownership: number[];
}

export interface RecordItem {
  file: string;
  cursor?: number | null;
  record_version?: string;
  analysis_status?: ReviewStatus["status"] | "none";
  size?: number; // 旧服务的棋谱列表未提供路数
  date: string;
  black: string;
  white: string;
  result: string;
  moves: number;
  komi: number;
}

export interface ReviewPosition {
  n: number;
  winrate_black: number;
  score_lead_black: number;
  best: (MoveEstimate & { point: number | null }) | null; // null 无一选，point 为 null 表示一选停一手
  ownership: number[];
}

export interface ReviewAnalysis {
  model?: string;
  backend?: string;
  pick_version?: number;
  record_version?: string;
  file: string;
  visits: number;
  /** 视角标记：后端只下发 "black" 标记过的新版数据（旧版按行棋方翻转，已作废） */
  perspective?: string;
  positions: ReviewPosition[];
}

export interface RecordDetail {
  player_color?: number | null;
  file: string;
  record_version?: string;
  takeover_with_move?: boolean;
  size: number;
  komi: number;
  // 更新页面时旧版服务可能仍在运行，未提供起始局面时沿用原来的空盘重放。
  initial_player?: number;
  initial_stones?: { color: number; point: number }[];
  black: string;
  white: string;
  result: string;
  date: string;
  moves: { color: number; point: number | null }[];
  analysis: ReviewAnalysis | null;
}

/** 下载项（包卡片内逐项进度） */
export interface DownloadItem {
  id: string;
  size_mb: number;
}

/** 引擎包以 ID 区分，同一后端可以载入不同模型。 */
export interface EnginePackageInfo {
  id: "cpu" | "gpu" | "transformer" | "tensorrt";
  backend: "eigen" | "opencl" | "tensorrt";
  gpu: boolean;
  model: string;
  installed: boolean;
  active: boolean;
  missing: DownloadItem[];
  size_mb: number; // missing 项体积合计
}

export interface EngineStatus {
  available: boolean;
  starting?: boolean;
  default_ai_style?: GameState["ai_style"]; // 旧服务缺此字段
  engine: {
    exe: string;
    model: string;
    backend: EnginePackageInfo["backend"];
    version?: string | null;
    gpu: boolean;
    human_model?: string | null;
  } | null;
  human_sl: { model: string; installed: boolean; loaded: boolean; size_mb: number };
  difficulties: { id: string; strategy: "human" | "best"; visits: number; cpu_visits: number; quick: boolean }[];
  /** 用户选中的包（实际运行可能是回落包，见 packages[].active） */
  selected: EnginePackageInfo["id"];
  packages: EnginePackageInfo[];
  downloading?: boolean;
  installed?: Record<string, boolean>;
}

/** 服务重启后只恢复正式局的这一份摘要，用户继续后才激活棋局。 */
export interface PausedGame {
  id: string;
  saved_at: string;
  size: number;
  move_count: number;
  status: "playing" | "scoring";
  mode: GameState["mode"];
  names: GameState["names"];
  to_play: number;
}

export interface TrialSummary {
  id: string;
  file: string;
  source_move: number;
  size: number;
  names: GameState["names"];
  move_count: number;
  last_move: number | null;
  status: GameState["status"];
}

export interface SessionInfo {
  revision: string;
  paused: PausedGame | null;
  recovered: boolean;
  finishing?: boolean;
  error: string | null;
  trials?: TrialSummary[]; // 缺少此字段的旧服务不会保存试下。
  trial_error?: string | null;
}

export interface SessionView {
  game: GameState | null;
  session?: SessionInfo;
}

export type GameReply = GameState & { session?: SessionInfo };
export type ExitReply = { exiting: true };

export interface ReviewStatus {
  file: string;
  record_version?: string;
  status: "queued" | "running" | "paused" | "done" | "error";
  progress: number;
  total: number;
  eta?: number | null;
  analysis?: ReviewAnalysis;
}

/** WS 事件 */
export type WsEvent =
  | { type: "exiting" }
  | ({ type: "state" } & SessionView)
  | { type: "clocks"; revision?: string; clocks: Record<string, ClockView>; to_play: number; status: string }
  | { type: "engine"; engine: EngineStatus }
  | { type: "error"; error: ErrPayload }
  | { type: "saved"; path: string }
  | {
      type: "download";
      id: string;
      phase: string;
      pct?: number;
      error?: ErrPayload;
      [k: string]: unknown;
    }
  | { type: "engine_restarted"; engine: EngineStatus }
  | ({ type: "review_progress"; done: number; visits: number; position: ReviewPosition; model?: string; backend?: string } & ReviewStatus)
  | ({ type: "review_status" } & ReviewStatus)
  | { type: "review_done"; file: string; total: number; record_version?: string }
  | { type: "review_error"; file: string; error: ErrPayload; record_version?: string }
  | { type: "pong"; t: number };
