/** 拟真围棋棋盘 Canvas 组件。

纯色木底、质感棋子（渐变+高光+投影）、落子/提子动画、
悬停幽灵子、AI 推荐标记、形势热力图、死子标记、复盘导航。
*/

import type { HintMove, HintPosition, PlayedMove, VariationMove } from "./types";
import { changeTitle, gradeTitle, HINT_COLORS, HINT_LETTERS, hintBackground, MAX_HINTS, playedTitle } from "./hint-style";
import { assessMove } from "./move-grade";
import { t } from "./i18n";

const BLACK = 1;
const WHITE = 2;
const DEAD_THRESHOLD = 0.25; // 与后端 AppState.auto_scoring 的死子判定一致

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
  private observer: ResizeObserver;
  private cssSize = 0;
  private dpr = 1;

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
    this.observer = new ResizeObserver(() => this.layout());
    this.observer.observe(canvas.parentElement ?? canvas);
    this.layout();
  }

  dispose(): void {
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
    });
    this.canvas.addEventListener("mouseleave", () => {
      this.hover = null;
      this.updateHintTitle();
      this.cb.onHover?.(null);
      this.render();
    });
    this.canvas.addEventListener("click", (e) => {
      if (this.preview) return;
      const p = this.pointAt(e);
      if (p == null) return;
      if (this.mode === "scoring") {
        if (this.board[p] !== 0) this.cb.onToggleDead?.(p);
      } else if (this.canPlayAt(p)) {
        this.cb.onPlay?.(p);
      }
    });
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
    if (this.raf) return;
    const loop = () => {
      const now = performance.now();
      let active = false;
      for (const [p, a] of this.anims) {
        if (now - a.t0 > a.dur + 60) this.anims.delete(p);
        else active = true;
      }
      this.render();
      this.raf = active ? requestAnimationFrame(loop) : 0;
    };
    this.raf = requestAnimationFrame(loop);
  }

  render(): void {
    const { ctx } = this;
    const S = this.cssSize;
    if (!S) return;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, S, S);
    this.drawWood();
    this.drawGrid();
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
    if ((this.hints || this.played) && this.mode !== "scoring") this.drawHints();
    this.drawHover();
  }

  private drawWood(): void {
    // 纯净木色底：无纹理噪点，仅轻微上下明暗模拟受光
    const { ctx } = this;
    const S = this.cssSize;
    const grad = ctx.createLinearGradient(0, 0, 0, S);
    grad.addColorStop(0, "#e2b46b");
    grad.addColorStop(0.5, "#dcae5f");
    grad.addColorStop(1, "#d6a756");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, S, S);
  }

  private drawGrid(): void {
    const { ctx } = this;
    const N = this.sizeN;
    ctx.lineCap = "round";
    for (let pass = 0; pass < 2; pass++) {
      ctx.strokeStyle = pass === 0 ? "rgba(255,238,190,.35)" : "rgba(92,60,22,.85)";
      ctx.lineWidth = (pass === 0 ? 1.6 : 1.15) * Math.min(1.4, Math.max(1, this.cell / 40));
      ctx.beginPath();
      const offset = pass === 0 ? 0.8 : 0;
      const start = this.gx(1) + offset;
      const end = this.gx(N) + offset;
      for (let i = 1; i <= N; i++) {
        const pos = this.gx(i) + offset;
        ctx.moveTo(pos, start);
        ctx.lineTo(pos, end);
        ctx.moveTo(start, pos);
        ctx.lineTo(end, pos);
      }
      ctx.stroke();
    }
    // 9、13 路标四角和天元，19 路另标四边的星位。这里的行列从 1 开始。
    ctx.fillStyle = "rgba(80,50,18,.92)";
    if (N === 9 || N === 13 || N === 19) {
      const low = N === 9 ? 3 : 4;
      const mid = (N + 1) / 2;
      const high = N + 1 - low;
      const lines = N === 19 ? [low, mid, high] : [low, high];
      const star = (x: number, y: number) => {
        ctx.beginPath();
        ctx.arc(this.gx(x), this.gx(y), Math.min(6, Math.max(2.5, this.cell * 0.085)), 0, 7);
        ctx.fill();
      };
      for (const x of lines) for (const y of lines) star(x, y);
      if (N !== 19) star(mid, mid);
    }
    // 坐标
    const fs = Math.min(17, Math.max(9, this.cell * 0.3));
    ctx.font = `${fs}px Georgia,serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(70,44,16,.62)";
    const LET = "ABCDEFGHJKLMNOPQRST";
    const off = Math.min(this.margin * 0.72, this.margin - fs * 0.65);
    for (let i = 1; i <= N; i++) {
      ctx.fillText(LET[i - 1], this.gx(i), this.margin - off);
      ctx.fillText(LET[i - 1], this.gx(i), this.cssSize - this.margin + off);
      ctx.fillText(String(N + 1 - i), this.margin - off, this.gx(i));
      ctx.fillText(String(N + 1 - i), this.cssSize - this.margin + off, this.gx(i));
    }
  }

  private drawStone(x: number, y: number, color: number, alpha = 1, scale = 1): void {
    const { ctx } = this;
    const r = this.cell * 0.465 * scale;
    ctx.save();
    ctx.globalAlpha = alpha;
    const sh = ctx.createRadialGradient(x + r * 0.15, y + r * 0.42, r * 0.1, x + r * 0.15, y + r * 0.42, r * 1.35);
    sh.addColorStop(0, "rgba(30,15,3,.42)");
    sh.addColorStop(0.62, "rgba(30,15,3,.20)");
    sh.addColorStop(1, "rgba(30,15,3,0)");
    ctx.fillStyle = sh;
    ctx.beginPath();
    ctx.arc(x + r * 0.15, y + r * 0.42, r * 1.35, 0, 7);
    ctx.fill();
    let g: CanvasGradient;
    if (color === BLACK) {
      g = ctx.createRadialGradient(x - r * 0.34, y - r * 0.4, r * 0.08, x, y, r * 1.02);
      g.addColorStop(0, "#65656d");
      g.addColorStop(0.32, "#2c2c31");
      g.addColorStop(0.78, "#151518");
      g.addColorStop(1, "#050506");
    } else {
      g = ctx.createRadialGradient(x - r * 0.34, y - r * 0.4, r * 0.08, x, y, r * 1.02);
      g.addColorStop(0, "#ffffff");
      g.addColorStop(0.5, "#f7f3e9");
      g.addColorStop(0.86, "#e7e1d1");
      g.addColorStop(1, "#cfc8b4");
    }
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 7);
    ctx.fill();
    const hl = ctx.createRadialGradient(x - r * 0.36, y - r * 0.44, 0, x - r * 0.36, y - r * 0.44, r * 0.55);
    hl.addColorStop(0, color === BLACK ? "rgba(255,255,255,.30)" : "rgba(255,255,255,.85)");
    hl.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = hl;
    ctx.beginPath();
    ctx.arc(x - r * 0.3, y - r * 0.34, r * 0.5, 0, 7);
    ctx.fill();
    if (color === WHITE) {
      ctx.strokeStyle = "rgba(150,155,170,.35)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(x, y, Math.max(0, r - 0.5), Math.PI * 0.15, Math.PI * 0.85);
      ctx.stroke();
    }
    ctx.restore();
  }

  private drawStones(): void {
    const now = performance.now();
    const N = this.sizeN;
    const stones = this.preview?.grid ?? this.board;
    for (let p = 0; p < N * N; p++) {
      const c = stones[p];
      if (c === 0) continue;
      const x = this.gx((p % N) + 1);
      const y = this.gx(Math.floor(p / N) + 1);
      const a = this.preview ? null : this.anims.get(p);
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

  private drawHints(): void {
    const { ctx } = this;
    const N = this.sizeN;
    const hints = this.hints?.slice(0, MAX_HINTS) ?? [];
    const radius = this.cell * 0.46;
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const played = this.played?.point;
    const drawMarker = (point: number, label: string, hint?: HintMove) => {
      const x = this.gx((point % N) + 1);
      const y = this.gx(Math.floor(point / N) + 1);
      const result = hint && this.hintPosition
        ? assessMove(this.hintPosition, hint, point, this.hintPosition.to_play) : null;
      const preferred = result?.grade === "preferred";
      const shared = hint && point === played && this.played?.color === this.hintPosition?.to_play;
      const inset = Math.max(2.2, Math.min(3, this.cell * 0.07));
      ctx.fillStyle = hint ? hintBackground(result) : "rgba(20,85,63,.55)";
      ctx.strokeStyle = preferred ? HINT_COLORS.preferred : hint ? HINT_COLORS.border : "rgba(185,215,197,.55)";
      ctx.lineWidth = preferred ? Math.min(2.2, this.cell * 0.1) : hint ? 1.2 : 1;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      if (preferred) {
        // 双环均在选点内，紧邻候选不重叠，也不会随胜率变化跳到其他点。
        ctx.lineWidth = 0.9;
        ctx.beginPath();
        ctx.arc(x, y, Math.max(0, radius - inset), 0, Math.PI * 2);
        ctx.stroke();
      }

      if (point === this.emphasized) {
        ctx.strokeStyle = "#fff9de";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(x, y, this.cell * 0.51, 0, Math.PI * 2);
        ctx.stroke();
      }
      const fontSize = Math.min(28, Math.max(9, this.cell * (hint ? 0.5 : 0.45)));
      const baseline = y + 0.5 - (shared ? this.cell * 0.04 : 0);
      ctx.font = `${hint ? "bold" : "500"} ${fontSize}px Arial,"Microsoft YaHei",sans-serif`;
      ctx.strokeStyle = HINT_COLORS.background;
      ctx.lineWidth = hint ? 2 : 1.2;
      ctx.lineJoin = "round";
      ctx.strokeText(label, x, baseline);
      ctx.fillStyle = HINT_COLORS.foreground;
      ctx.fillText(label, x, baseline);
      // 重合时保留原候选色阶、字母和首选金环，仅在字母下方加一个小点。
      if (shared) {
        ctx.beginPath();
        ctx.arc(x, y + this.cell * 0.27, Math.min(2, this.cell * 0.045), 0, Math.PI * 2);
        ctx.fill();
      }
    };
    hints.forEach((hint, index) => drawMarker(hint.point, HINT_LETTERS[index], hint));
    if (played != null && !hints.some(h => h.point === played)) {
      drawMarker(played, t("played.mark"));
    }
    ctx.restore();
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
    // 首选的金环保持可见；悬停轮廓使用绿色，避免被误认成首选。
    ctx.strokeStyle = hinted ? HINT_COLORS.border : "rgba(228,192,84,.8)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(x, y, this.cell * 0.5, 0, 7);
    ctx.stroke();
  }
}
