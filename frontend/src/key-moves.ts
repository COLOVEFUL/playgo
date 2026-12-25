/** 按失误程度挑选练习题，按原谱手数展示。 */
import { assessMove, type Assessment } from "./move-grade";
import { winrateChange } from "./hint-style";
import type { MoveEstimate, RecordDetail, ReviewAnalysis, ReviewPosition } from "./types";

export interface KeyMove {
  n: number;
  color: number;
  point: number | null;
  before: ReviewPosition;
  after: ReviewPosition;
  result: Assessment;
}

/** 胜率变化对比落子前，同一手可能胜率上升、仍比一选损目。 */
export function keyMoveChange(item: KeyMove, target: MoveEstimate | null = item.after): string | null {
  const rate = target?.winrate_black;
  if (rate == null || !Number.isFinite(rate) || rate < 0 || rate > 1
    || !Number.isFinite(target?.score_lead_black)) return null;
  return winrateChange(item.before.winrate_black, rate, item.color);
}

export function keyMoves(record: RecordDetail, data: ReviewAnalysis | null, side: number, all = false): KeyMove[] {
  if (!data || data.pick_version !== 2 || data.perspective !== "black"
    || typeof data.model !== "string" || !data.model.trim()
    || typeof data.backend !== "string" || !data.backend.trim()
    || data.visits == null || !Number.isInteger(data.visits) || data.visits <= 0 || data.file !== record.file
    || !record.record_version || data.record_version !== record.record_version) return [];
  const items: KeyMove[] = [];
  for (let n = 1; n < data.positions.length && n <= record.moves.length; n++) {
    const before = data.positions[n - 1], after = data.positions[n], move = record.moves[n - 1];
    const { color, point } = move;
    if ((side && color !== side) || (n > 1 && record.moves[n - 2].color === color)) continue;
    if (before?.n !== n - 1 || after?.n !== n || !before.best
      || ![before.winrate_black, before.score_lead_black, before.best.winrate_black, before.best.score_lead_black,
        after.winrate_black, after.score_lead_black].every(Number.isFinite)) continue;
    const pick = before.best.point;
    if (pick !== null && (!Number.isInteger(pick) || pick < 0 || pick >= record.size ** 2)) continue;
    if ([before.winrate_black, after.winrate_black, before.best.winrate_black!].some(rate => rate < 0 || rate > 1)) continue;
    const result = assessMove(before, after, point, color);
    if (!result?.againstPick || (result.grade !== "bad" && result.grade !== "doubtful")) continue;
    items.push({ n, color, point, before, after, result });
  }
  // 全部关键手已按手数收集。精选先按未舍入的损失去重，选定后再恢复棋谱顺序。
  if (all) return items;
  items.sort((a, b) => Number(b.result.grade === "bad") - Number(a.result.grade === "bad")
    || b.result.pointLoss - a.result.pointLoss || b.result.winLoss - a.result.winLoss || a.n - b.n);
  const picks: KeyMove[] = [];
  for (const item of items) {
    if (picks.some(p => p.color === item.color && (Math.abs(p.n - item.n) <= 6 || p.before.best!.point === item.before.best!.point))) continue;
    picks.push(item);
    if (picks.length === 3) break;
  }
  return picks.sort((a, b) => a.n - b.n);
}
