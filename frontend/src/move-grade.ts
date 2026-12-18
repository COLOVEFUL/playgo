/** 推荐、实战、上一手和整谱复盘共用落子前的一选作基准。 */
import { BLACK } from "./types";
import type { HintPosition, MoveEstimate, ReviewPosition } from "./types";

export type GradePosition = HintPosition | ReviewPosition;
type PickEstimate = MoveEstimate & { point: number | null };

export function topPick(before: GradePosition): PickEstimate | null {
  if (!("moves" in before)) return before.best ?? null;
  if (before.recommend_pass) {
    return {
      point: null,
      winrate_black: before.pass_winrate_black ?? null,
      score_lead_black: before.pass_score_lead_black ?? null,
    };
  }
  return before.moves.find(move => move.order === 0) ?? null;
}

// 胜率采用百分点，目差采用目。任一指标到达分界即进入对应档位。
const limits = [
  { grade: "bad", win: 15, points: 5 },
  { grade: "doubtful", win: 8, points: 2 },
  { grade: "slow", win: 3, points: 1 },
  { grade: "normal", win: 1, points: 0.5 },
] as const;

export type Grade = "preferred" | "good" | typeof limits[number]["grade"];
export interface Assessment {
  grade: Grade;
  winLoss: number;
  pointLoss: number;
  // 目损令评级变差时，在推荐行直接指出原因。
  byPoints: boolean;
  againstPick: boolean;
}

function complete(value: MoveEstimate | null): value is { winrate_black: number; score_lead_black: number } {
  return !!value && Number.isFinite(value.winrate_black) && Number.isFinite(value.score_lead_black);
}

function loss(value: number): number {
  // 仅消除浮点运算产生的边界误差，显示时再按需要取舍。
  return Math.max(0, Math.round(value * 1e8) / 1e8);
}

export function assessMove(
  before: GradePosition, after: MoveEstimate, point: number | null, color: number,
): Assessment | null {
  if ("to_play" in before && before.to_play !== color) return null;
  const pick = topPick(before);
  if (pick && pick.point === point) {
    return { grade: "preferred", winLoss: 0, pointLoss: 0, byPoints: false, againstPick: true };
  }
  // 旧缓存或缺失一选时，两个指标一起退回落子前的局面，不能拼接不同着手的数据。
  const reference = complete(pick) ? pick : before;
  if (!complete(reference) || !complete(after)) return null;
  const sign = color === BLACK ? 1 : -1;
  const winLoss = loss((reference.winrate_black - after.winrate_black) * sign * 100);
  const pointLoss = loss((reference.score_lead_black - after.score_lead_black) * sign);
  const level = limits.find(limit => winLoss >= limit.win || pointLoss >= limit.points);
  return {
    grade: level?.grade ?? "good", winLoss, pointLoss,
    byPoints: !!level && winLoss < level.win,
    againstPick: reference === pick,
  };
}
