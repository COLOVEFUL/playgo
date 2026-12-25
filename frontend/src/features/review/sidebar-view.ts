import { t } from "../../i18n";
import { analysisSource } from "../../model-label";
import { keyMoveChange, type KeyMove } from "../../key-moves";
import { changeTitle } from "../../hint-style";
import type { ReviewSnapshot, ReviewAnalysis } from "../../types";

interface TaskInput {
  disabled: boolean;
  running: boolean;
  failed: boolean;
  status: ReviewSnapshot["status"];
  eta: number | null;
  analysis: ReviewAnalysis | null;
  progress: { done: number; total: number; visits: number } | null;
}

export function taskView({ disabled, running, failed, status, eta, analysis, progress }: TaskInput) {
  const paused = status === "paused";
  const counts = progress ? t("rv.analysis_progress", {
    done: Math.max(0, progress.done - 1), total: Math.max(0, progress.total - 1),
  }) : "";
  const timing = eta && eta > 0 ? t("queue.eta", {
    time: Math.floor(eta / 60) + ":" + String(eta % 60).padStart(2, "0"),
  }) : "";
  const text = failed ? t("rv.analysis_failed")
    : running ? [paused ? t("queue.paused") : status === "queued" ? t("queue.queued") : "",
      counts || (status === "running" ? t("rv.analysis_starting") : ""),
      status === "running" ? timing : ""].filter(Boolean).join(" · ")
    : analysis ? t("rv.analysis_complete") : "";
  return { disabled, running, busy: running && !paused, text,
    state: failed ? "error" : running ? status : "done",
    source: analysisSource(analysis?.model, analysis?.visits ?? progress?.visits),
    pause: t(paused ? "queue.resume" : "queue.pause"), only: t("queue.only"),
    title: t(failed ? "queue.retry_full" : "queue.redo"),
    redo: t(failed ? "queue.retry" : "queue.redo_short") };
}

export function keysView(picks: KeyMove[], current: number | undefined, side: number, all: boolean,
  complete: boolean, empty: boolean) {
  const rows = picks.map(q => {
    const color = t(q.color === 1 ? "stone.black" : "stone.white");
    const loss = t("practice.loss", { x: q.result.pointLoss.toFixed(1) });
    const change = changeTitle(q.before.winrate_black, q.after.winrate_black, q.color);
    const title = change + " · " + loss;
    const delta = keyMoveChange(q);
    return { n: q.n, title, delta,
      sign: delta?.startsWith("+") ? "gain" : delta?.startsWith("−") ? "loss" : "flat",
      label: t("practice.retry_move") + " " + t("practice.question", { n: q.n, color }) + " · " + title,
      text: t("practice.row", {color, n:q.n}),
      loss: t("hint.points_lost", { points: q.result.pointLoss.toFixed(1) }) };
  });
  return {current, side, rows, title: t("practice.title"),
    status: t(!complete ? "practice.so_far" : all ? "practice.total" : "practice.picked", { count: rows.length }),
    toggle: t(all ? "practice.top" : "practice.all"), select: t("practice.select"),
    sides: [1,2,0].map(value => ({value, text: t(value === 1 ? "stone.black" : value === 2 ? "stone.white" : "practice.both")})),
    basis: t("practice.basis"), columns: [t("practice.move"),t("practice.rate_delta"),t("practice.vs_pick")],
    retry: t("practice.retry_move"), empty: t(complete || empty ? "practice.empty" : "practice.wait") };
}

export type Tasks = Readonly<ReturnType<typeof taskView>>;
export type Keys = Readonly<ReturnType<typeof keysView>>;
export interface Sidebar {
  task(data: Tasks): void;
  keys(data: Keys): void;
  dispose(): void;
}
export type Action = "rv-only" | "rv-pause" | "rv-analyze";
