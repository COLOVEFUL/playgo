/** 拟真围棋棋盘 Canvas 组件。

可选盘材和棋子（渐变+高光+投影）、落子/提子动画、
悬停幽灵子、AI 推荐标记、形势热力图、死子标记、复盘导航。
*/

import type { HintMove, HintPosition, PlayedMove, VariationMove } from "./types";
import { changeTitle, gradeTitle, HINT_LETTERS, hintWeight, MAX_HINTS, playedTitle } from "./hint-style";
import { assessMove } from "./move-grade";
import { kit } from "./kit";
import { paintFace, paintFocus, paintMarker, paintStone, type Marker } from "./board-art";
import { t } from "./i18n";

const BLACK = 1;
const WHITE = 2;
const DEAD_THRESHOLD = 0.25; // 与后端 SessionCoordinator.auto_scoring 的死子判定一致

export interface BoardCallbacks {
  onPlay?: (point: number) => void;
  onToggleDead?: (point: number) => void;
  onHover?: (point: number | null) => void;
}

interface Anim {
  t0: number; // performance.now()
  dur: number;
  kind: "place" | "capture";
  color: number;
}

export class GoBoard {
  readonly canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private cb: BoardCallbacks;
  private sizeN = 19;
  private board: Int8Array;
  private lastMove: number | null = null;
  private recent: { point: number; color: number; n: number }[] = [];
  private recentCount = 1;
  private preview: { grid: Int8Array; marks: Map<number, string>; last: number | null } | null = null;
  private emphasized: number | null = null;
  private toPlay = BLACK;
  private hintPosition: HintPosition | null = null;
  private played: PlayedMove | null = null;
  private territory: number[] | null = null;
  private dead = new Set<number>();
  private anims = new Map<number, Anim>();
  private hover: number | null = null;
  private raf = 0;
  private readonly inputs = new AbortController();
  private observer: ResizeObserver;
  private cssSize = 0;
  private dpr = 1;
  private background: HTMLCanvasElement | null = null;
  private comparison: ReadonlyMap<number, Marker> | null = null;
  private kitChanged = () => { this.background = null; this.render(); };

  /** 当前路数（公开只读） */
  get size(): number {
    return this.sizeN;
  }

  /** play: 人落子；scoring: 点死子；review: 从当前局面试下 */
  mode: "play" | "scoring" | "review" = "play";
  /** 哪一方的轮次允许点击落子（null=不可落子） */
  clickableColor: number | null = BLACK;

  constructor(canvas: HTMLCanvasElement, cb: BoardCallbacks = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d")!;
    this.cb = cb;
    this.board = new Int8Array(this.sizeN * this.sizeN);
    this.bindInput();
    window.addEventListener("playgo-kit", this.kitChanged);
    this.observer = new ResizeObserver(() => this.layout());
    this.observer.observe(canvas.parentElement ?? canvas);
    this.layout();
  }

  dispose(): void {
    this.inputs.abort();
    window.removeEventListener("playgo-kit", this.kitChanged);
    this.background = null;
    this.observer.disconnect();
    cancelAnimationFrame(this.raf);
  }

  // ── 布局 ─────────────────────────────────────────────

  private get margin(): number {
    // 小棋盘边缘至少留一格，容纳边线棋子、悬停圈与坐标。绘制和点击共用此边距。
    return this.cssSize * Math.max(0.055, 1 / (this.sizeN + 1));
  }
  private get cell(): number {
    return (this.cssSize - this.margin * 2) / (this.sizeN - 1);
  }
  gx(i: number): number {
    return this.margin + (i - 1) * this.cell;
  }

  private layout(): void {
    const parent = this.canvas.parentElement;
    const w = parent ? Math.min(parent.clientWidth, parent.clientHeight) : 640;
    if (this.hover !== null) {
      this.hover = null;
      this.cb.onHover?.(null);
      this.updateHintTitle();
    }
    this.background = null;
    this.cssSize = w;
    if (!w) return; // 屏幕隐藏时不按零尺寸重建画布，重新可见后由观察器布局。
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(this.cssSize * this.dpr);
    this.canvas.height = Math.round(this.cssSize * this.dpr);
    this.canvas.style.width = `${this.cssSize}px`;
    this.canvas.style.height = `${this.cssSize}px`;
    this.render();
  }

  // ── 状态 ─────────────────────────────────────────────

  setSize(n: number): void {
    this.background = null;
    this.comparison = null;
    this.sizeN = n;
    this.board = new Int8Array(n * n);
    this.dead.clear();
    this.anims.clear();
    this.lastMove = null;
    this.recent = [];
    this.preview = null;
    this.hover = null;
    this.hintPosition = null;
    this.played = null;
    this.emphasized = null;
    this.territory = null;
    this.updateHintTitle();
  }

  setRecentCount(count: number): void {
    this.recentCount = count;
    this.render();
  }

  /** 使用真实手数。停一手保留序号，提子后同点再下只标最新那手。 */
  setHistory(moves: { color: number; point: number | null }[], end = moves.length): void {
    this.recent = [];
    for (let n = end; n > 0 && this.recent.length < 5; n--) {
      const { point, color } = moves[n - 1];
      if (point !== null) this.recent.push({ point, color, n });
    }
  }

  emphasizeHint(point: number | null): void {
    this.emphasized = point;
    this.render();
  }

  /** 重下揭晓时只标出落点，不向真实局面写入棋子。 */
  setComparison(marks: ReadonlyMap<number, Marker> | null): void {
    this.comparison = marks;
    this.hover = null;
    this.render();
  }

  /** 在快照副本上重放变化，退出时原局面和覆盖层仍然完整。 */
  setVariation(moves: VariationMove[] | null, letter = ""): void {
    this.preview = null;
    this.hover = null;
    this.emphasized = null;
    if (moves) {
      const grid = this.board.slice();
      const marks = new Map<number, string>();
      moves.forEach(({ point, color, captured }, i) => {
        if (point === null) return;
        grid[point] = color;
        marks.set(point, i ? String(i) : letter);
        for (const p of captured) {
          grid[p] = 0;
          marks.delete(p);
        }
      });
      this.preview = { grid, marks, last: moves[moves.length - 1]?.point ?? null };
    }
    this.updateHintTitle();
    this.render();
  }

  setPosition(board: ArrayLike<number>, lastMove: number | null, toPlay: number): void {
    this.board = Int8Array.from(board);
    this.lastMove = lastMove;
    this.toPlay = toPlay;
    this.updateHintTitle();
    this.render();
  }

  /** 播放一手：设置位置并触发挥子动画（captured 为被提点及其颜色） */
  playMove(
    board: ArrayLike<number>,
    point: number | null,
    color: number,
    captured: { point: number; color: number }[],
  ): void {
    this.board = Int8Array.from(board);
    this.lastMove = point;
    this.toPlay = color === BLACK ? WHITE : BLACK;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      this.anims.clear();
      this.render();
      return;
    }
    const now = performance.now();
    if (point != null) this.anims.set(point, { t0: now, dur: 200, kind: "place", color });
    for (const c of captured) this.anims.set(c.point, { t0: now, dur: 340, kind: "capture", color: c.color });
    this.schedule();
  }

  private get hints(): HintMove[] | null {
    return this.hintPosition?.recommend_pass ? null : this.hintPosition?.moves ?? null;
  }

  setHints(h: HintPosition | null, territory = this.territory, played: PlayedMove | null = null): void {
    this.hintPosition = h;
    this.played = played;
    this.territory = territory;
    this.updateHintTitle();
    this.render();
  }
  setTerritory(t: number[] | null): void {
    if (this.territory === t) return;
    this.territory = t;
    this.render();
  }
  setDeadStones(pts: Iterable<number>): void {
    this.dead = new Set(pts);
    this.render();
  }

  // ── 输入 ─────────────────────────────────────────────

  private bindInput(): void {
    this.canvas.addEventListener("mousemove", (e) => {
      if (this.preview) return;
      const p = this.pointAt(e);
      if (p !== this.hover) {
        this.hover = p;
        this.updateHintTitle();
        this.cb.onHover?.(p);
        this.render();
      }
    }, { signal: this.inputs.signal });
    this.canvas.addEventListener("mouseleave", () => {
      this.hover = null;
      this.updateHintTitle();
      this.cb.onHover?.(null);
      this.render();
    }, { signal: this.inputs.signal });
    this.canvas.addEventListener("click", (e) => {
      if (this.preview) return;
      const p = this.pointAt(e);
      if (p == null) return;
      if (this.mode === "scoring") {
        if (this.board[p] !== 0) this.cb.onToggleDead?.(p);
      } else if (this.canPlayAt(p)) {
        this.cb.onPlay?.(p);
      }
    }, { signal: this.inputs.signal });
  }

  private canPlayAt(point: number): boolean {
    return this.mode !== "scoring" && this.clickableColor === this.toPlay && this.board[point] === 0;
  }

  private pointAt(e: MouseEvent): number | null {
    const r = this.canvas.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * this.cssSize;
    const py = ((e.clientY - r.top) / r.height) * this.cssSize;
    const x = Math.round((px - this.margin) / this.cell) + 1;
    const y = Math.round((py - this.margin) / this.cell) + 1;
    if (x < 1 || x > this.sizeN || y < 1 || y > this.sizeN) return null;
    // 距交叉点太远不算
    const dx = px - this.gx(x);
    const dy = py - this.gx(y);
    if (dx * dx + dy * dy > this.cell * this.cell * 0.36) return null;
    return (y - 1) * this.sizeN + (x - 1);
  }

  // ── 渲染 ─────────────────────────────────────────────

  private schedule(): void {
    if (this.raf || this.inputs.signal.aborted) return;
    const loop = () => {
      const now = performance.now();
      let active = false;
      for (const [p, a] of this.anims) {
        if (now - a.t0 > a.dur + 60) this.anims.delete(p);
        else active = true;
      }
      this.paint();
      this.raf = active ? requestAnimationFrame(loop) : 0;
    };
    this.raf = requestAnimationFrame(loop);
  }

  // 同一帧里的盘面、候选和归属变更只绘制最后一份状态。
  render(): void {
    this.schedule();
  }

  private paint(): void {
    const { ctx } = this;
    const S = this.cssSize;
    if (!S) return;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, S, S);
    if (!this.background) {
      const bg = document.createElement("canvas");
      bg.width = this.canvas.width;
      bg.height = this.canvas.height;
      const brush = bg.getContext("2d")!;
      brush.scale(this.dpr, this.dpr);
      paintFace(brush, S, this.sizeN, this.margin, kit.surface);
      this.background = bg;
    }
    if (this.canvas.dataset.surface !== kit.surface) this.canvas.dataset.surface = kit.surface;
    ctx.drawImage(this.background, 0, 0, S, S);
    this.drawStones();
    if (this.preview) {
      this.drawLabels(this.preview.marks, this.preview.grid, this.preview.last);
      return;
    }
    if (this.mode === "scoring") this.drawDeadMarks();
    else {
      const marks = new Map<number, string>();
      for (const { point, color, n } of this.recent.slice(0, this.recentCount)) {
        if (this.board[point] === color && !marks.has(point)) marks.set(point, String(n));
      }
      if (this.territory) this.drawTerritory(marks);
      this.drawLabels(marks, this.board, this.lastMove);
    }
    if (this.comparison) {
      for (const [point, marker] of this.comparison) this.marker(point, marker);
      return;
    }
    if ((this.hints || this.played) && this.mode !== "scoring") this.drawHints();
    this.drawHover();
  }

  private drawStone(x: number, y: number, color: number, alpha = 1, scale = 1): void {
    const seed = Math.round((x + y * this.sizeN) / this.cell);
    paintStone(this.ctx, kit, x, y, this.cell * scale, color, alpha, seed);
  }

  private drawStones(): void {
    const now = performance.now();
    const N = this.sizeN;
    const stones = this.preview?.grid ?? this.board;
    for (let p = 0; p < N * N; p++) {
      const c = stones[p];
      const a = this.preview ? null : this.anims.get(p);
      if (c === 0 && a?.kind !== "capture") continue;
      const x = this.gx((p % N) + 1);
      const y = this.gx(Math.floor(p / N) + 1);
      if (!a) {
        this.drawStone(x, y, c, this.dead.has(p) ? 0.35 : 1);
        continue;
      }
      const t = Math.min(1, (now - a.t0) / a.dur);
      if (a.kind === "place") {
        const ease = 1 - Math.pow(1 - t, 3);
        this.drawStone(x, y - (1 - ease) * this.cell * 0.25, c, 0.5 + 0.5 * ease, 0.8 + 0.2 * ease);
      } else {
        this.drawStone(x, y, a.color, 1 - t, 1 - t * 0.2);
      }
    }
  }

  private drawDeadMarks(): void {
    const { ctx } = this;
    const N = this.sizeN;
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(200,60,40,.95)";
    for (const p of this.dead) {
      const x = this.gx((p % N) + 1);
      const y = this.gx(Math.floor(p / N) + 1);
      const s = this.cell * 0.18;
      ctx.beginPath();
      ctx.moveTo(x - s, y - s);
      ctx.lineTo(x + s, y + s);
      ctx.moveTo(x + s, y - s);
      ctx.lineTo(x - s, y + s);
      ctx.stroke();
    }
  }

  private drawLabels(marks: Map<number, string>, grid: Int8Array, last: number | null): void {
    const { ctx, cell } = this;
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const [point, label] of marks) {
      const x = this.gx((point % this.sizeN) + 1);
      const y = this.gx(Math.floor(point / this.sizeN) + 1);
      const black = grid[point] === BLACK;
      const candidate = this.preview && HINT_LETTERS.includes(label);
      if (point === last || candidate) {
        ctx.strokeStyle = candidate ? (black ? "#efd48b" : "#906220") : black ? "#ff966e" : "#b34222";
        ctx.lineWidth = Math.max(1.25, cell * 0.052);
        ctx.beginPath();
        ctx.arc(x, y, cell * 0.406, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.fillStyle = black ? "#fffaf0" : "#211c17";
      ctx.font = `bold ${Math.min(26, cell * (label.length > 2 ? 0.345 : 0.49))}px Arial,sans-serif`;
      ctx.fillText(label, x, y + cell * 0.018, cell * 0.66);
    }
    ctx.restore();
  }

  private updateHintTitle(): void {
    const position = this.hintPosition;
    if (!position || this.hover === null) {
      this.canvas.title = "";
      return;
    }
    if (this.played?.point === this.hover) {
      this.canvas.title = playedTitle(this.played, position);
      return;
    }
    const hint = this.hints?.slice(0, MAX_HINTS).find((item) => item.point === this.hover);
    this.canvas.title = hint ? [
      changeTitle(position.winrate_black, hint.winrate_black, position.to_play),
      gradeTitle(assessMove(position, hint, hint.point, position.to_play)),
    ].filter(Boolean).join("\n") : "";
  }

  private marker(point: number, marker: Marker): void {
    const x = this.gx(point % this.sizeN + 1);
    const y = this.gx(Math.floor(point / this.sizeN) + 1);
    paintMarker(this.ctx, kit.signal, x, y, this.cell, marker);
    if (point === this.emphasized) paintFocus(this.ctx, x, y, this.cell);
  }

  private drawHints(): void {
    const hints = this.hints?.slice(0, MAX_HINTS) ?? [];
    const played = this.played?.point;
    hints.forEach((move, i) => {
      const result = this.hintPosition
        ? assessMove(this.hintPosition, move, move.point, this.hintPosition.to_play) : null;
      this.marker(move.point, {
        label: HINT_LETTERS[i], kind: result?.grade === "preferred" ? "first" : "hint",
        amount: hintWeight(result), shared: move.point === played && this.played?.color === this.hintPosition?.to_play,
      });
    });
    if (played != null && !hints.some(h => h.point === played)) {
      this.marker(played, { label: t("played.mark"), kind: "played" });
    }
  }

  private isEstimatedDead(point: number): boolean {
    if (!this.territory || this.mode === "scoring") return false;
    const owner = this.territory[point];
    return (this.board[point] === BLACK && owner < -DEAD_THRESHOLD)
      || (this.board[point] === WHITE && owner > DEAD_THRESHOLD);
  }

  private drawTerritory(marks: Map<number, string>): void {
    const { ctx } = this;
    const N = this.sizeN;
    const t = this.territory!;
    const hints = this.hints?.slice(0, MAX_HINTS);
    ctx.save();
    for (let p = 0; p < N * N; p++) {
      const v = t[p] ?? 0;
      const occupied = this.board[p] !== 0;
      if (occupied) {
        if (!this.isEstimatedDead(p) || this.anims.has(p)) continue;
      } else if (Math.abs(v) < 0.12 || this.played?.point === p || hints?.some(h => h.point === p)) continue;
      const x = this.gx((p % N) + 1);
      const y = this.gx(Math.floor(p / N) + 1);
      // 死子上的方块用对方颜色，略小且更实，让棋子本身的颜色和轮廓仍然可辨。
      const numbered = marks.has(p);
      const side = this.cell * (numbered ? 0.24 : occupied ? 0.34 : 0.44);
      const offset = (numbered ? this.cell * 0.30 : 0) - side / 2;
      ctx.fillStyle = v > 0 ? "#000" : "#fff";
      ctx.globalAlpha = occupied
        ? Math.min(1, 0.55 + Math.abs(v) * 0.45)
        : Math.min(0.85, Math.abs(v) * 0.9);
      ctx.fillRect(x + offset, y + offset, side, side);
    }
    ctx.restore();
  }

  private drawHover(): void {
    if (this.hover == null || !this.canPlayAt(this.hover)) return;
    const { ctx } = this;
    const N = this.sizeN;
    const x = this.gx((this.hover % N) + 1);
    const y = this.gx(Math.floor(this.hover / N) + 1);
    const hinted = this.hover === this.played?.point
      || this.hints?.slice(0, MAX_HINTS).some((hint) => hint.point === this.hover);
    if (!hinted) this.drawStone(x, y, this.toPlay, 0.45);
    paintFocus(ctx, x, y, this.cell);
  }
}
