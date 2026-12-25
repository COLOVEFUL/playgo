import { versionHeaders } from "../build";
/** 复盘页：棋谱回放 + 胜率曲线 + AI 逐手分析 + 形势回看 + AI 推荐/接管试下。 */

import { replay, ReplayProjection } from "../domain/replay";
import { mergeReview, publishedAnalysis } from "../features/review/state";
import { api, command, ApiError, onWs } from "../api";
import { carryReviewHints, preferReviewBasis, streamPositionHints } from "../hint-history";
import { reviewQuickHint } from "../review-quick";
import { HintPanel } from "../hint-panel";
import { lossText, rateText, winrateChange } from "../hint-style";
import { assessMove, topPick } from "../move-grade";
import { curvePoints } from "../analysis-view";
import { GoBoard } from "../board";
import { paintBowl } from "../board-art";
import { kit } from "../kit";
import { Practice } from "../practice";
import { mountSidebar } from "../features/review/sidebar";
import { taskView, type Sidebar } from "../features/review/sidebar-view";
import { icon } from "../icons";
import { errPayloadText, errText, t } from "../i18n";
import type { BodyOf, HintPosition, PlayedMove, PositionHints, RecordDetail, ReviewAnalysis, ReviewQuickHint, ReviewSnapshot, ReviewControlReply, ReviewEvent, WsEvent } from "../types";
import { beforeLastStone, coordName } from "../domain/format";
import { escapeHtml, toast } from "../ui/dialog";
import { showScreen } from "../app/ports";
import { acceptGame, protect } from "../session";
import { bindRecordImport } from "../record-import";

const BLACK = 1;

let board: GoBoard;
const projection = new ReplayProjection();
let lastGrid: Int8Array | null = null;
let practice: Practice;
let sidebar: Sidebar;
let panel: HintPanel;
let detail: RecordDetail | null = null;
let curIdx = 0; // 第 0 手为原谱的起始局面，可能已有摆子
let analysis: ReviewAnalysis | null = null;
let terrToggle = false;
let activeTab = "live";
window.addEventListener("playgo-kit", () => drawBowl());

function drawBowl(): void {
  const bowl = document.getElementById("rv-bowl") as HTMLCanvasElement | null;
  if (!bowl || !detail) return;
  const side = curIdx ? 3 - detail.moves[curIdx - 1].color : detail.initial_player;
  paintBowl(bowl, kit, side ?? BLACK);
}
let liveOwnership: number[] | null = null; // 整谱还没算到当前手时，使用实时推荐的归属
let hintToggle = false;
let hintData: PositionHints | null = null; // 当前局面（= curIdx）的复盘推荐
let postMove: ReviewQuickHint | "failed" | null = null;
let quickStale = false;
// 订阅归属于这次打开的棋谱及手数。独立于首报是否到达和当前 DOM。
let activeHint: { source: RecordDetail; moves: number; controller: AbortController } | null = null;

function hasSubscription(): boolean {
  return !!activeHint && activeHint.source === detail && activeHint.moves === curIdx &&
    !activeHint.controller.signal.aborted;
}

function cancelSubscription(): void {
  activeHint?.controller.abort();
  activeHint = null;
}

let loadRequest = 0;
let saveCursorTimer: ReturnType<typeof setTimeout> | undefined;
let pendingCursor: { file: string; record_version: string; moves: number } | null = null;

function flushCursor(): void {
  clearTimeout(saveCursorTimer);
  if (!pendingCursor) return;
  const cursor = pendingCursor;
  pendingCursor = null;
  // 离开页面时仍允许当前手数写回本机索引。旧服务缺字段时仅使用原有标签页记忆。
  void fetch("/api/records/cursor", {
    method: "POST", keepalive: true, headers: { ...versionHeaders, "Content-Type": "application/json" },
    body: JSON.stringify(cursor),
  }).then(r => { if (!r.ok) toast(t("err.cursor_failed"), true); }).catch(() => toast(t("err.cursor_failed"), true));
}
window.addEventListener("pagehide", flushCursor);
let loading = false;
let takeoverPending = false;
let hintStatus: "loading" | "error" | null = null;
let reviewRunning = false;
let queueState: ReviewSnapshot["status"] = "done";
let eta: number | null = null;
let controlSerial = 0;
let pendingControl: { request: number; action: string; force: boolean; serial: number } | null = null;
let activeJob: ReviewSnapshot | null = null;
let syncSerial = 0;
let reviewProgress: { done: number; total: number; visits: number } | null = null;
let reviewFailed = false;
let curveResize: ResizeObserver | null = null;

type ReviewCursor = Pick<RecordDetail, "file" | "black" | "white"> & { size?: number; moves: number; total: number; version?: string };
const CURSOR_KEY = "playgo.review";
const missingFiles = new Set<string>();

export function hasReviewSource(file: string): boolean {
  return !missingFiles.has(file);
}

/** 当前标签页的复盘进度独立于试下的接管位置，刷新后也能从菜单继续。 */
export function currentReview(): ReviewCursor | null {
  if (detail) {
    const { file, black, white, size, moves } = detail;
    return { file, black, white, size, moves: curIdx, total: moves.length, version: detail.record_version ?? "" };
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem(CURSOR_KEY) ?? "null") as ReviewCursor | null;
    if (saved && typeof saved.file === "string" && typeof saved.black === "string"
      && typeof saved.white === "string" && Number.isInteger(saved.moves)
      && Number.isInteger(saved.total) && saved.moves >= 0 && saved.moves <= saved.total) {
      return saved.version ? saved : { ...saved, moves: 0, version: "" };
    }
  } catch { /* 存储不可用时仍可在当前页面往返 */ }
  return null;
}

export function initReview(): void {
  lastGrid = null;
  const filter = practice?.currentFilter();
  practice?.close();
  sidebar?.dispose();
  board?.dispose();
  panel?.dispose();
  const root = document.getElementById("screen-review")!;
  root.innerHTML = `
  <main class="play-main">
    <aside class="panel review-pane review-live">
      <div class="review-players">
        <span class="stone-ico b"></span><span class="p-name" id="rv-black"></span>
        <span class="stone-ico w"></span><span class="p-name" id="rv-white"></span>
      </div>
      <div class="review-context">
        <strong id="rv-turn"></strong>
        <button class="btn" id="rv-import" aria-label="${t("rec.import")}" data-record-import title="${t("rec.import_tip")}">${icon("import")}<span>${t("rec.import")}</span></button>
        <input id="rv-import-file" type="file" hidden>
      </div>
      <div id="rv-quick-notice" role="status" hidden>${t("hint.previous_stale")}</div>
      <div class="review-quiet">
        <canvas class="bowl" id="rv-bowl" width="420" height="420" aria-hidden="true"></canvas>
        <button class="btn" id="rv-open">${icon("hint")}${t("review.open")}</button>
      </div>
      <div class="rules-note" id="rv-meta"></div>
    </aside>
    <section class="board-wrap"><div class="board-frame"><canvas id="rv-canvas"></canvas></div></section>
    <aside class="panel review-pane review-side">
      <section class="sec review-move-sec"><div id="rv-moveinfo">—</div></section>
      <div class="analysis-tools" id="rv-task"></div>
      <section class="sec review-curve-sec">
        <div class="curve-heading"><h3>${t("rv.curve_title")}</h3><span id="rv-curve-hint">${t("rv.curve_tip")}</span></div>
        <div class="own-canvas-wrap"><canvas id="rv-curve" width="536" height="300"></canvas></div>
        <div class="curve-axis"><span>0</span><span id="rv-curve-position"></span><span id="rv-curve-total">0</span></div>
      </section>
      <section class="sec key-picks" id="rv-keys" hidden></section>
    </aside>
  </main>
  <footer class="review-bar">
    <button class="nav-btn" id="rv-home" title="${t("rv.first")}">${icon("first")}</button>
    <button class="nav-btn" id="rv-prev" title="${t("rv.prev")} · ${t("rv.undo_tip")}">${icon("back")}</button>
    <div class="move-label" id="rv-label">0 / 0</div>
    <button class="nav-btn" id="rv-next" title="${t("rv.next")}">${icon("next")}</button>
    <button class="nav-btn" id="rv-end" title="${t("rv.last")}">${icon("last")}</button>
    <button class="btn primary" id="rv-quick" hidden></button>
    <input type="range" class="move-slider" id="rv-slider" aria-label="${t("play.moves")}" min="0" max="0" value="0">
    <div class="divider"></div>
    <button class="btn toggle" id="rv-terr">${icon("territory")}${t("rv.terr")}</button>
    <button class="btn toggle" id="rv-hint">${icon("hint")}${t("play.hint_toggle")}</button>
    <div class="divider"></div>
    <button class="btn" id="rv-takeover">${t("rv.takeover")}</button>
    <button class="btn" id="rv-back">${t("rv.menu")}</button>
  </footer>
  <nav class="rv-tabs" aria-label="${t("review.actions")}">
    <button data-tab="live">${t("review.moves")}</button>
    <button data-tab="keys">${t("review.keys")}</button>
    <button data-tab="chart">${t("review.graph")}</button>
  </nav>`;

  board = new GoBoard(document.getElementById("rv-canvas") as HTMLCanvasElement, {
    onHover: point => panel.hover(point),
    onPlay: (point) => void doTakeover(point),
  });
  panel = new HintPanel(root, board, () => ({ file: detail!.file, record_version: detail!.record_version }), renderMoveInfo);
  board.mode = "review";
  board.clickableColor = null;

  const $ = (id: string) => document.getElementById(id)!;
  sidebar = mountSidebar($("rv-task"), $("rv-keys"), action => {
    if (action === "rv-analyze") void startAnalysis(true);
    else if (action === "rv-pause") void startAnalysis(false, queueState === "paused" ? "resume" : "pause");
    else {
      if (reviewRunning && queueState !== "paused") void startAnalysis(false, "current");
      if (!hintToggle) hintBtn.click();
      else syncHints();
    }
  });
  practice = new Practice($("rv-keys"), sidebar, replay, goto, () => panel.close(), filter);
  const chooseTab = (tab: string) => {
    activeTab = tab;
    root.dataset.tab = tab;
    for (const button of root.querySelectorAll<HTMLButtonElement>("[data-tab]")) {
      button.setAttribute("aria-pressed", String(button.dataset.tab === tab));
    }
    root.scrollTop = 0;
  };
  root.querySelectorAll<HTMLButtonElement>("[data-tab]").forEach(button => {
    button.onclick = () => chooseTab(button.dataset.tab!);
  });
  chooseTab(activeTab);
  bindRecordImport($("rv-import") as HTMLButtonElement, $("rv-import-file") as HTMLInputElement);
  $("rv-home").addEventListener("click", () => goto(0));
  $("rv-prev").addEventListener("click", () => goto(curIdx - 1));
  $("rv-next").addEventListener("click", () => goto(curIdx + 1));
  $("rv-end").addEventListener("click", () => goto(detail?.moves.length ?? 0));
  $("rv-slider").addEventListener("input", (e) => goto(Number((e.target as HTMLInputElement).value)));
  $("rv-back").addEventListener("click", () => showScreen("menu"));
  const terrBtn = $("rv-terr");
  terrBtn.classList.toggle("on", terrToggle);
  terrBtn.setAttribute("aria-pressed", String(terrToggle));
  terrBtn.addEventListener("click", () => {
    terrToggle = !terrToggle;
    terrBtn.classList.toggle("on", terrToggle);
    terrBtn.setAttribute("aria-pressed", String(terrToggle));
    render();
  });
  root.classList.toggle("with-hints", hintToggle);
  const hintBtn = $("rv-hint");
  $("rv-open").onclick = () => hintBtn.click();
  hintBtn.classList.toggle("on", hintToggle);
  hintBtn.setAttribute("aria-pressed", String(hintToggle));
  hintBtn.addEventListener("click", () => {
    hintToggle = !hintToggle;
    root.classList.toggle("with-hints", hintToggle);
    chooseTab("live");
    hintBtn.classList.toggle("on", hintToggle);
    hintBtn.setAttribute("aria-pressed", String(hintToggle));
    if (hintToggle) void fetchHint();
    else {
      cancelSubscription();
      hintData = null;
      hintStatus = null;
      board.setHints(null);
      render();
    }
  });
  $("rv-takeover").addEventListener("click", () => void doTakeover());
  const curve = $("rv-curve") as HTMLCanvasElement;
  curveResize?.disconnect();
  curveResize = new ResizeObserver(() => drawCurve());
  curveResize.observe(curve);
  curve.addEventListener("click", (e) => {
    const r = curve.getBoundingClientRect();
    const n = Math.round(((e.clientX - r.left - 8) / (r.width - 16)) * (detail?.moves.length ?? 0));
    goto(Math.max(0, Math.min(detail?.moves.length ?? 0, n)));
  });

  // 已载入棋谱时恢复显示（首帧或语言切换后）
  if (detail) reapplyReview(true);
  updateButtons();
}

// document/window/bus 级监听只挂一次（initReview 可重复调用于语言切换重建）
document.addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (document.getElementById("session-guard")) return;
  if (!document.getElementById("screen-review")?.classList.contains("active")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && detail && !loading) {
    // 原谱只移动游标，不操作后台对局。左右方向键仍逐手回放，包括停一手。
    e.preventDefault();
    if (curIdx > 0) goto(beforeLastStone(detail.moves, curIdx));
    return;
  }
  if (e.key === "ArrowLeft") goto(curIdx - 1);
  if (e.key === "ArrowRight") goto(curIdx + 1);
});

window.addEventListener("open-review", (e) => {
  const source = (e as CustomEvent<string | { file: string; moves: number; version?: string }>).detail;
  if (typeof source === "string") void load(source);
  else if ("version" in source) void load(source.file, source.moves, source.version ?? "");
  else if (detail?.file === source.file && !loading) goto(source.moves);
  else void load(source.file, source.moves);
});

onWs((ev: WsEvent) => {
  if (!detail || loading) return;
  if (ev.type === "engine" || ev.type === "engine_restarted") {
    if (ev.type === "engine_restarted") {
      cancelSubscription();

      hintData = null;
      postMove = null;
      liveOwnership = null;
      render();
    }
    // 首次 GPU 调优可能晚于首报时限，启用中的推荐在引擎就绪后恢复。
    if (ev.engine.available && hintToggle && !activeHint && !hintData) void fetchHint();
    return;
  }
  if (ev.type === "review_status" || ev.type === "review_progress" ||
      ev.type === "review_done" || ev.type === "review_error") acceptSnapshot(ev.job, ev);
});

/** 控制请求在途时可以暂显等待。最终状态只由已接纳的作业投影。 */
function projectJob(job: ReviewSnapshot): void {
  queueState = job.status;
  eta = job.eta ?? null;
  reviewFailed = queueState === "error";
  reviewRunning = !reviewFailed && queueState !== "done";
  reviewProgress = reviewRunning && job.progress ? {
    done: job.progress, total: job.total, visits: job.visits ?? analysis?.visits ?? 0,
  } : null;
}

function acceptSnapshot(job: ReviewSnapshot, event?: ReviewEvent): void {
  if (!detail || loading) return;
  const merged = mergeReview(detail, { job: activeJob, analysis }, job, event);
  if (merged === "ignore") {
    // 同序号只读确认不重复追加或重发终态。允许恢复被临时操作遮盖的按钮。
    if (!event && job && activeJob && job.file === detail.file && job.record_version === detail.record_version &&
        job.job_id === activeJob.job_id && job.seq === activeJob.seq && job.status === activeJob.status) {
      projectJob(activeJob);
      updateButtons();
    }
    return;
  }
  if (merged === "snapshot") {
    if (event) void syncReview();
    return;
  }
  const changed = activeJob?.job_id !== job.job_id || activeJob?.seq !== job.seq;
  activeJob = job;
  analysis = merged.accepted.analysis;
  projectJob(job);
  if (changed && queueState === "done") {
    toast(t("rv.done"));
    void reloadAnalysis();
  } else if (changed && reviewFailed && job.error) {
    toast(t("rv.failed", { msg: errPayloadText(job.error) }), true);
  }
  render();
}

/** 同谱的分析重读不改变来源，用户重新打开同一份文件则属于新的加载。 */
function reviewSource(): () => boolean {
  const request = loadRequest;
  const file = detail?.file;
  const version = detail?.record_version;
  return () => !loading && request === loadRequest && detail?.file === file &&
    detail?.record_version === version;
}

async function syncReview(): Promise<void> {
  if (!detail?.record_version || loading) return;
  const source = reviewSource();
  const serial = ++syncSerial;
  const before = activeJob;
  const control = controlSerial;
  const query = new URLSearchParams({file: detail.file, record_version: detail.record_version});
  try {
    const reply = await api<ReviewControlReply>(`/api/review/snapshot?${query}`);
    if (serial !== syncSerial || control !== controlSerial || !source()) return;
    if (before !== activeJob && (reply.kind !== "job" || activeJob?.job_id !== reply.job.job_id)) {
      void syncReview();
      return;
    }
    if (reply.kind === "job") acceptSnapshot(reply.job);
    else {
      activeJob = null;
      analysis = detail ? publishedAnalysis(detail) : null;
      reviewRunning = false;
      reviewFailed = false;
      reviewProgress = null;
      queueState = "done";
      render();
      void reloadAnalysis();
    }
  } catch (e) {
    if (serial === syncSerial && control === controlSerial && source() && before === activeJob) toast(errText(e), true);
  }
}

window.addEventListener("playgo-reconnected", () => void syncReview());
window.addEventListener("playgo-instance", () => {
  activeJob = null;
  controlSerial++;
  cancelSubscription();
  if (detail) {
    analysis = publishedAnalysis(detail);
    reviewProgress = null;
    reviewRunning = false;
    render();
    void syncReview();
  }
});

export async function activateReview(): Promise<void> {
  panel.syncRecent();
  if (!detail && !loading) {
    const request = loadRequest;
    const list = await api<{ file: string }[]>("/api/records").catch(() => []);
    if (list.length && !detail && !loading && request === loadRequest) await load(list[0].file);
  }
  if (detail && !loading) void startAnalysis();
  if (hintToggle) syncHints();
}

export function deactivateReview(): void {
  flushCursor();
  practice.close();
  panel.close();
  cancelSubscription();

  if (hintData?.thinking) hintData = null;
}

/** 语言切换后恢复复盘页显示（名称/meta/游标/曲线）。 */
function reapplyReview(rebuilding = false): void {
  if (!detail) return;
  if (board.size !== detail.size) board.setSize(detail.size);
  (document.getElementById("rv-slider") as HTMLInputElement).max = String(detail.moves.length);
  const black = document.getElementById("rv-black")!;
  black.textContent = black.title = detail.black;
  const white = document.getElementById("rv-white")!;
  white.textContent = white.title = detail.white;
  const meta = [
    t("board.lines", { n: detail.size }),
    t("rv.komi", { komi: detail.komi, result: !detail.result || detail.result === "?" ? t("menu.unknown") : escapeHtml(detail.result) }),
    detail.date ? escapeHtml(detail.date) : t("rv.total_moves", { n: detail.moves.length }),
  ];
  document.getElementById("rv-meta")!.innerHTML = meta.filter(Boolean).join(" · ")
    + `<b>${t(detail.takeover_with_move && detail.record_version ? "review.marks" : "rv.try_move_restart")}</b>`;
  // 切换语言只重绘新节点，不重写游标或改变推荐的网络订阅。
  if (rebuilding) paintCursor(detail.moves.length);
  else goto(curIdx);
}

function updateButtons(): void {
  const disabled = !detail || loading || takeoverPending;
  board.canvas.inert = disabled;
  for (const id of ["rv-hint", "rv-terr", "rv-takeover", "rv-open", "rv-quick"]) {
    (document.getElementById(id) as HTMLButtonElement).disabled = disabled;
  }
  (document.getElementById("rv-takeover") as HTMLButtonElement).disabled ||= !detail?.record_version;
  sidebar.task(taskView({disabled, running:reviewRunning, failed:reviewFailed, status:queueState, eta,
    analysis, progress:reviewProgress}));
}

/** 自动进入只校验/升级缓存；显式点击可重新计算，同谱任务由后端去重。 */
async function startAnalysis(force = false, action: BodyOf<"/api/review/analyze">["action"] = "auto"): Promise<void> {
  if (!detail || loading || (reviewRunning && action === "auto" && (!force || queueState !== "paused"))) return;
  const file = detail.file;
  const request = loadRequest;
  if (pendingControl?.request === request && pendingControl.action === action && pendingControl.force === force) return;
  const serial = ++controlSerial;
  pendingControl = { request, action, force, serial };
  const prior = activeJob;
  if (!reviewRunning || force) { queueState = "running"; eta = null; reviewProgress = null; }
  reviewRunning = true;
  reviewFailed = false;
  updateButtons();
  try {
    const result = await command(
      "/api/review/analyze", { file, force, action, record_version: detail.record_version },
    );
    if (request !== loadRequest || detail?.file !== file || serial !== controlSerial) return;
    if (activeJob !== prior && (result.kind === "idle" || activeJob?.job_id !== result.job.job_id)) {
      void syncReview();
    } else if (result.kind === "job") {
      acceptSnapshot(result.job);
    } else {
      activeJob = null;
      analysis = publishedAnalysis(detail);
      reviewProgress = null;
      queueState = result.status;
      reviewRunning = result.status === "paused";
      render();
    }
  } catch (e) {
    if (request !== loadRequest || detail?.file !== file || serial !== controlSerial) return;
    // 另一页可能已暂停、重算或结束。旧命令失败不代表当前分析任务失败。
    if (activeJob !== prior) {
      void syncReview();
      return;
    }
    if (activeJob) {
      projectJob(activeJob);
      void syncReview();
    } else {
      reviewRunning = false;
      reviewFailed = true;
    }
    updateButtons();
    toast(errText(e), true);
  } finally {
    if (pendingControl?.serial === serial) pendingControl = null;
  }
}

async function load(file: string, moves = 0, version?: string): Promise<void> {
  flushCursor();
  practice.close();
  queueState = "done";
  eta = null;
  activeJob = null;
  syncSerial++;
  const request = ++loadRequest;
  loading = true;
  quickStale = false;
  panel.update(null);
  cancelSubscription();
  reviewRunning = false;
  reviewProgress = null;
  reviewFailed = false;

  hintData = null;
  postMove = null;
  hintStatus = null;
  board.setHints(null);
  updateButtons();
  try {
    const loaded = await api<RecordDetail>(`/api/records/${encodeURIComponent(file)}`);
    if (request !== loadRequest) return;
    missingFiles.delete(file);
    if (loaded.file !== file.replace(/\\/g, "/")) throw new ApiError("record.stale",{});
    analysis = publishedAnalysis(loaded);
    detail = { ...loaded, analysis };
    liveOwnership = null;
    curIdx = version !== undefined && (!version || version !== loaded.record_version) ? 0 : moves;
    loading = false;
    reapplyReview();
    window.dispatchEvent(new Event("review-loaded"));
    void startAnalysis();
  } catch (e) {
    if (request !== loadRequest) return;
    toast(errText(e), true);
    if (e instanceof ApiError && ["record.not_found", "record.invalid_sgf"].includes(e.code)) {
      missingFiles.add(file);
      if (currentReview()?.file === file) {
        detail = null;
        analysis = null;
        curIdx = 0;
        try { sessionStorage.removeItem(CURSOR_KEY); } catch { /* 存储不可用 */ }
      }
      if (document.getElementById("screen-review")?.classList.contains("active")) showScreen("menu", "records");
    }
  } finally {
    if (request === loadRequest) {
      loading = false;
      updateButtons();
    }
  }
}

async function reloadAnalysis(): Promise<void> {
  if (!detail) return;
  const current = detail;
  const source = reviewSource();
  const expected = activeJob;
  const control = controlSerial;
  try {
    const loaded = await api<RecordDetail>(`/api/records/${encodeURIComponent(current.file)}`);
    if (!source() || expected !== activeJob || control !== controlSerial) return;
    if (loaded.file !== current.file || loaded.record_version !== current.record_version) {
      toast(t("err.record_stale"), true);
      return;
    }
    // 只替换分析，保留盘面投影与正在核对的最新作业。
    analysis = publishedAnalysis({ ...current, analysis: loaded.analysis });
    current.analysis = analysis;
    render();
  } catch (e) {
    if (source() && expected === activeJob && control === controlSerial) toast(errText(e), true);
  }
}

function goto(n: number): void {
  if (!detail || loading) return;
  const max = detail.moves.length;
  const next = Math.max(0, Math.min(max, n));
  if (next !== curIdx) {
    panel.close();
    liveOwnership = null;
  }
  curIdx = next;
  if (detail.record_version) {
    clearTimeout(saveCursorTimer);
    pendingCursor = { file: detail.file, record_version: detail.record_version, moves: next };
    saveCursorTimer = setTimeout(flushCursor, 350);
  }
  try { sessionStorage.setItem(CURSOR_KEY, JSON.stringify(currentReview())); } catch { /* 仅保留内存进度 */ }
  paintCursor(max);
  syncHints();
}

function paintCursor(max: number): void {
  (document.getElementById("rv-slider") as HTMLInputElement).value = String(curIdx);
  document.getElementById("rv-label")!.textContent = `${curIdx} / ${max}`;
  document.getElementById("rv-curve-position")!.textContent = `${curIdx} / ${max}`;
  document.getElementById("rv-curve-total")!.textContent = String(max);
  render();
}

// ── 复盘 AI 推荐：对照"我下的"与"AI 正着"（独立于整谱深度复盘） ──
function playedMove(hint: HintPosition): PlayedMove | undefined {
  const n = hint.move_count + 1;
  const next = detail?.moves[n - 1];
  if (!next) return;
  // 与推荐重合时共用同一次搜索。其他情况只取实战落子后的局面，不能拿当前根胜率代替。
  const match = next.color === hint.to_play ? hint.moves.find(m => m.point === next.point) : undefined;
  const quick = postMove && postMove !== "failed" && postMove.move_count === n
    && postMove.record_version === detail?.record_version ? postMove : null;
  const pass = next.color === hint.to_play && next.point === null
    && hint.pass_winrate_black != null && hint.pass_score_lead_black != null
    ? { winrate_black: hint.pass_winrate_black, score_lead_black: hint.pass_score_lead_black } : null;
  // 两项数据必须取自同一份分析。旧服务没有停一手目差时，取整谱或落子后快搜。
  const estimate = match ?? pass ?? analysis?.positions[n] ?? quick;
  const replies = quick?.recommend_pass ? [null] : quick?.moves[0]?.pv ?? [];
  return {
    ...next, n, winrate_black: estimate?.winrate_black ?? null,
      source: match || pass ? "live" : analysis?.positions[n] ? "full" : quick ? "quick" : undefined,
    score_lead_black: estimate?.score_lead_black ?? null, failed: !estimate && postMove === "failed",
    pv: match?.pv?.length ? match.pv : [next.point, ...replies.slice(0, 20)],
  };
}

async function fetchHint(): Promise<void> {
  if (!detail || loading || !hintToggle
    || !document.getElementById("screen-review")?.classList.contains("active")) return;
  if (hasSubscription()) return;
  cancelSubscription();
  const source = detail;
  const moves = curIdx;
  const controller = new AbortController();
  activeHint = { source, moves, controller };
  const isCurrent = () => activeHint?.controller === controller && hintToggle && !loading && hasSubscription();
  postMove = null;
  let pending: Promise<void> | undefined;
  // 整谱还没算到且实战点不在候选中时，每次导航最多补一次快搜，不阻塞推荐流。
  const evaluateNext = async () => {
    try {
      const toPlay = 3 - source.moves[moves].color;
      const data = await reviewQuickHint(source, moves + 1, toPlay, controller.signal);
      if (!isCurrent()) return;
      postMove = data;
    } catch (e) {
      if (!isCurrent()) return;
      if (e instanceof ApiError && e.code === "record.stale") quickStale = true;
      postMove = "failed";
    }
    render();
  };
  hintStatus = "loading";
  render();
  try {
    await streamPositionHints(source, moves, controller.signal, (h) => {
      // 响应到达时已导航离开该局面 → 丢弃
      if (!isCurrent() || h.move_count !== moves) return false;
      hintStatus = null;
      hintData = h;
      if (h.previous?.before === "stale") quickStale = true;
      if (!pending && playedMove(h)?.winrate_black === null) pending = evaluateNext();
      if (h.ownership?.length === board.size * board.size) liveOwnership = h.ownership;
      render();
    }, () => analysis);
  } catch (e) {
    if (!isCurrent()) return;
    // 同步撤销实战补算，不能在等候 N+1 时重新展示已作废的候选。
    cancelSubscription();
    hintStatus = "error";
    if (e instanceof ApiError && ["record.stale", "engine.exited", "review.invalid_result"].includes(e.code)) {
      panel.close();
      hintData = null;
      liveOwnership = null;
      postMove = null;
      quickStale = e.code === "record.stale";
    }
    toast(errText(e), true);
    render();
  } finally {
    await pending;
    if (activeHint?.controller === controller) activeHint = null;
  }
}

/** 导航后同步推荐覆盖层：命中缓存直接上，否则清掉并按需拉取。 */
function syncHints(): void {
  // 语言重建及同手数刷新复用仍在进行的订阅，避免丢失已显示的候选。
  if (hintToggle && (hasSubscription() || (hintData?.move_count === curIdx && !hintData.thinking))) return;
  cancelSubscription();
  if (!hintToggle) return;
  hintData = null;
  board.setHints(null);
  void fetchHint();
}

/** 棋盘点击与按钮共用接管流程，前者在同一请求中落下第一手。 */
async function doTakeover(point?: number): Promise<void> {
  if (!detail?.record_version || loading || takeoverPending) return;
  const source = detail;
  const request = loadRequest;
  const moves = curIdx;
  takeoverPending = true;
  updateButtons();
  try {
    const decision = await protect("trial");
    if (!decision || request !== loadRequest || moves !== curIdx
      || !document.getElementById("screen-review")?.classList.contains("active")) return;
    const snap = await command("/api/session/takeover", {
      ...decision,
      file: source.file,
      record_version: source.record_version,
      moves,
      point,
    });
    if (request !== loadRequest || moves !== curIdx
      || !document.getElementById("screen-review")?.classList.contains("active")) return;
    acceptGame(snap, decision);
    carryReviewHints(detail, snap);
    if (!snap.session?.trials) toast(t("rv.takeover_toast"));
    showScreen("play");
  } catch (e) {
    toast(errText(e), true);
  } finally {
    takeoverPending = false;
    updateButtons();
  }
}

function render(): void {
  if (!detail) return;
  document.getElementById("rv-quick-notice")!.hidden = !hintToggle || !quickStale;
  document.getElementById("rv-keys")!.hidden = false;
  practice.update(detail, analysis, curIdx);
  if (!hintToggle) drawBowl();
  const grid = projection.at(detail, curIdx);
  const last = detail.moves[curIdx - 1];
  const first = detail.initial_player ?? detail.moves[0]?.color ?? BLACK;
  const toPlay = last ? 3 - last.color : first;
  document.getElementById("rv-turn")!.textContent = curIdx === detail.moves.length
    ? t("rv.position_end") : t("rv.turn", { color: t(toPlay === BLACK ? "stone.black" : "stone.white"), n: curIdx + 1 });
  board.clickableColor = detail.takeover_with_move && detail.record_version ? toPlay : null;
  if (grid !== lastGrid) {
    board.setHistory(detail.moves, curIdx);
    board.setPosition(grid, last?.point ?? null, toPlay);
    lastGrid = grid;
  }

  // 当前手有整谱结果时以它为准。实时归属仅用于显示，不回写胜率曲线。
  const ownership = analysis?.positions[curIdx]?.ownership ?? liveOwnership;
  const current = hintToggle && hintData?.move_count === curIdx
    ? { ...hintData, played: playedMove(hintData) } : null;
  const prior = analysis?.positions[curIdx - 1];
  if (current?.previous) current.previous = preferReviewBasis(detail, curIdx, current.previous, analysis);
  if (prior && current?.previous && typeof current.previous.before === "string"
    && (curIdx < 2 || detail.moves[curIdx - 2].color !== current.previous.color)) {
    current.previous = { ...current.previous, before: prior };
  }
  board.setHints(current, terrToggle ? ownership : null, current?.played);

  const key = hintStatus === "error" ? "rv.hint_failed"
    : hintStatus === "loading" ? "rv.hint_loading" : "rv.hint_empty";
  panel.update(current, hintToggle && !current ? t(key) : "", hintToggle && hintStatus === "loading");
  drawCurve();
  updateButtons();
}

/** 右栏与左栏上一手使用同一份可见报告（含冻结的变化图）。关闭推荐后使用整谱前后局面。 */
function renderMoveInfo(hint: PositionHints | null): void {
  if (!detail || loading) return;
  const { size } = detail;
  const coord = (point: number | null) => point === null ? t("rv.pass_move") : coordName(point, size);
  const info = document.getElementById("rv-moveinfo")!;
  const origin = hint ? t("review.live") : t("review.full");
  const heading = `<h3>${t("rv.analysis_title")}<small>${origin}</small></h3>`;
  info.dataset.grade = "";
  const after = hint ?? analysis?.positions[curIdx];
  const before = hint?.previous?.before ?? analysis?.positions[curIdx - 1];
  if (curIdx === 0 && after) {
    const best = topPick(after);
    info.innerHTML = `${heading}${t("rv.initial", { p: (after.winrate_black * 100).toFixed(1) })}<br>`
      + `${t("rv.ai_best")}<b>${best ? coord(best.point) : "—"}</b>`;
    return;
  }
  if (!before || typeof before === "string" || !after) {
    const key = before === "failed" || before === "stale" ? "hint.previous_failed"
      : analysis || hint ? "rv.position_pending" : "rv.not_analyzed";
    info.innerHTML = `${heading}<span style="color:var(--ink-dim)">${t(key)}</span>`;
    return;
  }
  const { color, point } = detail.moves[curIdx - 1];
  const sameSide = curIdx > 1 && detail.moves[curIdx - 2].color === color;
  const result = sameSide ? null : assessMove(before, after, point, color);
  const best = sameSide ? null : topPick(before);
  const bestRate = best?.winrate_black == null ? "" : ` (${rateText(best.winrate_black, color)})`;
  info.dataset.grade = result?.grade ?? "";
  const grade = result ? t(`hint.grade_${result.grade}`) : "—";
  const change = winrateChange(before.winrate_black, after.winrate_black, color);
  const lead = t("rv.lead", {
    who: t(after.score_lead_black >= 0 ? "stone.black" : "stone.white"),
    x: Math.abs(after.score_lead_black).toFixed(1),
  });
  info.innerHTML = `
    <div class="rv-hand">${heading}
      <span>${t("rv.move_n_color", { n: curIdx, color: t(color === BLACK ? "stone.black" : "stone.white") })} <b>${coord(point)}</b>
        <b class="hint-grade">${grade}</b></span></div>
    <div class="rv-estimate"><span>${t("rv.pos_winrate", { p: (after.winrate_black * 100).toFixed(1) })}</span><span>${lead}</span></div>
    <div class="rv-change">${t("rv.winrate_drop", { p: change })}</div>
    ${result && result.grade !== "preferred" ? `<div class="rv-loss">${lossText(result)}</div>` : ""}
    ${result?.grade !== "preferred" && best ? `<div class="rv-best">${t("rv.suggest")}<b>${coord(best.point)}</b>${bestRate}</div>` : ""}`;
}

// ── 胜率曲线（可点击跳转；黑上白下两极 + 50% 基线） ──
function drawCurve(): void {
  const cv = document.getElementById("rv-curve") as HTMLCanvasElement;
  if (!cv) return;
  const g = cv.getContext("2d")!;
  const { width: W, height: H } = cv.getBoundingClientRect();
  if (!W || !H) return;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr);
    cv.height = Math.round(H * dpr);
  }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  // 上半黑优，下半白优，与棋盘形势标记同向。
  g.fillStyle = "#cfE3E8";
  g.fillRect(0, 0, W, H / 2);
  g.fillStyle = "#f6fafb";
  g.fillRect(0, H / 2, W, H / 2);
  g.strokeStyle = "#9FB8BE";
  g.setLineDash([4, 5]);
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(0, H / 2);
  g.lineTo(W, H / 2);
  g.stroke();
  g.setLineDash([]);
  g.font = "600 12px Consolas,monospace";
  g.fillStyle = "#355564";
  g.fillText(t("stone.black"), 10, 16);
  g.fillText(t("stone.white"), 10, H - 12);

  if (!analysis || analysis.positions.length < 1) return;
  const total = Math.max(1, detail?.moves.length ?? 0);
  const px = (n: number) => 8 + (n / total) * (W - 16);
  const py = (v: number) => 8 + (1 - v) * (H - 16);

  // 曲线保持黑方视角，不对缺失段插值。
  g.strokeStyle = "#006c7a";
  g.lineWidth = 2;
  g.lineJoin = "round";
  g.beginPath();
  for (const p of curvePoints(analysis.positions.filter(Boolean).map(a => ({ n: a.n, wr: a.winrate_black })), total)) {
    if (p.join) g.lineTo(px(p.n), py(p.wr));
    else g.moveTo(px(p.n), py(p.wr));
  }
  g.stroke();

  // 当前手：竖线 + 圆点
  const cx = px(Math.min(curIdx, total));
  g.strokeStyle = "#163541";
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(cx, 4);
  g.lineTo(cx, H - 4);
  g.stroke();
  const pos = analysis.positions[curIdx];
  if (pos) {
    g.fillStyle = "#163541";
    g.beginPath();
    g.arc(cx, py(pos.winrate_black), 5, 0, 7);
    g.fill();
    g.strokeStyle = "#fff";
    g.lineWidth = 1;
    g.stroke();
  }
}
