/** 推荐与复盘共用评价文案，金环仅代表引擎一选。 */

import { kit, palette, signalFill } from "./kit";
import { t } from "./i18n";
import { assessMove, type Assessment } from "./move-grade";
import type { HintPosition, PlayedMove } from "./types";

export const HINT_LETTERS = "ABCDE";
export const MAX_HINTS = HINT_LETTERS.length;

export function sideWinrate(black: number, color: number): number {
  return Math.max(0, Math.min(1, color === 1 ? black : 1 - black));
}

export function rateText(black: number, color: number): string {
  return `${(sideWinrate(black, color) * 100).toFixed(1)}%`;
}

/** 始终以落子方比较前后局面，先做差再取一位小数，极小变化统一显示 0.0。 */
export function winrateChange(before: number, after: number, color: number): string {
  const diff = sideWinrate(after, color) - sideWinrate(before, color);
  const tenths = Math.round(Math.abs(diff) * 1000 + 1e-9);
  return tenths === 0 ? "0.0" : `${diff > 0 ? "+" : "−"}${(tenths / 10).toFixed(1)}`;
}

export function changeTitle(before: number, after: number, color: number): string {
  return t("hint.change", {
    color: t(color === 1 ? "stone.black" : "stone.white"),
    before: rateText(before, color), after: rateText(after, color),
    delta: winrateChange(before, after, color),
  });
}

export function playedRate(move: PlayedMove): string {
  if (move.winrate_black === null) return move.failed ? "—" : "…";
  return rateText(move.winrate_black, move.color);
}

export function lossText(result: Assessment): string {
  return t(result.againstPick ? "hint.loss_pick" : "hint.loss_position", {
    win: result.winLoss.toFixed(2), points: result.pointLoss.toFixed(2),
  });
}

export function gradeTitle(result: Assessment | null): string {
  if (!result) return "";
  const label = t(`hint.grade_${result.grade}`);
  return result.grade === "preferred" ? label : `${label} · ${lossText(result)}`;
}

export function playedTitle(move: PlayedMove, before: HintPosition): string {
  if (move.failed) return t("played.failed");
  const tip = t("played.tip", {
    n: move.n, change: move.winrate_black === null ? "…" : changeTitle(before.winrate_black, move.winrate_black, move.color),
  });
  return [tip, gradeTitle(assessMove(before, move, move.point, move.color))].filter(Boolean).join("\n");
}

export function hintWeight(result: Assessment | null): number {
  // 两种损失取较明显的色阶，胜率已接近极值时也能看出损目较大的落点。
  return result ? Math.min(1, Math.max(0,
    (result.winLoss - 3) / 22, (result.pointLoss - 1) / 6,
  )) : 0;
}

export function hintBackground(result: Assessment | null): string {
  return result?.grade === "preferred" ? palette[kit.signal].base : signalFill(kit.signal, hintWeight(result));
}
