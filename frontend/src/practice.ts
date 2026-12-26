import { isScreen } from "./app/ports";
import { h } from "vue";
import { renderView, viewEvents } from "./ui/mount";
import PracticePrompt from "./features/practice/PracticePrompt.vue";
import PracticeAnswer from "./features/practice/PracticeAnswer.vue";
import Impact from "./features/practice/Impact.vue";
import LineSteps from "./features/practice/LineSteps.vue";
import PracticeDialog from "./features/practice/PracticeDialog.vue";
/** 独立的复盘练习。进入时固定题目，后台新增分析只更新待选清单。 */
import { command } from "./api";
import { GoBoard } from "./board";
import { collapseScale } from "./board-scale";
import { errText, t } from "./i18n";
import { coordName } from "./domain/format";
import { analysisSource } from "./model-label";
import { assessMove } from "./move-grade";
import { keyMoveChange, keyMoves, type KeyMove } from "./key-moves";
import { keysView, type Sidebar } from "./features/review/sidebar-view";
import { rateText } from "./hint-style";
import type { MoveEstimate, RecordDetail, ReviewAnalysis, VariationMove } from "./types";

import { compareLines, practiceLine, type Line } from "./practice-lines";
import { paintBowl, type Marker } from "./board-art";
import { kit } from "./kit";
type Estimate = { move: VariationMove; estimate: MoveEstimate | null };
type Replay = (grid: Int8Array, record: RecordDetail, n: number) => void;
type Filter = { record: RecordDetail | null; side: number; all: boolean };
function label(key: KeyMove) {
  return t("practice.question", { n: key.n, color: t(key.color === 1 ? "stone.black" : "stone.white") });
}

export class Practice {
  private side = 0;
  private all = false;
  private record: RecordDetail | null = null;
  private data: ReviewAnalysis | null = null;
  private picks: KeyMove[] = [];
  private dialog: HTMLDialogElement | null = null;
  private cancel?: AbortController;
  private board?: GoBoard;
  private currentMove = 0;
  private cursor = 0;
  private alignment?: ResizeObserver;
  private readonly quick = document.getElementById("rv-quick") as HTMLButtonElement;

  currentFilter(): Filter {
    return { record: this.record, side: this.side, all: this.all };
  }

  constructor(
    container: HTMLElement,
    private sidebar: Sidebar,
    private replay: Replay,
    private finish: (n: number) => void,
    private beforeOpen: () => void,
    signal: AbortSignal,
    filter?: Filter,
  ) {
    if (filter) {
      this.record = filter.record;
      this.side = filter.side;
      this.all = filter.all;
    }
    this.quick.addEventListener(
      "click",
      () => {
        const q = this.picks.find((p) => p.n === this.cursor + 1);
        if (q && this.data) this.open(q, this.data);
      },
      { signal },
    );
    container.addEventListener(
      "click",
      (event) => {
        const button = (event.target as HTMLElement).closest("button");
        if (!button) return;
        const { side, n } = button.dataset;
        if (side != null) this.side = Number(side);
        else if (n != null) {
          const item = this.picks.find((p) => p.n === Number(n));
          if (item && this.data) this.open(item, this.data);
          return;
        } else this.all = !this.all;
        this.renderList();
      },
      { signal },
    );
  }

  close(): void {
    this.cancel?.abort();
    this.cancel = undefined;
    this.alignment?.disconnect();
    this.alignment = undefined;
    this.board?.dispose();
    this.dialog?.close();
    if (this.dialog) {
      renderView(null, this.dialog);
      this.dialog.remove();
    }
    this.dialog = null;
    this.board = undefined;
  }

  update(record: RecordDetail, data: ReviewAnalysis | null, cursor: number): void {
    this.cursor = cursor;
    if (this.record?.file !== record.file || this.record.record_version !== record.record_version) {
      this.close();
      this.side = record.player_color ?? 0;
      this.all = false;
    }
    this.record = record;
    this.data = data;
    this.renderList();
  }

  private renderList(): void {
    const r = this.record;
    if (!r) return;
    const data = this.data;
    this.picks = keyMoves(r, data, this.side, this.all);
    const current = this.picks.find((p) => p.n === this.cursor + 1);
    this.quick.hidden = !current;
    if (current)
      this.quick.textContent = t("practice.short", {
        n: current.n,
        color: t(current.color === 1 ? "stone.black" : "stone.white"),
      });
    const complete =
      data &&
      data.positions.length === r.moves.length + 1 &&
      data.pick_version === 2 &&
      data.record_version === r.record_version;
    this.sidebar.keys(keysView(this.picks, current?.n, this.side, this.all, !!complete, !r.moves.length));
    this.refreshNext();
  }

  private nextPick(): KeyMove | undefined {
    // 分析推进后精选清单可能变化，按题面手数向后找，不依赖旧下标。
    return this.picks.find((q) => q.n > this.currentMove);
  }

  private refreshNext(): void {
    const next = this.dialog?.querySelector<HTMLButtonElement>("#practice-next");
    if (next) next.disabled = !this.nextPick();
  }

  private open(item: KeyMove, data: ReviewAnalysis): void {
    if (!isScreen("review") || !this.quick.isConnected || !data.model || !data.visits || !data.backend)
      return;
    const record = this.record!;
    this.close();
    this.beforeOpen();
    this.currentMove = item.n;
    const dialog = document.createElement("dialog");
    this.dialog = dialog;
    dialog.className = "practice-dialog";
    dialog.setAttribute("aria-labelledby", "practice-title");
    renderView(h(PracticeDialog, { size: record.size, title: label(item), n: item.n }), dialog);
    collapseScale();
    document.body.append(dialog);
    const el = (id: string) => dialog.querySelector<HTMLElement>("#practice-" + id)!;
    const body = el("body"),
      note = el("note");
    const exit = () => {
      this.close();
      this.finish(item.n);
    };
    const leavePair = () => {
      this.cancel?.abort();
      this.cancel = undefined;
      dialog.scrollTop = 0;
      el("pair").focus({ preventScroll: true });
    };
    dialog.addEventListener(
      "cancel",
      (event) => {
        event.preventDefault();
        if (dialog.classList.contains("comparing")) leavePair();
        else exit();
      },
      viewEvents(dialog),
    );
    dialog.addEventListener(
      "keydown",
      (event) => {
        event.stopPropagation();
        if (dialog.classList.contains("comparing") || !dialog.classList.contains("showing-line")) return;
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault();
          el(event.key === "ArrowLeft" ? "prev" : "forward").click();
        }
      },
      viewEvents(dialog),
    );
    el("back").addEventListener("click", exit, viewEvents(dialog));
    // 取已布局的原谱交叉点位置，独立题面无需复制原谱状态或覆盖其事件。
    const source = document.getElementById("rv-canvas")!;
    const screen = document.getElementById("screen-review")!;
    screen.scrollTop = 0;
    const align = () => {
      const box = source.getBoundingClientRect();
      if (!box.width) return;
      dialog.style.setProperty("--board-x", box.x + "px");
      dialog.style.setProperty("--board-y", box.y + "px");
      dialog.style.setProperty("--board-size", box.width + "px");
      // 按棋盘所在栏判断布局，避免缩小后的两侧留白误把窄窗切回三栏。
      const column = source.closest(".board-wrap")!.getBoundingClientRect();
      dialog.classList.toggle("practice-stack", innerWidth - column.right < 243);
      dialog.classList.toggle("practice-compact", column.left < 235);
    };
    align();
    this.alignment = new ResizeObserver(align);
    this.alignment.observe(source);
    this.alignment.observe(screen);
    paintBowl(el("bowl") as HTMLCanvasElement, kit, item.color);
    dialog.showModal();
    const grid = new Int8Array(record.size ** 2);
    this.replay(grid, record, item.n - 1);
    const board = (this.board = new GoBoard(el("canvas") as HTMLCanvasElement, {
      onPlay: (p) => void submit(p),
    }));
    board.setSize(record.size);
    board.mode = "review";
    board.setHistory(record.moves, item.n - 1);
    board.setPosition(grid, record.moves[item.n - 2]?.point ?? null, item.color);
    board.clickableColor = item.color;
    const best = item.before.best!;
    const pair = (value: MoveEstimate): [number, number] => {
      if (value.winrate_black == null || value.score_lead_black == null)
        throw new Error(t("practice.unavailable"));
      return [value.winrate_black, value.score_lead_black];
    };
    const request = {
      file: record.file,
      record_version: record.record_version,
      n: item.n,
      model: data.model,
      backend: data.backend,
      visits: data.visits,
      basis: { point: best.point, before: pair(item.before), best: pair(best), after: pair(item.after) },
    };
    const coord = (p: number | null) => (p === null ? t("rv.pass_move") : coordName(p, record.size));
    const start = () => {
      this.cancel?.abort();
      this.cancel = new AbortController();
      return this.cancel.signal;
    };
    let busy = false;
    const submit = async (point: number | null) => {
      if (busy) return;
      busy = true;
      const signal = start();
      note.textContent = t("practice.estimate");
      try {
        const value = await command("/api/review/practice", { ...request, point }, signal);
        if (signal.aborted) return;
        compare(value);
      } catch (e) {
        if (!signal.aborted) note.textContent = errText(e);
      } finally {
        busy = false;
      }
    };
    const restoreCompare = () => {
      this.cancel?.abort();
      this.cancel = undefined;
      dialog.classList.remove("showing-line");
      el("steps").hidden = true;
      note.textContent = "";
      board.setVariation(null);
      dialog.querySelectorAll("[data-line]").forEach((b) => b.setAttribute("aria-pressed", "false"));
    };
    const showLine = async (line: Line) => {
      if (dialog.querySelector(`[data-line="${line}"][aria-pressed="true"]`)) return restoreCompare();
      const signal = start();
      const steps = el("steps");
      const mark = t(line === "played" ? "played.mark" : "practice.topmark");
      note.textContent = t("practice.estimate");
      board.setVariation([], mark);
      dialog.classList.add("showing-line");
      steps.hidden = false;
      renderView(null, steps);
      renderView(h(LineSteps), steps);
      for (const btn of dialog.querySelectorAll<HTMLButtonElement>("[data-line]")) {
        btn.setAttribute("aria-pressed", String(btn.dataset.line === line));
      }
      let moves: VariationMove[] = [],
        index = 1;
      const display = () => {
        board.setVariation(moves.slice(0, index), mark);
        el("step").textContent =
          t("practice.line", { i: index - 1, n: moves.length - 1 }) + " · " + coord(moves[index - 1].point);
        (el("prev") as HTMLButtonElement).disabled = index <= 1;
        (el("forward") as HTMLButtonElement).disabled = index >= moves.length;
      };
      el("prev").addEventListener(
        "click",
        () => {
          if (index > 1) {
            index--;
            display();
          }
        },
        viewEvents(steps),
      );
      el("forward").addEventListener(
        "click",
        () => {
          if (index < moves.length) {
            index++;
            display();
          }
        },
        viewEvents(steps),
      );
      try {
        for await (const chunk of practiceLine(request, item, line, signal)) {
          if (signal.aborted) return;
          moves = chunk.moves;
          display();
          note.textContent = chunk.done ? "" : t("practice.estimate");
        }
      } catch (e) {
        if (!signal.aborted) {
          if (!moves.length) restoreCompare();
          note.textContent = errText(e);
        }
      }
    };
    const compare = (mine?: Estimate) => {
      board.clickableColor = null;
      const marks = new Map<number, Marker>();
      if (mine && mine.move.point !== null)
        marks.set(mine.move.point, { label: t("practice.mymark"), kind: "mine" });
      if (item.point !== null) marks.set(item.point, { label: t("played.mark"), kind: "played" });
      if (best.point !== null) marks.set(best.point, { label: t("practice.topmark"), kind: "first" });
      board.setComparison(marks);
      dialog.classList.add("revealed");
      el("bowl").hidden = true;
      renderView(
        h(Impact, {
          points: item.result.pointLoss.toFixed(1),
          source: analysisSource(data.model, data.visits),
        }),
        el("outcome"),
      );
      const choice = mine?.estimate;
      const grade = mine && choice ? assessMove(item.before, choice, mine.move.point, item.color) : null;
      note.textContent = mine && !grade ? t("practice.unavailable") : "";
      const result =
        grade?.grade === "preferred"
          ? t("practice.match")
          : grade?.grade === "good"
            ? t("practice.good")
            : grade
              ? t("practice.loss", { x: grade.pointLoss.toFixed(1) })
              : "—";
      renderView(
        h(PracticeAnswer, {
          before: rateText(item.before.winrate_black, item.color),
          rows: [
            {
              name: t("practice.actual"),
              point: coord(item.point),
              delta: keyMoveChange(item),
              loss: t("practice.loss", { x: item.result.pointLoss.toFixed(1) }),
            },
            ...(mine
              ? [
                  {
                    name: t("practice.mine"),
                    point: coord(mine.move.point),
                    delta: keyMoveChange(item, choice ?? null),
                    loss: result,
                  },
                ]
              : []),
            { name: t("practice.best"), point: coord(best.point), delta: keyMoveChange(item, best) },
          ],
          details: [
            t("practice.actual") + " " + rateText(item.after.winrate_black, item.color),
            choice?.winrate_black != null
              ? t("practice.mine") + " " + rateText(choice.winrate_black, item.color)
              : "",
            t("practice.best") + " " + rateText(best.winrate_black!, item.color),
          ]
            .filter(Boolean)
            .join(" · "),
          source: analysisSource(data.model, data.visits),
        }),
        body,
      );
      el("plain").addEventListener("click", restoreCompare, viewEvents(body));
      el("pair").addEventListener(
        "click",
        () => {
          restoreCompare();
          compareLines(dialog, grid, record.size, item, request, start(), leavePair);
        },
        viewEvents(body),
      );
      el("reset").addEventListener("click", () => this.open(item, data), viewEvents(body));
      el("next").addEventListener(
        "click",
        () => {
          const q = this.nextPick();
          if (q && this.data) this.open(q, this.data);
        },
        viewEvents(body),
      );
      for (const btn of dialog.querySelectorAll<HTMLButtonElement>("[data-line]")) {
        btn.addEventListener("click", () => void showLine(btn.dataset.line as Line), viewEvents(body));
      }
      this.refreshNext();
    };
    renderView(h(PracticePrompt, {}), body);
    dialog.scrollTop = 0;
    el("pass").addEventListener("click", () => void submit(null), viewEvents(body));
    el("reveal").addEventListener(
      "click",
      () => {
        this.cancel?.abort();
        compare();
      },
      viewEvents(body),
    );
  }
}
