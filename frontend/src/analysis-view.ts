/** 只保留当前分支上的黑方估计。活动局面只存一个完整的报告。 */
import type { GameState, ScorePreview } from "./types";

type Position = Pick<GameState, "id" | "size" | "komi" | "moves" | "to_play">;
export interface TrendPoint {
  n: number;
  wr: number;
  lead: number;
  visits: number;
  source: "hint" | "territory";
}

export function trimTrend(points: TrendPoint[], previous: Position | null, next: Position): TrendPoint[] {
  if (!previous || previous.id !== next.id || previous.size !== next.size || previous.komi !== next.komi) return [];
  let n = 0;
  while (n < previous.moves.length && n < next.moves.length) {
    const a = previous.moves[n], b = next.moves[n];
    if (a.point !== b.point || a.color !== b.color) break;
    n++;
  }
  if (n === previous.moves.length && n === next.moves.length && previous.to_play !== next.to_play) n--;
  return points.filter(p => p.n <= n);
}

export function acceptPoint(points: TrendPoint[], point: TrendPoint): boolean {
  if (!Number.isFinite(point.wr) || !Number.isFinite(point.lead) || point.wr < 0 || point.wr > 1) return false;
  const last = points[points.length - 1];
  if (last && last.n > point.n) return false;
  if (last?.n === point.n) {
    if (point.visits < last.visits || (point.visits === last.visits && last.source === "hint" && point.source !== "hint")) return false;
    points.pop();
  }
  points.push(point);
  return true;
}

export function curvePoints(points: { n: number; wr: number }[], total: number) {
  return points.map(({ n, wr }, i) => ({
    n, wr, x: n / Math.max(total, 1), join: i > 0 && points[i - 1].n + 1 === n,
  }));
}

export function scoreParts(sp: ScorePreview, komi: number) {
  const value = (n: number) => Number(n.toPrecision(12));
  return { b: sp.black_area, w: value(sp.white_area - komi), komi, total: value(sp.white_area), margin: value(sp.margin) };
}
