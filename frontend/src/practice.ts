/** 独立的复盘练习。进入时固定题目，后台新增分析只更新待选清单。 */
import { api, readAnalysis } from "./api";
import { GoBoard } from "./board";
import { errText, t } from "./i18n";
import { coordName } from "./main";
import { analysisSource } from "./model-label";
import { assessMove } from "./move-grade";
import { keyMoveChange, keyMoves, type KeyMove } from "./key-moves";
import { changeTitle, rateText } from "./hint-style";
import type { MoveEstimate, RecordDetail, ReviewAnalysis, VariationMove } from "./types";

type Line = "played" | "top";
type Estimate = { move: VariationMove; estimate: MoveEstimate | null };
type Replay = (grid: Int8Array, record: RecordDetail, n: number) => void;
function label(key: KeyMove) {
  return t("practice.question", { n: key.n, color: t(key.color === 1 ? "stone.black" : "stone.white") });
}

function deltaCell(delta: string | null, compact = false): string {
  if (!delta) return "";
  const sign = delta.startsWith("+") ? "gain" : delta.startsWith("−") ? "loss" : "flat";
  return `<span class="key-delta" data-sign="${sign}">${compact ? delta : t("practice.delta", { delta })}</span>`;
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
  private lastList = "";
  private currentMove = 0;

  constructor(private container: HTMLElement, private replay: Replay, private finish: (n: number) => void) {
    container.addEventListener("click", event => {
      const button = (event.target as HTMLElement).closest("button");
      if (!button) return;
      const { side, n } = button.dataset;
      if (side != null) this.side = Number(side);
      else if (n != null) {
        const item = this.picks.find(p => p.n === Number(n));
        if (item && this.data) this.open(item, this.data);
        return;
      } else this.all = !this.all;
      this.renderList();
    });
  }

  close(): void {
    this.cancel?.abort();
    this.board?.dispose();
    this.dialog?.close();
    this.dialog?.remove();
    this.dialog = null;
    this.board = undefined;
  }

  update(record: RecordDetail, data: ReviewAnalysis | null): void {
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
    const complete = data && data.positions.length === r.moves.length + 1 && data.pick_version === 2
      && data.record_version === r.record_version;
    const status = t(!complete ? "practice.so_far" : this.all ? "practice.total" : "practice.picked", {
      count: this.picks.length,
    });
    const html = `<div class="key-heading"><h3>${t("practice.title")}</h3>
      <span class="key-status">${status}</span>
      <button class="text-action" id="key-all">${t(this.all ? "practice.top" : "practice.all")}</button></div>
      <div class="pick-sides" role="group" aria-label="${t("practice.select")}">
        ${[1, 2, 0].map(i => `<button data-side="${i}" aria-pressed="${i === this.side}">${t(
          i === 1 ? "stone.black" : i === 2 ? "stone.white" : "practice.both")}</button>`).join("")}
      </div>
      ${this.picks.length ? `<div class="key-columns" title="${t("practice.basis")}">
        <span>${t("practice.move")}</span><span>${t("practice.rate_delta")}</span><span>${t("practice.vs_pick")}</span>
      </div>` : ""}
      <div class="key-list">${this.picks.map(q => {
        const loss = t("practice.loss", { x: q.result.pointLoss.toFixed(1) });
        const change = changeTitle(q.before.winrate_black, q.after.winrate_black, q.color);
        return `<button data-n="${q.n}" title="${change} · ${loss}" aria-label="${label(q)} · ${change} · ${loss}">
          <span>${t("practice.row", { color: t(q.color === 1 ? "stone.black" : "stone.white"), n: q.n })}</span>${deltaCell(keyMoveChange(q), true)}
          <b>${t("hint.points_lost", { points: q.result.pointLoss.toFixed(1) })}</b>
        </button>`;
      }).join("") || `<p>${t(complete || !r.moves.length ? "practice.empty" : "practice.wait")}</p>`}</div>`;
    if (html !== this.lastList) {
      this.container.innerHTML = html;
      this.lastList = html;
    }
    this.refreshNext();
  }

  private nextPick(): KeyMove | undefined {
    // 分析推进后精选清单可能变化，按题面手数向后找，不依赖旧下标。
    return this.picks.find(q => q.n > this.currentMove);
  }

  private refreshNext(): void {
    const next = this.dialog?.querySelector<HTMLButtonElement>("#practice-next");
    if (next) next.disabled = !this.nextPick();
  }

  private open(item: KeyMove, data: ReviewAnalysis): void {
    const record = this.record!;
    this.close();
    this.currentMove = item.n;
    const dialog = document.createElement("dialog");
    this.dialog = dialog;
    dialog.className = "practice-dialog";
    dialog.setAttribute("aria-labelledby", "practice-title");
    dialog.innerHTML = `<div class="practice-inner">
        <div class="practice-board board-frame"><canvas id="practice-canvas"></canvas></div>
        <div class="practice-content">
          <small>${t("practice.title")} · ${t("board.lines", {n: record.size})}</small>
          <h2 id="practice-title">${label(item)}</h2>
          <div id="practice-body"></div>
          <p id="practice-note" role="status"></p>
          <button class="btn" id="practice-back">${t("practice.back", { n: item.n })}</button>
        </div></div>`;
    document.body.append(dialog);
    const el = (id: string) => dialog.querySelector<HTMLElement>("#practice-" + id)!;
    const body = el("body"), note = el("note");
    const exit = () => { this.close(); this.finish(item.n); };
    dialog.oncancel = event => { event.preventDefault(); exit(); };
    dialog.onkeydown = event => event.stopPropagation();
    el("back").onclick = exit;
    dialog.showModal();
    const grid = new Int8Array(record.size ** 2);
    this.replay(grid, record, item.n - 1);
    const board = this.board = new GoBoard(el("canvas") as HTMLCanvasElement, { onPlay: p => void submit(p) });
    board.setSize(record.size);
    board.mode = "review";
    board.setHistory(record.moves, item.n - 1);
    board.setPosition(grid, record.moves[item.n - 2]?.point ?? null, item.color);
    board.clickableColor = item.color;
    const best = item.before.best!;
    const pair = (value: MoveEstimate) => [value.winrate_black, value.score_lead_black];
    const request = {
      file: record.file, record_version: record.record_version, n: item.n,
      model: data.model, backend: data.backend, visits: data.visits,
      basis: { point: best.point, before: pair(item.before), best: pair(best), after: pair(item.after) },
    };
    const coord = (p: number | null) => p === null ? t("rv.pass_move") : coordName(p, record.size);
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
        const value = await api<Estimate>("/api/review/practice", { ...request, point }, signal);
        if (signal.aborted) return;
        board.setVariation([value.move], t("practice.mymark"));
        compare(value);
      } catch (e) {
        if (!signal.aborted) note.textContent = errText(e);
      } finally { busy = false; }
    };
    const showLine = async (line: Line) => {
      const signal = start();
      const steps = el("steps");
      const mark = t(line === "played" ? "played.mark" : "practice.topmark");
      note.textContent = t("practice.estimate");
      board.setVariation(null);
      board.setHints(null);
      steps.hidden = false;
      steps.innerHTML = `<button class="btn" id="practice-prev" aria-label="${t("rv.prev")}">‹</button>
        <span id="practice-step"></span><button class="btn" id="practice-forward" aria-label="${t("rv.next")}">›</button>`;
      for (const btn of dialog.querySelectorAll<HTMLButtonElement>("[data-line]")) {
        btn.setAttribute("aria-pressed", String(btn.dataset.line === line));
      }
      let moves: VariationMove[] = [], index = 1;
      const display = () => {
        board.setVariation(moves.slice(0, index), mark);
        el("step").textContent = t("practice.line", { i: index - 1, n: moves.length - 1 })
          + " · " + coord(moves[index - 1].point);
        (el("prev") as HTMLButtonElement).disabled = index <= 1;
        (el("forward") as HTMLButtonElement).disabled = index >= moves.length;
      };
      el("prev").onclick = () => { if (index > 1) { index--; display(); } };
      el("forward").onclick = () => { if (index < moves.length) { index++; display(); } };
      try {
        for await (const chunk of readAnalysis<{ moves: VariationMove[]; done: boolean }>("/api/review/practice", {
          method: "POST", signal, headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...request, line, point: line === "played" ? item.point : best.point }),
        })) {
          if (signal.aborted) return;
          moves = chunk.moves;
          display();
          note.textContent = chunk.done ? "" : t("practice.estimate");
        }
      } catch (e) {
        if (!signal.aborted) {
          if (!moves.length) steps.hidden = true;
          note.textContent = errText(e);
        }
      }
    };
    const compare = (mine?: Estimate) => {
      board.clickableColor = null;
      const choice = mine?.estimate;
      const grade = mine && choice ? assessMove(item.before, choice, mine.move.point, item.color) : null;
      note.textContent = mine && !grade ? t("practice.unavailable") : "";
      const result = grade?.grade === "preferred" ? t("practice.match")
        : grade?.grade === "good" ? t("practice.good") : grade
          ? t("practice.loss", { x: grade.pointLoss.toFixed(1) }) : "—";
      body.innerHTML = `<div class="compare-list">
          <p class="compare-before">${t("practice.before", { rate: rateText(item.before.winrate_black, item.color) })}</p>
          <div><span>${t("practice.actual")}</span><b>${coord(item.point)}</b>${deltaCell(keyMoveChange(item))}<em>${t("practice.loss",{x:item.result.pointLoss.toFixed(1)})}</em></div>
          ${mine ? `<div><span>${t("practice.mine")}</span><b>${coord(mine.move.point)}</b>${deltaCell(keyMoveChange(item, choice ?? null))}<em>${result}</em></div>` : ""}
          <div><span>${t("practice.best")}</span><b>${coord(best.point)}</b>${deltaCell(keyMoveChange(item, best))}</div>
        </div>
        <details><summary>${t("practice.details")}</summary>
          ${t("practice.actual")} ${rateText(item.after.winrate_black, item.color)} ·
          ${choice?.winrate_black != null ? t("practice.mine") + " " + rateText(choice.winrate_black, item.color) + " · " : ""}
          ${t("practice.best")} ${rateText(best.winrate_black!, item.color)}<br>
          ${analysisSource(data.model, data.visits)}</details>
        <div class="practice-actions">
          <button class="btn" data-line="played">${t("practice.played_line")}</button>
          <button class="btn" data-line="top">${t("practice.best_line")}</button>
        </div>
        <div id="practice-steps" hidden></div>
        <div class="practice-actions">
          <button class="btn" id="practice-reset">${t("practice.reset")}</button>
          <button class="btn primary" id="practice-next">${t("practice.next")}</button>
        </div>`;
      el("reset").onclick = () => this.open(item, data);
      el("next").onclick = () => {
        const q = this.nextPick();
        if (q && this.data) this.open(q, this.data);
      };
      for (const btn of dialog.querySelectorAll<HTMLButtonElement>("[data-line]")) {
        btn.onclick = () => void showLine(btn.dataset.line as Line);
      }
      this.refreshNext();
    };
    body.innerHTML = `<p class="practice-prompt">${t("practice.prompt")}</p>
      <div class="practice-actions">
        <button class="btn" id="practice-pass">${t("play.pass")}</button>
        <button class="btn primary" id="practice-reveal">${t("practice.show")}</button>
      </div>`;
    el("pass").onclick = () => void submit(null);
    el("reveal").onclick = () => { this.cancel?.abort(); compare(); };
  }
}
