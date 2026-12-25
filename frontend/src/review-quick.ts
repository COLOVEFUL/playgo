/** 原谱 N−1 与 N+1 共用同一组来源和数值检查。 */
import { api, ApiError } from "./api";
import type { HintPosition, RecordDetail, ReviewQuickHint } from "./types";

function rate(value: number): boolean {
  return Number.isFinite(value) && value >= 0 && value <= 1;
}

export function validReport(data: HintPosition, size: number): boolean {
  const inBoard = (p: number) => Number.isInteger(p) && p >= 0 && p < size * size;
  return rate(data.winrate_black) && Number.isFinite(data.score_lead_black)
    && typeof data.recommend_pass === "boolean"
    && (data.pass_winrate_black == null || rate(data.pass_winrate_black))
    && (data.pass_score_lead_black == null || Number.isFinite(data.pass_score_lead_black))
    && Array.isArray(data.moves) && data.moves.every(m => m && inBoard(m.point)
      && Number.isInteger(m.order) && m.order >= 0
      && rate(m.winrate_black) && Number.isFinite(m.score_lead_black)
      && (m.pv === undefined || (Array.isArray(m.pv) && m.pv[0] === m.point
        && m.pv.every(p => p === null || inBoard(p)))));
}

export async function reviewQuickHint(
  source: RecordDetail, moves: number, toPlay: number, signal: AbortSignal,
): Promise<ReviewQuickHint> {
  signal.throwIfAborted();
  const { file, record_version: version, size } = source;
  if (typeof version !== "string" || !version.trim() || !Number.isInteger(moves)
    || moves < 0 || moves > source.moves.length) throw new ApiError("record.stale", {});
  const params = new URLSearchParams({ file, moves: String(moves), record_version: version });
  const data = await api<ReviewQuickHint>(`/api/review/hint?${params}`, undefined, signal);
  signal.throwIfAborted();
  if (!data || data.record_version !== version || data.move_count !== moves
    || data.to_play !== toPlay) throw new ApiError("record.stale", {});
  if (!validReport(data, size)) throw new ApiError("review.invalid_result", {});
  return data;
}
