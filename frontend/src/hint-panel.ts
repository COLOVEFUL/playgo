/** 对局和复盘共用的最近落子设置、推荐列表和只读变化图。 */
import { hintProgress, readAnalysis } from "./api";
import { badge } from "./board-art";
import { kit } from "./kit";
import type { GoBoard } from "./board";
import {
  changeTitle,
  gradeTitle,
  hintWeight,
  HINT_LETTERS,
  MAX_HINTS,
  playedRate,
  playedTitle,
  rateText,
  winrateChange,
} from "./hint-style";
import { errText, t } from "./i18n";
import { coordName } from "./domain/format";
import { toast } from "./ui/dialog";
import { assessMove, topPick, type Assessment } from "./move-grade";
import type { PlayedMove, PositionHints, VariationMove } from "./types";

function readChoice(key: string, options: number[]): number {
  try {
    const value = Number(localStorage.getItem(key));
    if (options.includes(value)) return value;
  } catch {
    /* 禁用本地存储时使用内存设置 */
  }
  return options[0];
}

function saveChoice(key: string, value: number): void {
  try {
    localStorage.setItem(key, String(value));
  } catch {
    /* 保留内存设置 */
  }
}

let recent = readChoice("playgo.recent", [1, 2, 5]);
let limit = readChoice("playgo.replies", [10, 20]);

type Source = { file: string; record_version?: string } | { game_id: string; position_id: string };
type Variation = Exclude<import("./types").VariationLine, { error: unknown }>;
type DisplayHints = PositionHints & { played?: PlayedMove };
type Selection = number | "played";

export type HintLabels = Record<string, ReturnType<typeof rowLabel>>;
function rowLabel(
  point: number | null,
  size: number,
  color: number,
  after: number | null,
  before: number | null,
  result: Assessment | null,
  pending = false,
) {
  const value = before === null || after === null ? "—" : winrateChange(before, after, color);
  return {
    coordinate: point == null ? t("rv.pass_move") : coordName(point, size),
    grade: result?.grade ?? "",
    gradeLabel: result ? t(`hint.grade_${result.grade}`) : pending ? "…" : "—",
    loss: result?.byPoints ? t("hint.points_lost", { points: result.pointLoss.toFixed(1) }) : "",
    rate: after === null ? "—" : rateText(after, color),
    delta: value,
    sign: value.startsWith("+") ? "gain" : value.startsWith("−") ? "loss" : "",
  };
}

export class HintPanel {
  private section: HTMLElement;
  private rows: HTMLButtonElement[];
  private playedRow: HTMLButtonElement | null;
  private previousRow: HTMLElement;
  private status: HTMLElement;
  private side: HTMLElement;
  private bar: HTMLElement;
  private events = new AbortController();
  private slider: HTMLInputElement;
  private latest: DisplayHints | null = null;
  private snapshot: DisplayHints | null = null;
  private hovered: number | null = null;
  private selected: Selection = -1;
  private line: VariationMove[] = [];
  private step = 0;
  private request: AbortController | null = null;

  constructor(
    private root: HTMLElement,
    private board: GoBoard,
    private labels: HintLabels,
    private source: () => Source,
    private onDisplay?: (hint: PositionHints | null) => void,
  ) {
    this.section = root.querySelector(".hint-panel")!;
    this.status = this.section.querySelector(".hint-status")!;
    this.side = this.section.querySelector(".hint-baseline")!;
    this.previousRow = this.section.querySelector(".previous-row")!;
    this.bar = root.querySelector(".variation-bar")!;
    this.slider = this.bar.querySelector("input")!;
    this.rows = Array.from(this.section.querySelectorAll<HTMLButtonElement>(".hint-row"));
    this.playedRow = this.section.querySelector(".played-row");
    const { signal } = this.events;
    const bindRow = (button: HTMLButtonElement, i: Selection) => {
      button.addEventListener("click", () => this.select(i), { signal });
      button.addEventListener("mouseenter", () => this.emphasize(i), { signal });
      button.addEventListener("focus", () => this.emphasize(i), { signal });
      button.addEventListener("mouseleave", () => this.board.emphasizeHint(null), { signal });
      button.addEventListener("blur", () => this.board.emphasizeHint(null), { signal });
    };
    this.rows.forEach(bindRow);
    if (this.playedRow) bindRow(this.playedRow, "played");
    root.querySelectorAll<HTMLButtonElement>("[data-recent]").forEach((button) => {
      button.addEventListener(
        "click",
        () => {
          recent = Number(button.dataset.recent);
          saveChoice("playgo.recent", recent);
          this.syncRecent();
        },
        { signal },
      );
    });
    this.bar.querySelectorAll<HTMLButtonElement>("[data-limit]").forEach((button) => {
      button.addEventListener(
        "click",
        () => {
          const next = Number(button.dataset.limit);
          if (next === limit) return;
          limit = next;
          saveChoice("playgo.replies", limit);
          void this.loadLine();
        },
        { signal },
      );
    });
    this.bar.querySelectorAll<HTMLButtonElement>("[data-step]").forEach((button) => {
      button.addEventListener("click", () => this.go(this.step + Number(button.dataset.step)), { signal });
    });
    this.slider.addEventListener("input", () => this.go(this.slider.valueAsNumber), { signal });
    this.bar
      .querySelector<HTMLButtonElement>("[data-close]")!
      .addEventListener("click", () => this.close(), { signal });
    window.addEventListener("playgo-kit", this.paintBadges, { signal });
    this.syncRecent();
  }

  dispose(): void {
    this.events.abort();
    this.latest = null;
    this.close();
  }

  private paintBadges = () => {
    const hint = this.snapshot ?? this.latest;
    if (!hint) return;
    if (hint.played && this.playedRow) {
      badge(this.playedRow.querySelector("canvas")!, kit, { label: t("played.mark"), kind: "played" });
    }
    this.rows.forEach((row, i) => {
      const move = hint.moves[i];
      if (!move || row.hidden) return;
      const assessment = assessMove(hint, move, move.point, hint.to_play);
      badge(row.querySelector("canvas")!, kit, {
        label: HINT_LETTERS[i],
        kind: assessment?.grade === "preferred" ? "first" : "hint",
        amount: hintWeight(assessment),
        shared: hint.played?.point === move.point && hint.played.color === hint.to_play,
      });
    });
  };

  syncRecent(): void {
    this.root.querySelectorAll<HTMLButtonElement>("[data-recent]").forEach((button) => {
      button.setAttribute("aria-pressed", String(Number(button.dataset.recent) === recent));
    });
    this.board.setRecentCount(recent);
  }

  private emphasize(i: Selection): void {
    const move = i === "played" ? this.latest?.played : this.latest?.moves[i];
    if (!this.snapshot) this.board.emphasizeHint(move?.point ?? null);
  }

  hover(point: number | null): void {
    this.hovered = point;
    this.playedRow?.classList.toggle("hover", point !== null && this.latest?.played?.point === point);
    this.rows.forEach((row, i) => row.classList.toggle("hover", this.latest?.moves[i]?.point === point));
  }

  private showPrevious(hint: DisplayHints | null): void {
    const row = this.previousRow;
    const last = hint?.previous;
    row.hidden = !last;
    if (!hint || !last) return;
    const { color, point, before } = last;
    const after = hint.winrate_black;
    row.querySelector(".previous-name")!.textContent = t("hint.previous", {
      n: hint.move_count,
      color: t(color === 1 ? "stone.black" : "stone.white"),
    });
    row.querySelector("i")!.className = `stone-ico ${color === 1 ? "b" : "w"}`;
    if (typeof before === "string") {
      this.labels.previous = rowLabel(point, this.board.size, color, after, null, null, before === "pending");
      row.title = t(`hint.previous_${before}`);
      return;
    }
    const result = assessMove(before, hint, point, color);
    this.labels.previous = rowLabel(point, this.board.size, color, after, before.winrate_black, result);
    row.title = changeTitle(before.winrate_black, after, color) + "\n" + gradeTitle(result);
  }

  private showPlayed(hint: DisplayHints | null): void {
    const row = this.playedRow;
    if (!row) return;
    const move = hint?.played;
    row.hidden = !move;
    if (!hint || !move) return;
    const overlap =
      hint.recommend_pass || move.color !== hint.to_play
        ? -1
        : hint.moves.findIndex((m) => m.point === move.point);
    this.labels.played = {
      ...rowLabel(
        move.point,
        this.board.size,
        move.color,
        move.winrate_black,
        hint.winrate_black,
        assessMove(hint, move, move.point, move.color),
      ),
      rate: playedRate(move),
    };
    row.querySelector(".played-name")!.textContent =
      t("played.name", { n: move.n, color: t(move.color === 1 ? "stone.black" : "stone.white") }) +
      (overlap < 0 ? "" : ` · ${HINT_LETTERS[overlap]}`) +
      (move.source ? ` · ${t(`review.${move.source}`)}` : "");
    row.title = playedTitle(move, hint);
    if (row.matches(":hover")) this.emphasize("played");
  }

  private showBasis(hint: DisplayHints | null): void {
    const basis = this.section.querySelector(".hint-basis")!;
    if (!hint) {
      basis.textContent = "";
      return;
    }
    const before = hint.previous?.before;
    const previous =
      before && typeof before !== "string" && hint.previous
        ? assessMove(before, hint, hint.previous.point, hint.previous.color)
        : null;
    const pick = topPick(hint);
    const full = Number.isFinite(pick?.winrate_black) && Number.isFinite(pick?.score_lead_black);
    basis.textContent =
      t(full ? "hint.basis" : "hint.basis_before") +
      (previous && previous.againstPick !== full
        ? " · " + t(previous.againstPick ? "hint.prior_pick" : "hint.fallback")
        : "");
  }

  update(hint: DisplayHints | null, message = "", busy = false): void {
    this.latest = hint;
    if (this.snapshot && hint) {
      // 冻结根胜率、候选和主线，只允许尚在等待的上一手和原谱结果补齐。
      if (
        this.snapshot.previous?.before === "pending" &&
        hint.previous &&
        hint.previous.before !== "pending" &&
        hint.move_count === this.snapshot.move_count
      ) {
        this.snapshot.previous = hint.previous;
        this.showPrevious(this.snapshot);
      }
      const played = this.snapshot.played;
      if (played?.winrate_black === null && hint.played?.n === played.n) {
        const { winrate_black, score_lead_black, failed, source } = hint.played;
        this.snapshot.played = { ...played, winrate_black, score_lead_black, failed, source };
        this.showPlayed(this.snapshot);
      }
      this.showBasis(this.snapshot);
      this.onDisplay?.(this.snapshot);
      return;
    }
    if (this.snapshot) this.close();
    this.section.hidden = !hint && !message;
    this.section.setAttribute("aria-busy", String(hint?.thinking ?? busy));
    const color = t(hint?.to_play === 1 ? "stone.black" : "stone.white");
    this.side.hidden = !hint;
    this.side.textContent = hint
      ? t("hint.rate", { color, n: hint.move_count + 1, rate: rateText(hint.winrate_black, hint.to_play) })
      : "";
    this.showBasis(hint);
    const moves = hint && !hint.recommend_pass ? hint.moves.slice(0, MAX_HINTS) : [];
    this.showPrevious(hint);
    this.showPlayed(hint);
    this.onDisplay?.(hint);
    this.hover(this.hovered);
    this.rows.forEach((row, i) => {
      const move = moves[i];
      row.hidden = !move;
      if (!hint || !move) return;
      const result = assessMove(hint, move, move.point, hint.to_play);
      this.labels[i] = rowLabel(
        move.point,
        this.board.size,
        hint.to_play,
        move.winrate_black,
        hint.winrate_black,
        result,
      );
      row.title =
        changeTitle(hint.winrate_black, move.winrate_black, hint.to_play) +
        "\n" +
        gradeTitle(result) +
        "\n" +
        t("pv.try");
      if (row.matches(":hover")) this.emphasize(i);
    });
    this.paintBadges();
    if (hint?.recommend_pass) {
      const pass = hint.pass_winrate_black;
      message = t("hint.pass", {
        rate: pass == null ? "—" : rateText(pass, hint.to_play),
        delta: pass == null ? "—" : winrateChange(hint.winrate_black, pass, hint.to_play),
      });
    } else if (hint && !moves.length) message = t("rv.hint_empty");
    this.status.textContent = hint ? `${message || t("pv.try")}\n${hintProgress(hint)}` : message;
  }

  private select(index: Selection): void {
    if (index === this.selected) return this.close();
    if (!this.latest) return;
    this.snapshot ??= this.latest;
    this.selected = index;
    this.line = [];
    this.bar.hidden = false;
    this.root.querySelector<HTMLElement>(".recent-setting")!.inert = true;
    this.root.classList.add("viewing-pv");
    this.root.scrollTop = 0;
    this.playedRow?.setAttribute("aria-pressed", String(index === "played"));
    this.rows.forEach((row, i) => row.setAttribute("aria-pressed", String(i === index)));
    document.addEventListener("keydown", this.keydown, true);
    void this.loadLine();
  }

  private async loadLine(): Promise<void> {
    this.request?.abort();
    const snapshot = this.snapshot!;
    const move = this.selected === "played" ? snapshot.played! : snapshot.moves[this.selected];
    const controller = new AbortController();
    this.request = controller;
    this.bar.querySelectorAll<HTMLButtonElement>("[data-limit]").forEach((button) => {
      button.setAttribute("aria-pressed", String(Number(button.dataset.limit) === limit));
    });
    this.section.setAttribute("aria-busy", "true");
    this.status.textContent = t("pv.searching");
    this.go(limit);
    // 切换到 20 手时尽量复用已展示的续算结果，前十手保持一致。
    let pv = move.pv?.length ? move.pv : [move.point];
    if (this.line.length > pv.length) pv = this.line.map((step) => step.point);
    let failed = false;
    try {
      if (this.line.length > limit) return;
      const source = this.source();
      if ("file" in source && !source.record_version) throw new Error(t("err.record_stale"));
      const stream = readAnalysis<Variation>("/api/hint/variation", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...source,
          moves: snapshot.move_count,
          pv,
          limit,
          played: this.selected === "played" || undefined,
        }),
      });
      for await (const report of stream) {
        if (controller.signal.aborted) return;
        if (
          "file" in source &&
          (report.record_version !== source.record_version || report.move_count !== snapshot.move_count)
        )
          throw new Error(t("err.record_stale"));
        const follow = this.step >= this.line.length - 1;
        this.line = report.moves;
        this.go(follow ? limit : this.step);
        if (report.done) return;
      }
      throw new Error(t("pv.failed"));
    } catch (error) {
      if (controller.signal.aborted) return;
      failed = true;
      toast(errText(error), true);
      if (!this.line.length) this.close();
    } finally {
      if (this.request === controller) {
        this.request = null;
        this.section.setAttribute("aria-busy", "false");
        this.status.textContent = t(
          failed ? "pv.failed" : this.line.length <= limit ? "pv.ended" : "pv.readonly",
        );
      }
    }
  }

  private go(n: number): void {
    const last = Math.max(0, Math.min(limit, this.line.length - 1));
    this.step = Math.max(0, Math.min(last, n));
    const move = this.line[this.step];
    const letter = this.selected === "played" ? t("played.mark") : HINT_LETTERS[this.selected];
    const point =
      this.selected === "played" ? this.snapshot!.played!.point : this.snapshot!.moves[this.selected].point;
    const origin = point === null ? t("rv.pass_move") : coordName(point, this.board.size);
    this.board.setVariation(this.line.slice(0, this.step + 1), letter);
    this.bar.querySelector("strong")!.textContent =
      this.selected === "played"
        ? t("played.line", { n: this.snapshot!.played!.n, coord: origin })
        : `${t("pv.title")}  ${letter} · ${origin}`;
    this.slider.max = String(last);
    this.slider.value = String(this.step);
    this.bar.querySelectorAll<HTMLButtonElement>("[data-step]").forEach((button) => {
      button.disabled = Number(button.dataset.step) < 0 ? this.step === 0 : this.step === last;
    });
    const coord = move?.point == null ? t("rv.pass_move") : coordName(move.point, this.board.size);
    this.bar.querySelector("output")!.textContent = move
      ? `${this.step} / ${last}   ${move.color === 1 ? "●" : "○"} ${coord}`
      : t("pv.searching");
  }

  private keydown = (event: KeyboardEvent) => {
    if (document.querySelector("dialog[open]")) return;
    // 变化图在捕获阶段监听，先让棋盘大小控件处理方向键与收起操作。
    if (
      event.target instanceof Element &&
      ((event.key.startsWith("Arrow") && event.target.matches(".board-scale input")) ||
        (event.key === "Escape" && event.target.closest(".board-scale.expanded")))
    )
      return;
    if (event.key === "Escape") this.close();
    else if (event.key === "ArrowLeft") this.go(this.step - 1);
    else if (event.key === "ArrowRight") this.go(this.step + 1);
    else if (!((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z")) return;
    event.preventDefault();
    event.stopPropagation();
  };

  close(): void {
    if (!this.snapshot) return;
    document.removeEventListener("keydown", this.keydown, true);
    this.request?.abort();
    this.request = null;
    this.snapshot = null;
    this.selected = -1;
    this.line = [];
    this.root.classList.remove("viewing-pv");
    this.root.querySelector<HTMLElement>(".recent-setting")!.inert = false;
    this.bar.hidden = true;
    this.playedRow?.setAttribute("aria-pressed", "false");
    this.rows.forEach((row) => row.setAttribute("aria-pressed", "false"));
    this.board.setVariation(null);
    if (this.latest) this.update(this.latest);
  }
}
