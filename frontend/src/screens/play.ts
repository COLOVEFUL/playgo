/** 对局页：棋盘 + 计时 + 操作 + AI推荐/形势判断 + 点目/结果流程。 */

import { api, command, ApiError } from "../api";
import { paintBowl } from "../board-art";
import { kit } from "../kit";
import { icon } from "../icons";
import { hasReviewSource } from "./review";
import { acceptPoint, curvePoints, scoreParts, trimTrend, type TrendPoint } from "../analysis-view";
import { streamPositionHints } from "../hint-history";
import { HintPanel } from "../hint-panel";
import { GoBoard } from "../board";
import { sfx } from "../audio";
import { errPayloadText, errText, t } from "../i18n";
import { difficultyDetails, difficultyLabel, difficultySummary } from "../difficulty";
import type { GameState, PositionHints, SessionInfo, TerritoryData, WsEvent } from "../types";
import { gameClocks, restoreTrial, restoringTrial, session, setSession, suspendGame, trialInfo } from "../session";
import { beforeLastStone, coordName, fmtClock } from "../domain/format";
import { closeDialog, showDialog, toast } from "../ui/dialog";
import { engineStatus, showScreen } from "../app/ports";

const BLACK = 1;

let board: GoBoard;
let panel: HintPanel;
let state: GameState | null = null;
let hintOn = false;
let hintAbort: AbortController | null = null;
let hintKey = "";
let terrOn = false;
let hintMoveCount = -1;
let displayedHint: PositionHints | null = null;
let terrAbort: AbortController | null = null;
let ownership: number[] | null = null; // 当前完整局面的最近归属，开关只影响显示
let els: Record<string, HTMLElement> = {};
let winrateHist: TrendPoint[] = [];


function drawBowls() {
  const black = document.getElementById("bowl-b") as HTMLCanvasElement | null;
  const white = document.getElementById("bowl-w") as HTMLCanvasElement | null;
  if (black && white) { paintBowl(black, kit, 1); paintBowl(white, kit, 2); }
}
window.addEventListener("playgo-kit", drawBowls);

export function initPlay(): void {
  board?.dispose();
  panel?.dispose();
  const root = document.getElementById("screen-play")!;
  root.innerHTML = `
  <main class="play-main">
    <aside class="panel left">
      <div class="player-card" id="pc-b">
        <canvas width="420" height="420" id="bowl-b" class="bowl" aria-hidden="true"></canvas>
        <div class="row"><span class="stone-ico b"></span>
          <div><div class="p-name" id="name-b">${t("play.default_black")}</div><div class="p-tag" id="tag-b"></div></div></div>
        <div class="turn-label"></div>
        <div class="meta"><span class="cap-num">${t("play.captures")} <b id="cap-b">0</b></span><span class="byo-chip" id="byo-b" style="display:none"></span></div>
        <div class="clock" id="clock-b">30:00</div>
      </div>
      <div class="rules-note" id="rules-note"></div>
      <div class="strength-note" id="strength-info"></div>
    </aside>
    <section class="board-wrap"><div class="board-frame"><canvas id="play-canvas"></canvas></div></section>
    <aside class="panel right play-side">
      <div class="player-card" id="pc-w">
        <canvas width="420" height="420" id="bowl-w" class="bowl" aria-hidden="true"></canvas>
        <div class="row"><span class="stone-ico w"></span>
          <div><div class="p-name" id="name-w">${t("play.default_white")}</div><div class="p-tag" id="tag-w"></div></div></div>
        <div class="turn-label"></div>
        <div class="meta"><span class="cap-num">${t("play.captures")} <b id="cap-w">0</b></span><span class="byo-chip" id="byo-w" style="display:none"></span></div>
        <div class="clock" id="clock-w">30:00</div>
      </div>
    <div id="play-history">
      <div class="sec move-history">
        <h3>${t("play.recent")}</h3>
        <div class="movelist" id="movelist"></div>
      </div>
      <div class="sec" id="trend-panel">
        <h3>${t("play.trend")}</h3>
        <div class="own-canvas-wrap"><canvas id="wr-cv" width="536" height="192"></canvas></div>
        <div class="wr-now"><span>${t("stone.black")} <b id="wr-b">—</b></span><span id="wr-lead"></span><span>${t("stone.white")} <b id="wr-w">—</b></span></div>
        <div class="wr-bar" hidden><i id="wr-fill"></i></div>
        <small class="trend-source" id="wr-source"></small>
      </div>
    </div>
    <section id="score-panel" hidden aria-live="polite"></section>
    </aside>
  </main>
  <footer class="controls">
    <button class="btn" id="btn-undo">${icon("undo")}${t("play.undo")}<span class="kbd">Ctrl+Z</span></button>
    <button class="btn" id="btn-pass">${t("play.pass")}</button>
    <button class="btn" id="btn-score">${t("play.score_btn")}</button>
    <div class="divider"></div>
    <button class="btn toggle" id="btn-hint">${icon("hint")}${t("play.hint_toggle")}</button>
    <button class="btn toggle" id="btn-terr">${icon("territory")}${t("play.terr_toggle")}</button>
    <div class="divider"></div>
    <button class="btn" id="btn-previous-trial" hidden>${icon("swap")}${t("trial.previous")}</button>
    <button class="btn" id="btn-review" style="display:none">${t("rv.return")}</button>
    <button class="btn pause-game" id="btn-suspend" hidden>${icon("pause")}${t("save.away")}</button>
    <button class="btn" id="btn-menu">${icon("home")}${t("play.menu")}</button>
    <button class="btn danger" id="btn-resign">${t("play.resign")}</button>
  </footer>`;

  drawBowls();
  board = new GoBoard(document.getElementById("play-canvas") as HTMLCanvasElement, {
    onHover: point => panel.hover(point),
    onPlay: async (p) => {
      if (!isHumanTurn()) return;
      try {
        await command("/api/game/move", { point: p, revision: requireRevision() });
      } catch (e) {
        toast(errText(e), true);
      }
    },
    onToggleDead: async (p) => {
      if (!state?.score_preview || state.status !== "scoring") return;
      const previous = state;
      const cur = new Set(state.dead_stones);
      if (cur.has(p)) cur.delete(p);
      else cur.add(p);
      try {
        const r = await command(
          "/api/game/dead-stones",
          { points: [...cur], revision: requireRevision() },
        );
        if (state !== previous) return; // 新 WS 快照已接管画面
        state.dead_stones = [...cur];
        state.score_preview = r.score_preview;
        board.setDeadStones(cur);
        renderScoring(state);
      } catch (e) {
        toast(errText(e), true);
      }
    },
  });

  panel = new HintPanel(root, board, () => ({ game_id: state!.id, position_id: state!.position_id }));
  const $ = (id: string) => document.getElementById(id)! as HTMLElement;
  $("wr-cv").addEventListener("pointermove", event => {
    const canvas = event.currentTarget as HTMLCanvasElement;
    const x = (event.offsetX / canvas.getBoundingClientRect().width * canvas.width - 20) / (canvas.width - 40);
    const n = Math.round(x * (state?.moves.length ?? 0));
    const point = winrateHist.find(p => p.n === n);
    canvas.title = point ? t("trend.at", { n, rate: (point.wr * 100).toFixed(1) }) : "";
  });
  els = {
    "pc-b": $("pc-b"), "pc-w": $("pc-w"),
    "name-b": $("name-b"), "name-w": $("name-w"),
    "tag-b": $("tag-b"), "tag-w": $("tag-w"),
    "cap-b": $("cap-b"), "cap-w": $("cap-w"),
    "byo-b": $("byo-b"), "byo-w": $("byo-w"),
    "clock-b": $("clock-b"), "clock-w": $("clock-w"),
    rules: $("rules-note"), movelist: $("movelist"),
    wrB: $("wr-b"), wrW: $("wr-w"), wrLead: $("wr-lead"), wrFill: $("wr-fill"),
    chip: document.getElementById("top-chip")!,
  };

  $("btn-undo").addEventListener("click", doUndo);
  $("btn-pass").addEventListener("click", doPass);
  $("btn-score").addEventListener("click", doScore);
  $("btn-resign").addEventListener("click", doResign);
  $("btn-review").addEventListener("click", returnToReview);
  $("btn-suspend").onclick = () => void suspendGame($("btn-suspend") as HTMLButtonElement);
  $("btn-menu").addEventListener("click", () => showScreen("menu"));
  const btnHint = $("btn-hint");
  const btnTerr = $("btn-terr");
  btnHint.classList.toggle("on", hintOn);
  btnHint.setAttribute("aria-pressed", String(hintOn));
  btnTerr.classList.toggle("on", terrOn);
  btnTerr.setAttribute("aria-pressed", String(terrOn));
  btnHint.addEventListener("click", () => {
    hintOn = !hintOn;
    btnHint.classList.toggle("on", hintOn);
    btnHint.setAttribute("aria-pressed", String(hintOn));
    if (hintOn) {
      clearHints();
      void fetchHint();
    }
    else clearHints();
    renderTrend();
  });
  btnTerr.addEventListener("click", () => {
    terrOn = !terrOn;
    btnTerr.classList.toggle("on", terrOn);
    btnTerr.setAttribute("aria-pressed", String(terrOn));
    if (terrOn) void fetchTerritory();
    else clearTerritory();
    renderTrend();
  });
}

// document 级监听只挂一次（initPlay 可重复调用于语言切换重建）
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (!document.getElementById("screen-play")?.classList.contains("active")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    void doUndo();
  }
});

export function currentGame(): GameState | null {
  return state;
}

/** 从主菜单的 REST 快照补齐尚未收到的对局状态，进入对局时再显示弹层。 */
export function syncMenuGame(game: GameState | null, info?: SessionInfo): void {
  setSession(info);
  if (game) applyState(game, true);
  else {
    state = null;
    panel.close();
    clearHints();
    clearTerritory();
    ownership = null;
    winrateHist = [];
    if (document.getElementById("screen-play")!.classList.contains("active")) {
      closeDialog();
      showScreen("menu");
    }
  }
}

export function activatePlay(): void {
  panel.syncRecent();
  if (state) applyState(state, true);
}
export function deactivatePlay(): void {
  panel.close();
  els.chip.style.display = "none";
  hintAbort?.abort();
  hintAbort = null;
  hintKey = "";
  hintMoveCount = -1;
  displayedHint = null;
  clearTerritory();
}

/** 语言切换后按当前状态与语言重渲染（棋盘/曲线/覆盖层全部恢复）。 */
export function reapplyPlay(): void {
  if (state) applyState(state, true);
  if (displayedHint && hintOn && isHumanTurn() && hintKey === positionKey()) {
    panel.update(displayedHint);
    board.setHints(displayedHint, terrOn ? ownership : null);
  }
  renderTrend();
}

// ── 操作 ──
function requireRevision(revision: string | undefined = session?.revision) {
  if (!revision) throw new ApiError("game.stale", {});
  return revision;
}
let undoPending = false;

async function doUndo(): Promise<void> {
  if (undoPending || !state || !canUndo(state)) return;
  const original = state;
  undoPending = true;
  try {
    const r = await command("/api/game/undo", { revision: requireRevision() });
    if (!r.ok) {
      toast(t("play.no_undo"));
      return;
    }
    if (original.takeover && original.last_move === null && r.undid === 1) {
      // 旧服务仍在运行时仅撤一手。每次补退前核对原对局及完整前缀，避免误撤新棋。
      const target = beforeLastStone(original.moves);
      for (let n = original.moves.length - 1; n > target; n--) {
        const { game } = await api<{ game: GameState | null }>("/api/state");
        if (!document.getElementById("screen-play")?.classList.contains("active")
          || !game?.takeover || game.id !== original.id || game.status !== "playing" || game.moves.length !== n
          || game.moves.some((m, i) => m.color !== original.moves[i].color || m.point !== original.moves[i].point)) break;
        const more = await command("/api/game/undo", { revision: requireRevision() });
        if (!more.ok || more.undid !== 1) break;
      }
    }
    // 由 WS 的新局面统一刷新，避免迟到的 HTTP 响应擦掉已经更新的两层标记。
  } catch (e) {
    toast(errText(e), true);
  } finally {
    undoPending = false;
  }
}

async function doPass(): Promise<void> {
  if (!isHumanTurn()) return;
  try {
    await command("/api/game/pass", { revision: requireRevision() });
    toast(t("play.passed"));
  } catch (e) {
    toast(errText(e), true);
  }
}

/** 主动点目：引擎判定死活后，在右栏预览结果。 */
async function doScore(): Promise<void> {
  if (!state || state.status !== "playing") return;
  try {
    toast(t("play.scoring_toast"));
    await command("/api/game/score", { revision: requireRevision() });
  } catch (e) {
    toast(errText(e), true);
  }
}

async function doResign(): Promise<void> {
  if (!state || state.status === "ended") return;
  const revision = session?.revision ?? "";
  const myColor = state.mode === "ai" ? state.human_color : state.to_play;
  const d = showDialog(`
    <h2>${t("play.resign_title")}</h2>
    <div class="body">${t(state.takeover ? "play.resign_body_takeover" : "play.resign_body")}</div>
    <div class="actions"><button class="btn" id="dlg-cancel">${t("play.resign_cancel")}</button>
    <button class="btn primary" id="dlg-yes">${t("play.resign_ok")}</button></div>`);
  d.querySelector("#dlg-cancel")!.addEventListener("click", closeDialog);
  d.querySelector("#dlg-yes")!.addEventListener("click", async () => {
    closeDialog();
    try {
      await command("/api/game/resign", { color: myColor, revision: requireRevision(revision) });
    } catch (e) {
      toast(errText(e), true);
    }
  });
}

// ── AI 推荐 / 形势判断 ──
function canUndo(game: GameState): boolean {
  return game.status === "playing" && game.moves.some(
    m => game.mode !== "ai" || m.color === game.human_color,
  );
}

/** 是否轮到"人"落子（人机模式下 AI 回合不显示推荐） */
function isHumanTurn(): boolean {
  if (!state || state.status !== "playing") return false;
  return state.mode !== "ai" || state.to_play === state.human_color;
}

function clearHints(): void {
  hintAbort?.abort();
  hintAbort = null;
  hintKey = "";
  hintMoveCount = -1;
  displayedHint = null;
  board.setHints(null);
  panel.update(null, hintOn ? t("play.hint_wait") : "");
}

/** 手数相同也可能已悔棋重下或重新接管，按整条着法序列识别请求局面。 */
function positionKey(s = state): string {
  return s ? `${s.id}:${s.to_play}:${s.moves.map((m) => `${m.color},${m.point}`).join(";")}` : "";
}

function returnToReview(): void {
  if (!state?.review_source) return;
  closeDialog();
  const source = state.review_source;
  window.dispatchEvent(new CustomEvent("open-review", { detail: { ...source, version: source.version ?? "" } }));
  showScreen("review");
}

let displayedEngine: string | undefined;

function resetEstimates(): void {
  displayedHint = null;
  hintMoveCount = -1;
  ownership = null;
  winrateHist = [];
  panel.close();
  board.setHints(null, null);
  renderTrend();
}

function acceptEngine(identity?: string | null): void {
  if (!identity || identity === displayedEngine) return;
  if (displayedEngine) resetEstimates();
  displayedEngine = identity;
}

async function fetchHint(): Promise<void> {
  if (!state || !hintOn || !isHumanTurn()
    || !document.getElementById("screen-play")?.classList.contains("active")) return;
  const key = positionKey();
  if (hintAbort && hintKey === key) {
    if (hintMoveCount !== state.moves.length) panel.update(null, t("play.hint_loading"), true);
    return;
  }
  hintAbort?.abort();
  const controller = new AbortController();
  hintAbort = controller;
  hintKey = key;
  renderTrend();
  panel.update(null, t("play.hint_loading"), true);
  try {
    await streamPositionHints(state, state.moves.length, controller.signal, (h) => {
      // 响应到达时局面或轮次已变 → 丢弃
      if (controller.signal.aborted || !hintOn || !state || state.status !== "playing" || key !== positionKey()
        || h.move_count !== state.moves.length || h.to_play !== state.to_play || !isHumanTurn()) return false;
      acceptEngine(h.engine_id);
      if (!updateWinrate(h.winrate_black, h.score_lead_black, h.visits, "hint")) {
        panel.update(null, t("hint.shallow"), h.thinking);
        return false;
      }
      hintMoveCount = h.move_count;
      displayedHint = h;
      panel.update(h);
      if (h.ownership?.length === state.size * state.size) {
        ownership = h.ownership;
      }
      // 同一份分析的推荐和归属一次绘制，避免重复绘制整盘棋子。
      board.setHints(h, terrOn ? ownership : null);
    });
  } catch (e) {
    if (!controller.signal.aborted && hintOn && key === positionKey()
      && state?.status === "playing") {
      if (e instanceof ApiError && e.code === "engine.exited") resetEstimates();
      panel.update(null, t("play.hint_failed"));
      toast(errText(e), true);
    }
  } finally {
    if (hintAbort === controller) {
      hintAbort = null;
      renderTrend();
    }
  }
}

function clearTerritory(): void {
  terrAbort?.abort();
  terrAbort = null;
  board.setTerritory(null);
}

async function fetchTerritory(): Promise<void> {
  if (!terrOn || !state || state.status !== "playing"
    || !document.getElementById("screen-play")?.classList.contains("active")) return;
  if (ownership) {
    board.setTerritory(ownership);
    return;
  }
  if (terrAbort) return;
  const key = positionKey();
  const controller = new AbortController();
  terrAbort = controller;
  renderTrend();
  const current = () => !controller.signal.aborted && terrOn && key === positionKey()
    && state?.status === "playing" && !ownership;
  try {
    const t0 = await api<TerritoryData>("/api/game/territory?position_id="+encodeURIComponent(state.position_id), undefined, controller.signal);
    // 等待期间推荐流可能已经给出更深的分析，不能用迟到的快速查询覆盖它。
    if (!current() || t0.move_count !== state.moves.length) return;
    if (t0.ownership.length !== state.size ** 2) throw new ApiError("review.invalid_result", {});
    acceptEngine(t0.engine_id);
    if (!updateWinrate(t0.winrate_black, t0.score_lead_black, t0.visits ?? 0, "territory")) return;
    ownership = t0.ownership;
    board.setTerritory(ownership);
  } catch (e) {
    if (current()) toast(errText(e), true);
  } finally {
    if (terrAbort === controller) {
      terrAbort = null;
      renderTrend();
    }
  }
}

function updateWinrate(wr: number, lead: number, visits: number, source: TrendPoint["source"]): boolean {
  if (!state || !acceptPoint(winrateHist, { n: state.moves.length, wr, lead, visits, source })) return false;
  renderTrend();
  return true;
}

function renderTrend(): void {
  if (!state || !els.wrFill) return;
  document.getElementById("trend-panel")!.hidden = !winrateHist.length;
  if (winrateHist.length) drawWinrateCurve();
  const latest = winrateHist[winrateHist.length - 1];
  const valid = latest?.n === state.moves.length;
  els.wrFill.parentElement!.hidden = !valid;
  const source = document.getElementById("wr-source")!;
  if (!valid) {
    els.wrB.textContent = els.wrW.textContent = "—";
    els.wrLead.textContent = t(hintAbort || terrAbort ? "trend.busy" : "trend.empty");
    els.wrFill.style.width = "0";
    source.textContent = latest ? t("trend.last", { n: latest.n }) : "";
    return;
  }
  source.textContent = t(latest.source === "hint" ? "trend.hint" : "trend.territory", { n: latest.n })
    + (latest.visits ? ` · ${latest.visits} visits` : "");
  const { lead } = latest;
  const pct = latest.wr * 100;
  els.wrB.textContent = `${pct.toFixed(1)}%`;
  els.wrW.textContent = `${(100 - pct).toFixed(1)}%`;
  els.wrFill.style.width = `${pct}%`;
  els.wrLead.textContent =
    Math.abs(lead) < 1
      ? t("play.balanced")
      : lead > 0
        ? t("play.black_lead", { x: lead.toFixed(1) })
        : t("play.white_lead", { x: (-lead).toFixed(1) });
}

// ── 胜率迷你曲线 ──
function drawWinrateCurve(): void {
  const cv = document.getElementById("wr-cv") as HTMLCanvasElement;
  if (!cv) return;
  const g = cv.getContext("2d")!;
  const W = cv.width, H = cv.height, mid = (H - 22) / 2;
  g.clearRect(0, 0, W, H);
  g.fillStyle = "#c7dfe4";
  g.fillRect(0, 0, W, mid);
  g.fillStyle = "#eff5f6";
  g.fillRect(0, mid, W, mid);
  g.strokeStyle = "#527381";
  g.setLineDash([4, 5]);
  g.lineWidth = 1;
  g.beginPath(); g.moveTo(0, mid); g.lineTo(W, mid); g.stroke();
  g.setLineDash([]);
  const total = state?.moves.length ?? 0;
  const points = curvePoints(winrateHist, total);
  cv.title = "";
  const px = (x: number) => 20 + x * (W - 40);
  const py = (v: number) => H - 34 - v * (H - 46);
  g.strokeStyle = "#006c7a";
  g.lineWidth = 2.4;
  g.lineJoin = "round";
  g.beginPath();
  for (const p of points) {
    if (p.join) g.lineTo(px(p.x), py(p.wr));
    else g.moveTo(px(p.x), py(p.wr));
  }
  g.stroke();
  g.font = "600 22px Consolas,monospace";
  g.textAlign = "center";
  let label = -100;
  for (const p of points) {
    const x = px(p.x);
    g.fillStyle = "#006c7a";
    g.beginPath();
    g.arc(x, py(p.wr), p.n === total ? 5 : 3, 0, Math.PI * 2);
    g.fill();
    if (p.n !== total && x > label + 58 && x < W - 75) {
      g.fillText(String(p.n), Math.max(26, x), H - 6);
      label = x;
    } else if (p.n !== total && x >= W - 75 && label < W - 75) {
      g.fillText(String(p.n), W - 76, py(p.wr) > mid ? 27 : H - 42);
      label = W;
    }
  }
  g.fillStyle = "#405762";
  g.fillText(String(total), total ? W - 26 : 24, H - 6);
}

// ── 状态应用 ──
function applyState(s: GameState, force = false): void {
  const prev = state;
  state = s;
  winrateHist = trimTrend(winrateHist, prev, s);
  if (positionKey(prev) !== positionKey(s) || s.status !== "playing") {
    clearHints();
    ownership = null;
    board.setHints(null);
    clearTerritory();
  }

  renderTrend();

  if (board.size !== s.size) board.setSize(s.size); // 仅尺寸变化时重置

  board.setHistory(s.moves);
  board.mode = s.status === "scoring" ? "scoring" : "play";
  board.clickableColor =
    s.status === "playing" ? (s.mode === "ai" ? s.human_color : s.to_play) : null;
  // 落子动画：对比新手
  if (
    prev &&
    prev.id === s.id &&
    s.moves.length > prev.moves.length &&
    s.moves.length - prev.moves.length === 1 &&
    !force
  ) {
    const m = s.moves[s.moves.length - 1];
    const captured = m.captured.map((p) => ({ point: p, color: m.color === BLACK ? 2 : 1 }));
    board.playMove(s.board, m.point, m.color, captured);
    sfx.stone();
    if (captured.length) setTimeout(() => sfx.capture(), 120);
  } else {
    board.setPosition(s.board, s.last_move, s.to_play);
  }

  board.setDeadStones(s.dead_stones);

  // 左侧卡片
  els["name-b"].textContent = s.names.black;
  els["name-w"].textContent = s.names.white;
  const first = s.moves[0]?.color ?? s.to_play;
  const playerTag = (color: number) => s.mode === "ai" && s.human_color === color
    ? t(first === color ? "play.you_first" : "play.you") : first === color ? t("play.first") : "";
  els["tag-b"].textContent = playerTag(1);
  els["tag-w"].textContent = playerTag(2);
  els["cap-b"].textContent = String(s.captures.black);
  els["cap-w"].textContent = String(s.captures.white);
  updateClocks(s.clocks);
  for (const color of [1,2]) {
    const card = els[color === 1 ? "pc-b" : "pc-w"];
    card.querySelector(".turn-label")!.textContent = s.status === "playing" && color === s.to_play
      ? t("play.turn", { color: t(color === 1 ? "stone.black" : "stone.white"), n: s.moves.length + 1 })
      : s.status === "scoring" ? t("save.scoring") : "";
  }
  const timed = s.status === "playing" && !s.takeover && !s.clocks["1"].unlimited;
  document.getElementById("btn-menu")!.innerHTML = icon("home") + t(timed ? "play.menu_timed" : "play.menu");
  document.getElementById("screen-play")!.classList.toggle("is-scoring", s.status === "scoring");

  // 顶栏角标
  const diff = difficultyLabel(s.difficulty, s.ai_style);
  els.chip.title = s.mode === "ai" ? difficultyDetails(s.difficulty, engineStatus, s.ai_style) : "";
  document.getElementById("strength-info")!.textContent = s.mode === "ai" ? difficultySummary(s.difficulty, engineStatus, s.ai_style) : "";
  const mode =
    s.mode === "ai"
      ? t("play.chip_ai", {
          diff,
          color: t(s.human_color === BLACK ? "common.black_stone" : "common.white_stone"),
        })
      : s.takeover
        ? t("play.chip_takeover")
        : t("play.chip_pvp");
  els.chip.textContent = `${t("board.lines", { n: s.size })} · ${mode}`;
  document.getElementById("btn-review")!.style.display =
    s.review_source && hasReviewSource(s.review_source.file) ? "" : "none";
  document.getElementById("btn-suspend")!.hidden = !session || !!s.takeover || s.status === "ended";
  const previous = s.takeover ? session?.trials?.[1] : undefined;
  const swap = document.getElementById("btn-previous-trial") as HTMLButtonElement;
  swap.hidden = !previous;
  swap.title = previous ? trialInfo(previous) : "";
  swap.onclick = previous ? event => {
    if (event.detail <= 1) void restoreTrial(previous, swap);
  } : null;

  // 手数列表
  const list = els.movelist;
  list.innerHTML = "";
  const LETN = s.size;
  for (let i = 0; i < s.moves.length; i += 2) {
    const row = document.createElement("div");
    row.className = "mv-row";
    row.innerHTML = s.moves.slice(i, i + 2).map((move) => {
      const black = move.color === BLACK;
      const point = move.point == null ? t("play.pass_mark") : coordName(move.point, LETN);
      return `<span><i class="n">${move.n}.</i><b class="${black ? "b" : "w"}">${black ? "●" : "○"} ${point}</b></span>`;
    }).join("");
    list.appendChild(row);
  }
  list.scrollTop = list.scrollHeight;

  // 用时说明
  const tm = s.time;
  els.rules.innerHTML = tm.main
    ? `<b>${t("play.rules_title")}</b><br>${t("play.rules_timed", {
        main: fmtClock(tm.main, false),
        byo: tm.byo,
        periods: tm.periods,
      })}<br>${t("play.rules_komi_move", { komi: s.komi, n: s.moves.length + 1 })}`
    : `<b>${t("play.rules_free")}</b><br>${t("play.rules_komi", {
        komi: s.komi,
      })}<br>${t("play.rules_move", { n: s.moves.length + 1 })}`;

  // 点目阶段在右栏确认结果或继续对弈。
  setBtn("btn-undo", canUndo(s));
  setBtn("btn-pass", isHumanTurn());
  setBtn("btn-score", s.status === "playing");
  setBtn("btn-resign", s.status === "playing");
  setBtn("btn-hint", s.status === "playing");
  setBtn("btn-terr", s.status === "playing");

  // AI 推荐/形势：局面一变立即撤下旧覆盖层（避免标记落在对方新子上），再按需刷新
  if (s.status === "playing") {
    const humanTurn = isHumanTurn();
    if (hintOn) {
      if (!humanTurn || (hintKey && hintKey !== positionKey())
        || (!hintAbort && hintMoveCount !== s.moves.length)) {
        clearHints(); // AI 回合或局面已变：先清掉旧推荐
      }
      if (humanTurn && hintOn && hintMoveCount !== s.moves.length) void fetchHint();
    }
    if (terrOn) void fetchTerritory();
  } else {
    // 点目/终局阶段撤下推荐
    if (hintAbort || hintMoveCount !== -1) clearHints();
  }

  // 返回原复盘后，后台对局不能重新显示试下角标或弹层。
  if (!document.getElementById("screen-play")!.classList.contains("active")) return;
  els.chip.style.display = "";
  renderScoring(s);
  if (!s.result) closeDialog();
  if (s.status === "ended" && s.result) showResultDialog(s);
}

function setBtn(id: string, enabled: boolean): void {
  const b = document.getElementById(id) as HTMLButtonElement | null;
  if (b) b.disabled = !enabled;
}

function updateClocks(clocks: Record<string, { display: number; in_byo: boolean; byo_periods: number; unlimited: boolean }>): void {
  for (const [c, view] of Object.entries(clocks)) {
    const el = els[`clock-${c === "1" ? "b" : "w"}`];
    const byoEl = els[`byo-${c === "1" ? "b" : "w"}`];
    el.textContent = view.unlimited ? "∞" : fmtClock(view.display, view.in_byo);
    el.classList.toggle("warn", view.in_byo && view.display <= 15);
    byoEl.className = "byo-chip";
    if (view.unlimited) {
      byoEl.style.display = "none";
    } else if (view.in_byo) {
      byoEl.style.display = "";
      byoEl.textContent = t("play.byo_n", { n: view.byo_periods });
    } else {
      byoEl.style.display = "none";
    }
  }
  if (state) {
    els["pc-b"].classList.toggle("active", state.to_play === BLACK && state.status === "playing");
    els["pc-w"].classList.toggle("active", state.to_play === 2 && state.status === "playing");
    const think = els["byo-w"];
    if (state.ai_thinking && state.ai_color === 2) {
      think.style.display = "";
      think.className = "byo-chip think";
      think.textContent = t("play.thinking");
    } else if (state.ai_thinking && state.ai_color === BLACK) {
      const tb = els["byo-b"];
      tb.style.display = "";
      tb.className = "byo-chip think";
      tb.textContent = t("play.thinking");
    }
  }
}

function scoreSummary(s: GameState): string {
  const sp = s.score_preview!;
  return sp.winner ? t(sp.margin === 1 ? "play.score_single" : "play.score_margin", {
    who: t(sp.winner === BLACK ? "stone.black" : "stone.white"), margin: scoreParts(sp, s.komi).margin,
  }) : t("play.draw_text");
}

// 点目占用右栏，保持棋盘尺寸与位置不变，让每颗棋子都能点击改判。
function renderScoring(s: GameState): void {
  const d = document.getElementById("score-panel")!;
  const scoring = s.status === "scoring";
  document.getElementById("play-history")!.hidden = scoring;
  d.hidden = !scoring;
  if (!scoring) return;
  const sp = s.score_preview;
  const parts = sp ? scoreParts(sp, s.komi) : {};
  d.innerHTML = `
    <div class="sec">
      <h3>${t("play.score_title")}</h3>
      ${sp ? `<div class="score-line"><span class="stone-ico b"></span>${t("play.black_area", parts)}</div>
        <div class="score-line"><span class="stone-ico w"></span>${t("play.white_area", parts)}</div>
        <strong>${scoreSummary(s)}</strong>
        <p>${t(s.takeover ? "play.score_desc_takeover" : "play.score_desc")}</p>`
        : `<p>${t("play.scoring_wait")}</p>`}
    </div>
    <div class="actions">
      ${sp ? `<button class="btn primary" id="dlg-confirm">${t("play.score_confirm")}</button>` : ""}
      <button class="btn" id="dlg-continue">${t("play.score_resume")}</button>
    </div>`;
  const revision = session?.revision ?? "";
  d.querySelector("#dlg-confirm")?.addEventListener("click", async () => {
    try {
      await command("/api/game/confirm-score", { revision: requireRevision(revision) });
    } catch (e) {
      toast(errText(e), true);
    }
  });
  d.querySelector("#dlg-continue")!.addEventListener("click", doResume);
}

/** 拒绝点目结果：不撤手数，返回对弈继续下。 */
async function doResume(): Promise<void> {
  try {
    await command("/api/game/resume", { revision: requireRevision() });
  } catch (e) {
    toast(errText(e), true);
  }
}

// ── 结果弹层 ──
function showResultDialog(s: GameState): void {
  const r = s.result!;
  const returnSource = s.review_source && hasReviewSource(s.review_source.file);
  const who = r.reason === "score" && s.score_preview ? scoreSummary(s) : r.winner == null ? t("play.draw") : r.winner === BLACK ? t("play.black_win") : t("play.white_win");
  let line: string;
  if (r.reason === "timeout") {
    line = t("play.reason_timeout");
  } else if (r.reason === "resign") {
    const loser = 3 - (r.winner ?? 1); // 认输方
    line = t("play.reason_resign", {
      who: t(loser === BLACK ? "play.default_black" : "play.default_white"),
    });
  } else {
    const sp = s.score_preview;
    line = sp
      ? t("play.score_text", scoreParts(sp, s.komi))
      : t("play.draw_text");
  }
  const d = showDialog(`
    <h2>${t("play.result_title")}</h2>
    <div class="body" style="text-align:center">
      <div style="font-family:var(--kai);font-size:44px;color:var(--gold);margin:8px 0">${who}</div>
      <div>${line}</div>
      <div style="color:var(--ink-dim);font-size:12px;margin-top:10px">${t(s.takeover ? "play.unsaved_note" : session?.error ? "save.failed_end" : "play.saved_note")}</div>
    </div>
    <div class="actions">
      <button class="btn" id="dlg-close">${t("play.stay")}</button>
      <button class="btn" id="dlg-menu2">${t(returnSource ? "rv.return" : "play.back_menu")}</button>
      ${s.saved_file && !s.takeover ? `<button class="btn primary" id="dlg-review">${t("practice.review")}</button>` : ""}
    </div>`);
  d.querySelector("#dlg-review")?.addEventListener("click", () => {
    if (!s.saved_file) return;
    closeDialog();
    window.dispatchEvent(new CustomEvent("open-review", { detail: s.saved_file }));
    showScreen("review");
  });
  d.querySelector("#dlg-close")!.addEventListener("click", closeDialog);
  d.querySelector("#dlg-menu2")!.addEventListener("click", () => {
    if (returnSource) {
      returnToReview();
      return;
    }
    closeDialog();
    showScreen("menu");
  });
}

// ── WS 事件入口（由 main 转发） ──
export function onGameEvent(ev: WsEvent): void {
  switch (ev.type) {
    case "engine":
    case "engine_restarted":
      if (ev.type === "engine_restarted") {
        displayedEngine = ev.engine.engine?.engine_id;
        ownership = null;
        clearHints();
        clearTerritory();
        winrateHist = [];
        renderTrend();
      }
      // TensorRT 初始化可能超过首报时限。就绪后只补发当前局面仍需要的请求。
      if (ev.engine.available && state?.status === "playing") {
        if (hintOn && !hintAbort && hintMoveCount < 0) void fetchHint();
        if (terrOn && !terrAbort && !ownership) void fetchTerritory();
      }
      if (state?.mode === "ai") {
        els.chip.title = difficultyDetails(state.difficulty, ev.engine, state.ai_style);
        document.getElementById("strength-info")!.textContent = difficultySummary(state.difficulty, ev.engine, state.ai_style);
      }
      break;
    case "state":
      if (!ev.game) {
        syncMenuGame(null, ev.session);
        break;
      }
      if (state && state.id !== ev.game.id && restoringTrial !== ev.game.id
        && document.getElementById("screen-play")!.classList.contains("active")) {
        closeDialog();
        showScreen("menu");
      }
      setSession(ev.session);
      applyState(ev.game);
      break;
    case "clocks":
      if (state && (!ev.revision || ev.revision === session?.revision)) {
        state.clocks = ev.clocks;
        state.to_play = ev.to_play;
        updateClocks(ev.clocks);
        const guard = document.getElementById("session-guard");
        const clock = document.getElementById("guard-clock");
        if (clock && guard?.dataset.revision === ev.revision) clock.textContent = gameClocks(state);
      }
      break;
    case "saved":
      toast(t("play.saved_toast", { path: ev.path }));
      break;
    case "error":
      toast(errPayloadText(ev.error), true);
      break;
    default:
      break;
  }
}
