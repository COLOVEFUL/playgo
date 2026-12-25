/** 与后端对应的 DTO 类型。 */

export const BLACK = 1;
export const WHITE = 2;

import type { components, paths } from "./generated/api";
type Wire = components["schemas"];
export type ClockView = Wire["ClockView"];
export type MoveInfo = Wire["MoveInfo"];
export type ErrPayload = Wire["ErrPayload"];
export type ScorePreview = Wire["ScorePreview"];
export type GameState = Wire["GameState"];
export type ReviewQuickHint = Wire["ReviewQuickHint"];
export type PausedGame = Wire["PausedGame"];
export type TrialSummary = Wire["TrialSummary"];
export type SessionInfo = Wire["SessionInfo"];
export type SessionView = Wire["SessionView"];
export type ReviewControlReply = Wire["ReviewControlReply"];
export type ReviewSnapshot = Wire["ReviewSnapshot"];
export type ReviewEvent = Wire["ReviewEvent"];
export type HintLine = Wire["HintLine"];
export type VariationLine = Wire["VariationLine"];
export type GameResult = Wire["Result"];

/** 黑方视角的落子后估计。停一手、实战补算和旧缓存可能缺少数据。 */
export interface MoveEstimate {
  winrate_black: number | null;
  score_lead_black: number | null;
}

export type HintMove = Wire["HintMove"];
export type VariationMove = Wire["LineMove"];

/** 由复盘页合并原谱下一手、实时候选和落子后分析得到，不占 A–E 名额。 */
export interface PlayedMove extends MoveEstimate {
  source?: "live" | "full" | "quick";
  n: number;
  color: number;
  point: number | null;
  pv: (number | null)[];
  failed: boolean;
}

export type HintPosition = Wire["HintPosition"];
export type HintData = Wire["HintFrame"];

/** 上一手已经落在棋盘上，胜率取实时根局面；评价另需当时的候选。 */
export interface PositionHints extends HintData {
  previous?: {
    color: number;
    point: number | null;
    before: HintPosition | ReviewPosition | "pending" | "failed" | "legacy" | "stale";
  };
}

export type TerritoryData = Wire["TerritoryData"];
export type RecordItem = Wire["RecordItem"];
export type Catalog = Wire["Catalog"];
export type ReviewPosition = Wire["ReviewPosition"];
export type ReviewAnalysis = Wire["ReviewAnalysis"];
export type RecordDetail = Wire["RecordDetail"];
export type DownloadItem = Wire["DownloadItem"];
export type EnginePackageInfo = Wire["EnginePackageInfo"];
export type EngineStatus = Wire["EngineStatus"] & Partial<Pick<Wire["EngineReply"], "downloading" | "installed">>;
export type GameReply = Wire["GameReply"];
export type ExitReply = Wire["ExitReply"];
export type WsEvent = Wire["WsEvent"];
export type MenuState = Wire["StateReply"];
export type UndoResult = Wire["UndoReply"];

export type Command = { [K in keyof paths]:
  paths[K]["post"] extends {requestBody: {content: {"application/json": unknown}};responses: {200: {content: {"application/json": unknown}}}} ? K : never
}[keyof paths];
export type BodyOf<K extends Command> = paths[K]["post"] extends {requestBody: {content: {"application/json": infer T}}} ? T : never;
export type ReplyOf<K extends Command> = paths[K]["post"] extends {responses: {200: {content: {"application/json": infer T}}}} ? T : never;
