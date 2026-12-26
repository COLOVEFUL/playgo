/** 单线和双盘共用同一份已固定的题面。每次请求都由服务校验版本与估值。 */
import { readAnalysis } from "./api";
import { GoBoard } from "./board";
import { collapseScale } from "./board-scale";
import { errText, t } from "./i18n";
import { h } from "vue";
import { renderView } from "./ui/mount";
import PairedBoards from "./features/practice/PairedBoards.vue";
import { coordName } from "./domain/format";
import { rateText } from "./hint-style";
import type { KeyMove } from "./key-moves";
import type { VariationMove } from "./types";

export type Line = "played" | "top";
type Chunk = Exclude<import("./types").VariationLine, { error: unknown }>;

export async function* practiceLine(request: object, item: KeyMove, line: Line, signal: AbortSignal) {
  const point = line === "played" ? item.point : item.before.best!.point;
  for await (const data of readAnalysis<Chunk>("/api/review/practice", {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...request, line, point }),
  })) {
    if (signal.aborted) return;
    if (
      !("record_version" in request) ||
      !request.record_version ||
      data.record_version !== request.record_version ||
      data.move_count !== item.n - 1
    )
      throw new Error(t("err.record_stale"));
    if (data.moves[0]?.point !== point || data.moves[0].color !== item.color) throw new Error(t("pv.failed"));
    yield data;
    if (data.done) return;
  }
  if (!signal.aborted) throw new Error(t("pv.failed"));
}

export function compareLines(
  dialog: HTMLDialogElement,
  grid: Int8Array,
  size: number,
  item: KeyMove,
  request: object,
  signal: AbortSignal,
  exit: () => void,
): void {
  const best = item.before.best!;
  const coord = (p: number | null) => (p === null ? t("rv.pass_move") : coordName(p, size));
  const sides: Line[] = ["played", "top"];
  const labels = {
    played: t("practice.actual") + "　" + coord(item.point),
    top: t("practice.best") + "　" + coord(best.point),
  };
  const pane = document.createElement("section");
  pane.className = "pair-view";
  pane.dataset.visible = "played";
  renderView(
    h(PairedBoards, {
      item,
      sides,
      labels,
      rates: {
        played: rateText(item.after.winrate_black, item.color),
        top: rateText(best.winrate_black!, item.color),
      },
    }),
    pane,
  );
  collapseScale();
  dialog.append(pane);
  dialog.classList.add("comparing");
  dialog.setAttribute("aria-labelledby", "pair-title");
  dialog.scrollTop = 0;
  const create = (line: Line) => {
    const board = new GoBoard(pane.querySelector<HTMLCanvasElement>("#pair-" + line)!);
    board.setSize(size);
    board.clickableColor = null;
    board.mode = "review";
    board.setPosition(grid, null, item.color);
    return board;
  };
  const boards = { played: create("played"), top: create("top") };
  const results: Record<Line, VariationMove[]> = { played: [], top: [] };
  const complete = new Set<Line>();
  const errors = new Map<Line, string>();
  const close = pane.querySelector<HTMLButtonElement>("#pair-close")!;
  const buttons = pane.querySelectorAll<HTMLButtonElement>("[data-jump]");
  let step = 0;
  const render = (next: number) => {
    const count = Math.min(results.played.length, results.top.length);
    const last = Math.max(0, count - 1);
    step = Math.max(0, Math.min(next, last));
    for (const line of sides) {
      boards[line].setVariation(
        results[line].slice(0, Math.min(count, step + 1)),
        t(line === "played" ? "played.mark" : "practice.topmark"),
      );
    }
    pane.querySelector("output")!.textContent = count ? t("practice.line", { i: step, n: last }) : "—";
    buttons.forEach((btn, i) => (btn.disabled = i < 2 ? step === 0 : step >= last));
    pane.querySelector("#pair-status")!.textContent = errors.size
      ? Array.from(errors.values()).join(" · ")
      : complete.size === 2
        ? ""
        : t("practice.wait_lines");
  };
  const arrow = (event: KeyboardEvent) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    render(step + (event.key === "ArrowLeft" ? -1 : 1));
  };
  pane.addEventListener("keydown", arrow, { signal });
  close.addEventListener("click", exit, { signal });
  close.focus({ preventScroll: true });
  buttons.forEach((btn, i) =>
    btn.addEventListener("click", () => render([0, step - 1, step + 1, Infinity][i]), { signal }),
  );
  const switches = pane.querySelectorAll<HTMLButtonElement>("[data-switch-line]");
  switches.forEach((btn) =>
    btn.addEventListener(
      "click",
      () => {
        pane.dataset.visible = btn.dataset.switchLine;
        switches.forEach((other) => other.setAttribute("aria-pressed", String(other === btn)));
      },
      { signal },
    ),
  );
  signal.addEventListener(
    "abort",
    () => {
      for (const board of Object.values(boards)) board.dispose();
      renderView(null, pane);
      pane.remove();
      dialog.classList.remove("comparing");
      dialog.setAttribute("aria-labelledby", "practice-title");
    },
    { once: true },
  );
  const load = async (line: Line) => {
    try {
      for await (const chunk of practiceLine(request, item, line, signal)) {
        if (signal.aborted) return;
        results[line] = chunk.moves;
        if (chunk.done) complete.add(line);
        render(step);
      }
    } catch (error) {
      if (signal.aborted) return;
      errors.set(line, labels[line] + "　" + errText(error));
      render(step);
    }
  };
  render(0);
  for (const line of sides) void load(line);
}
