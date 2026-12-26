import { isScreen, showScreen, viewOwner } from "../app/ports";
import { untilExit, viewSlot } from "../app/lifetime";
import { versionHeaders } from "../build";
/** 复盘页：棋谱回放 + 胜率曲线 + AI 逐手分析 + 形势回看 + AI 推荐/接管试下。 */

import { replay, ReplayProjection } from "../domain/replay";
import { mergeReview, publishedAnalysis } from "../features/review/state";
import { api, command, ApiError, onWs } from "../api";
import { carryReviewHints, preferReviewBasis, streamPositionHints } from "../hint-history";
import { reviewQuickHint } from "../review-quick";
import { HintPanel, type HintLabels } from "../hint-panel";
import { lossText, rateText, winrateChange } from "../hint-style";
import { assessMove, topPick } from "../move-grade";
import type { ReviewPosition } from "../features/review/useReviewNavigation";
import { GoBoard } from "../board";
import { paintBowl } from "../board-art";
import { kit } from "../kit";
import { Practice } from "../practice";
import { mountSidebar } from "../features/review/sidebar";
import { taskView, type Sidebar } from "../features/review/sidebar-view";
import { shallowReactive } from "vue";
import { errPayloadText, errText, t } from "../i18n";
import type {
  BodyOf,
  HintPosition,
  PlayedMove,
  PositionHints,
  RecordDetail,
  ReviewAnalysis,
  ReviewQuickHint,
  ReviewSnapshot,
  ReviewControlReply,
  ReviewEvent,
  WsEvent,
} from "../types";
import { coordName } from "../domain/format";
import { toast } from "../ui/dialog";
import { acceptGame, protect } from "../session";
import { leaveImportView } from "../record-import";

const BLACK = 1;

const view = viewSlot<{
  board: GoBoard;
  panel: HintPanel;
  practice: Practice;
  sidebar: Sidebar;
}>();
const projection = new ReplayProjection();
let lastGrid: Int8Array | null = null;
let detail: RecordDetail | null = null;
let curIdx = 0; // 第 0 手为原谱的起始局面，可能已有摆子
let analysis: ReviewAnalysis | null = null;
window.addEventListener("playgo-kit", () => drawBowl(), { signal: untilExit });

function drawBowl(): void {
  const bowl = document.getElementById("rv-bowl") as HTMLCanvasElement | null;
  if (!bowl || !detail) return;
  const side = curIdx ? 3 - detail.moves[curIdx - 1].color : detail.initial_player;
  paintBowl(bowl, kit, side ?? BLACK);
}
let liveOwnership: number[] | null = null; // 整谱还没算到当前手时，使用实时推荐的归属
let hintData: PositionHints | null = null; // 当前局面（= curIdx）的复盘推荐
let postMove: ReviewQuickHint | "failed" | null = null;
let quickStale = false;
// 订阅归属于这次打开的棋谱及手数。独立于首报是否到达和当前 DOM。
let activeHint: { source: RecordDetail; moves: number; controller: AbortController } | null = null;

function hasSubscription(): boolean {
  return (
    !!activeHint &&
    activeHint.source === detail &&
    activeHint.moves === curIdx &&
    !activeHint.controller.signal.aborted
  );
}

function cancelSubscription(): void {
  activeHint?.controller.abort();
  activeHint = null;
}

let loadRequest = 0;
let reads = new AbortController();

function visible(): boolean {
  return isScreen("review");
}

/** 只撤销页面读取及回复所有权。已提交的后台分析由服务端独立维护。 */
function invalidateReads(): number {
  ++loadRequest;
  ++syncSerial;
  ++controlSerial;
  pendingControl = null;
  reads.abort();
  reads = new AbortController();
  return loadRequest;
}

let saveCursorTimer: ReturnType<typeof setTimeout> | undefined;
let pendingCursor: { file: string; record_version: string; moves: number } | null = null;

function flushCursor(): void {
  clearTimeout(saveCursorTimer);
  if (!pendingCursor) return;
  if (untilExit.aborted) {
    pendingCursor = null;
    return;
  }
  const cursor = pendingCursor;
  pendingCursor = null;
  // 离开页面时仍允许当前手数写回本机索引。旧服务缺字段时仅使用原有标签页记忆。
  void fetch("/api/records/cursor", {
    method: "POST",
    keepalive: true,
    signal: untilExit,
    headers: { ...versionHeaders, "Content-Type": "application/json" },
    body: JSON.stringify(cursor),
  })
    .then((r) => {
      if (!r.ok) toast(t("err.cursor_failed"), true);
    })
    .catch(() => toast(t("err.cursor_failed"), true));
}
window.addEventListener("pagehide", flushCursor, { signal: untilExit });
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

type ReviewCursor = Pick<RecordDetail, "file" | "black" | "white"> & {
  size?: number;
  moves: number;
  total: number;
  version?: string;
};
const CURSOR_KEY = "playgo.review";
const missingFiles = new Set<string>();

export function hasReviewSource(file: string): boolean {
  return !missingFiles.has(file);
}

/** 当前标签页的复盘进度独立于试下的接管位置，刷新后也能从菜单继续。 */
export function currentReview(): ReviewCursor | null {
  if (detail) {
    const { file, black, white, size, moves } = detail;
    return {
      file,
      black,
      white,
      size,
      moves: curIdx,
      total: moves.length,
      version: detail.record_version ?? "",
    };
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem(CURSOR_KEY) ?? "null") as ReviewCursor | null;
    if (
      saved &&
      typeof saved.file === "string" &&
      typeof saved.black === "string" &&
      typeof saved.white === "string" &&
      Number.isInteger(saved.moves) &&
      Number.isInteger(saved.total) &&
      saved.moves >= 0 &&
      saved.moves <= saved.total
    ) {
      return saved.version ? saved : { ...saved, moves: 0, version: "" };
    }
  } catch {
    /* 存储不可用时仍可在当前页面往返 */
  }
  return null;
}

type ReviewTab = "live" | "keys" | "chart";
export interface ReviewModel {
  hints: boolean;
  territory: boolean;
  tab: ReviewTab;
  disabled: boolean;
  canTakeover: boolean;
  black: string;
  white: string;
  turn: string;
  hasRecord: boolean;
  stale: boolean;
  position: ReviewPosition;
  navigate: (target: number) => void;

  meta: string;
  marks: string;
  move: ReturnType<typeof describeMove>;
}
export const reviewModel = shallowReactive<ReviewModel>({
  hints: false,
  territory: false,
  tab: "live",
  disabled: true,
  canTakeover: false,
  black: "",
  white: "",
  turn: "",
  hasRecord: false,
  stale: false,
  position: { moves: [], index: 0, locked: true, analysis: null },
  navigate: goto,
  meta: "",
  marks: "",
  move: undefined,
});
function chooseTab(tab: ReviewTab) {
  if (!visible()) return;
  reviewModel.tab = tab;
  document.getElementById("screen-review")!.scrollTop = 0;
}
export const reviewActions = {
  tab: chooseTab,
  back: () => showScreen("menu"),
  takeover: () => {
    if (visible()) void doTakeover();
  },
  territory() {
    if (!visible() || reviewModel.disabled) return;
    reviewModel.territory = !reviewModel.territory;
    render();
  },
  hints() {
    if (!visible() || reviewModel.disabled) return;
    reviewModel.hints = !reviewModel.hints;
    chooseTab("live");
    if (reviewModel.hints) void fetchHint();
    else {
      cancelSubscription();
      hintData = null;
      hintStatus = null;
      view.current.board.setHints(null);
      render();
    }
  },
};
export type ReviewActions = typeof reviewActions;

let filter: ReturnType<Practice["currentFilter"]> | undefined;

export function releaseReview(): void {
  const { board, panel, practice, sidebar } = view.detach();
  filter = practice.currentFilter();
  practice.close();
  sidebar.dispose();
  board.dispose();
  panel.dispose();
}

export function initReview(labels: HintLabels): void {
  lastGrid = null;
  const signal = view.signal;
  const root = document.getElementById("screen-review")!;
  const board: GoBoard = new GoBoard(document.getElementById("rv-canvas") as HTMLCanvasElement, {
    onHover: (point) => panel.hover(point),
    onPlay: (point) => void doTakeover(point),
  });
  const panel: HintPanel = new HintPanel(
    root,
    board,
    labels,
    () => ({ file: detail!.file, record_version: detail!.record_version }),
    renderMoveInfo,
  );
  board.mode = "review";
  board.clickableColor = null;

  const $ = (id: string) => document.getElementById(id)!;
  const sidebar = mountSidebar($("rv-task"), $("rv-keys"), (action) => {
    if (signal.aborted) return;
    if (action === "rv-analyze") void startAnalysis(true);
    else if (action === "rv-pause") void startAnalysis(false, queueState === "paused" ? "resume" : "pause");
    else {
      if (reviewRunning && queueState !== "paused") void startAnalysis(false, "current");
      if (!reviewModel.hints) reviewActions.hints();
      else syncHints();
    }
  });
  const practice = new Practice($("rv-keys"), sidebar, replay, goto, () => panel.close(), signal, filter);
  view.attach({ board, panel, practice, sidebar });
  // 已载入棋谱时恢复显示（首帧或语言切换后）
  if (detail) reapplyReview(true);
  updateButtons();
}

window.addEventListener(
  "open-review",
  (e) => {
    leaveImportView();
    const source = (e as CustomEvent<string | { file: string; moves: number; version?: string }>).detail;
    if (typeof source === "string") void load(source);
    else if ("version" in source) void load(source.file, source.moves, source.version ?? "");
    else if (detail?.file === source.file && !loading) goto(source.moves);
    else void load(source.file, source.moves);
  },
  { signal: untilExit },
);

onWs((ev: WsEvent) => {
  if (!detail || loading) return;
  if (!visible()) {
    if (ev.type === "engine_restarted") {
      hintData = null;
      postMove = null;
      liveOwnership = null;
    }
    return;
  }
  if (ev.type === "engine" || ev.type === "engine_restarted") {
    if (ev.type === "engine_restarted") {
      cancelSubscription();

      hintData = null;
      postMove = null;
      liveOwnership = null;
      render();
    }
    // 首次 GPU 调优可能晚于首报时限，启用中的推荐在引擎就绪后恢复。
    if (ev.engine.available && reviewModel.hints && !activeHint && !hintData) void fetchHint();
    return;
  }
  if (
    ev.type === "review_status" ||
    ev.type === "review_progress" ||
    ev.type === "review_done" ||
    ev.type === "review_error"
  )
    acceptSnapshot(ev.job, ev);
});

/** 控制请求在途时可以暂显等待。最终状态只由已接纳的作业投影。 */
function projectJob(job: ReviewSnapshot): void {
  queueState = job.status;
  eta = job.eta ?? null;
  reviewFailed = queueState === "error";
  reviewRunning = !reviewFailed && queueState !== "done";
  reviewProgress =
    reviewRunning && job.progress
      ? {
          done: job.progress,
          total: job.total,
          visits: job.visits ?? analysis?.visits ?? 0,
        }
      : null;
}

function acceptSnapshot(job: ReviewSnapshot, event?: ReviewEvent): void {
  if (!detail || loading) return;
  const merged = mergeReview(detail, { job: activeJob, analysis }, job, event);
  if (merged === "ignore") {
    // 同序号只读确认不重复追加或重发终态。允许恢复被临时操作遮盖的按钮。
    if (
      !event &&
      job &&
      activeJob &&
      job.file === detail.file &&
      job.record_version === detail.record_version &&
      job.job_id === activeJob.job_id &&
      job.seq === activeJob.seq &&
      job.status === activeJob.status
    ) {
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
  return () =>
    !loading && request === loadRequest && detail?.file === file && detail?.record_version === version;
}

async function syncReview(): Promise<void> {
  if (!visible() || !detail?.record_version || loading) return;
  const source = reviewSource();
  const serial = ++syncSerial;
  const before = activeJob;
  const control = controlSerial;
  const query = new URLSearchParams({ file: detail.file, record_version: detail.record_version });
  try {
    const reply = await api<ReviewControlReply>(`/api/review/snapshot?${query}`, undefined, reads.signal);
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
    if (serial === syncSerial && control === controlSerial && source() && before === activeJob)
      toast(errText(e), true);
  }
}

window.addEventListener("playgo-reconnected", () => void syncReview(), { signal: untilExit });
window.addEventListener(
  "playgo-instance",
  () => {
    activeJob = null;
    controlSerial++;
    cancelSubscription();
    if (detail && visible()) {
      analysis = publishedAnalysis(detail);
      reviewProgress = null;
      reviewRunning = false;
      render();
      void syncReview();
    }
  },
  { signal: untilExit },
);

export async function activateReview(): Promise<void> {
  view.current.panel.syncRecent();
  if (!detail && !loading) {
    const request = loadRequest;
    const list = await api<{ file: string }[]>("/api/records", undefined, reads.signal).catch(() => []);
    if (list.length && visible() && !detail && !loading && request === loadRequest) await load(list[0].file);
    return;
  }
  if (detail && !loading) {
    if (reviewRunning) void syncReview();
    else void startAnalysis();
  }
  if (reviewModel.hints) syncHints();
}

export function deactivateReview(): void {
  invalidateReads();
  loading = false;
  if (activeJob) projectJob(activeJob);
  else reviewRunning = false;
  flushCursor();
  view.current.practice.close();
  view.current.panel.close();
  cancelSubscription();

  if (hintData?.thinking) hintData = null;
}

/** 语言切换后恢复复盘页显示（名称/meta/游标/曲线）。 */
function reapplyReview(rebuilding = false): void {
  if (!detail) return;
  if (view.current.board.size !== detail.size) view.current.board.setSize(detail.size);
  reviewModel.black = detail.black;
  reviewModel.white = detail.white;
  const meta = [
    t("board.lines", { n: detail.size }),
    t("rv.komi", {
      komi: detail.komi,
      result: !detail.result || detail.result === "?" ? t("menu.unknown") : detail.result,
    }),
    detail.date ? detail.date : t("rv.total_moves", { n: detail.moves.length }),
  ];
  reviewModel.meta = meta.filter(Boolean).join(" · ");
  reviewModel.marks = t(
    detail.takeover_with_move && detail.record_version ? "review.marks" : "rv.try_move_restart",
  );
  // 切换语言只重绘新节点，不重写游标或改变推荐的网络订阅。
  if (rebuilding) render();
  else goto(curIdx);
}

function updateButtons(): void {
  // 退出可能先于试下接管的请求收尾，旧组件已卸载。
  if (untilExit.aborted) return;
  const disabled = !detail || loading || takeoverPending;
  reviewModel.position = { moves: detail?.moves ?? [], index: curIdx, analysis, locked: !detail || loading };
  reviewModel.disabled = disabled;
  reviewModel.canTakeover = !disabled && !!detail?.record_version;
  view.current.sidebar.task(
    taskView({
      disabled,
      running: reviewRunning,
      failed: reviewFailed,
      status: queueState,
      eta,
      analysis,
      progress: reviewProgress,
    }),
  );
}

/** 自动进入只校验/升级缓存；显式点击可重新计算，同谱任务由后端去重。 */
async function startAnalysis(
  force = false,
  action: BodyOf<"/api/review/analyze">["action"] = "auto",
): Promise<void> {
  if (
    !visible() ||
    !detail ||
    loading ||
    (reviewRunning && action === "auto" && (!force || queueState !== "paused"))
  )
    return;
  const file = detail.file;
  const request = loadRequest;
  if (
    pendingControl?.request === request &&
    pendingControl.action === action &&
    pendingControl.force === force
  )
    return;
  const serial = ++controlSerial;
  pendingControl = { request, action, force, serial };
  const prior = activeJob;
  if (!reviewRunning || force) {
    queueState = "running";
    eta = null;
    reviewProgress = null;
  }
  reviewRunning = true;
  reviewFailed = false;
  updateButtons();
  try {
    const result = await command("/api/review/analyze", {
      file,
      force,
      action,
      record_version: detail.record_version,
    });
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
  view.current.practice.close();
  const request = invalidateReads();
  loading = true;
  quickStale = false;
  view.current.panel.update(null);
  cancelSubscription();
  hintData = null;
  postMove = null;
  hintStatus = null;
  view.current.board.setHints(null);
  updateButtons();
  try {
    const loaded = await api<RecordDetail>(
      `/api/records/${encodeURIComponent(file)}`,
      undefined,
      reads.signal,
    );
    if (request !== loadRequest || !visible()) return;
    missingFiles.delete(file);
    if (loaded.file !== file.replace(/\\/g, "/")) throw new ApiError("record.stale", {});
    // 在此之前保持上次已接纳的棋谱、手数和分析状态，离屏或失败不能切换来源。
    queueState = "done";
    eta = null;
    activeJob = null;
    reviewRunning = false;
    reviewProgress = null;
    reviewFailed = false;
    analysis = publishedAnalysis(loaded);
    detail = { ...loaded, analysis };
    liveOwnership = null;
    curIdx = version !== undefined && (!version || version !== loaded.record_version) ? 0 : moves;
    loading = false;
    reapplyReview();
    window.dispatchEvent(new Event("review-loaded"));
    void startAnalysis();
  } catch (e) {
    if (request !== loadRequest || !visible()) return;
    toast(errText(e), true);
    if (e instanceof ApiError && ["record.not_found", "record.invalid_sgf"].includes(e.code)) {
      missingFiles.add(file);
      if (currentReview()?.file === file) {
        detail = null;
        reviewModel.hasRecord = false;
        analysis = null;
        curIdx = 0;
        try {
          sessionStorage.removeItem(CURSOR_KEY);
        } catch {
          /* 存储不可用 */
        }
      }
      if (isScreen("review")) showScreen("menu", "records");
    }
  } finally {
    if (request === loadRequest) {
      if (loading && activeJob) projectJob(activeJob);
      loading = false;
      updateButtons();
    }
  }
}

async function reloadAnalysis(): Promise<void> {
  if (!visible() || !detail) return;
  const current = detail;
  const source = reviewSource();
  const expected = activeJob;
  const control = controlSerial;
  try {
    const loaded = await api<RecordDetail>(
      `/api/records/${encodeURIComponent(current.file)}`,
      undefined,
      reads.signal,
    );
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
  if (untilExit.aborted || !detail || loading) return;
  const max = detail.moves.length;
  const next = Math.max(0, Math.min(max, n));
  if (next !== curIdx) {
    view.current.panel.close();
    liveOwnership = null;
  }
  curIdx = next;
  if (detail.record_version) {
    clearTimeout(saveCursorTimer);
    pendingCursor = { file: detail.file, record_version: detail.record_version, moves: next };
    saveCursorTimer = setTimeout(flushCursor, 350);
  }
  try {
    sessionStorage.setItem(CURSOR_KEY, JSON.stringify(currentReview()));
  } catch {
    /* 仅保留内存进度 */
  }
  render();
  syncHints();
}

// ── 复盘 AI 推荐：对照"我下的"与"AI 正着"（独立于整谱深度复盘） ──
function playedMove(hint: HintPosition): PlayedMove | undefined {
  const n = hint.move_count + 1;
  const next = detail?.moves[n - 1];
  if (!next) return;
  // 与推荐重合时共用同一次搜索。其他情况只取实战落子后的局面，不能拿当前根胜率代替。
  const match = next.color === hint.to_play ? hint.moves.find((m) => m.point === next.point) : undefined;
  const quick =
    postMove &&
    postMove !== "failed" &&
    postMove.move_count === n &&
    postMove.record_version === detail?.record_version
      ? postMove
      : null;
  const pass =
    next.color === hint.to_play &&
    next.point === null &&
    hint.pass_winrate_black != null &&
    hint.pass_score_lead_black != null
      ? { winrate_black: hint.pass_winrate_black, score_lead_black: hint.pass_score_lead_black }
      : null;
  // 两项数据必须取自同一份分析。旧服务没有停一手目差时，取整谱或落子后快搜。
  const estimate = match ?? pass ?? analysis?.positions[n] ?? quick;
  const replies = quick?.recommend_pass ? [null] : (quick?.moves[0]?.pv ?? []);
  return {
    ...next,
    n,
    winrate_black: estimate?.winrate_black ?? null,
    source: match || pass ? "live" : analysis?.positions[n] ? "full" : quick ? "quick" : undefined,
    score_lead_black: estimate?.score_lead_black ?? null,
    failed: !estimate && postMove === "failed",
    pv: match?.pv?.length ? match.pv : [next.point, ...replies.slice(0, 20)],
  };
}

async function fetchHint(): Promise<void> {
  if (!detail || loading || !reviewModel.hints || !isScreen("review")) return;
  if (hasSubscription()) return;
  cancelSubscription();
  const source = detail;
  const moves = curIdx;
  const controller = new AbortController();
  activeHint = { source, moves, controller };
  const isCurrent = () =>
    activeHint?.controller === controller && reviewModel.hints && !loading && hasSubscription();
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
    await streamPositionHints(
      source,
      moves,
      controller.signal,
      (h) => {
        // 响应到达时已导航离开该局面 → 丢弃
        if (!isCurrent() || h.move_count !== moves) return false;
        hintStatus = null;
        hintData = h;
        if (h.previous?.before === "stale") quickStale = true;
        if (!pending && playedMove(h)?.winrate_black === null) pending = evaluateNext();
        if (h.ownership?.length === view.current.board.size * view.current.board.size)
          liveOwnership = h.ownership;
        render();
      },
      () => analysis,
    );
  } catch (e) {
    if (!isCurrent()) return;
    // 同步撤销实战补算，不能在等候 N+1 时重新展示已作废的候选。
    cancelSubscription();
    hintStatus = "error";
    if (
      e instanceof ApiError &&
      ["record.stale", "engine.exited", "review.invalid_result"].includes(e.code)
    ) {
      view.current.panel.close();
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
  if (reviewModel.hints && (hasSubscription() || (hintData?.move_count === curIdx && !hintData.thinking)))
    return;
  cancelSubscription();
  if (!reviewModel.hints) return;
  hintData = null;
  view.current.board.setHints(null);
  void fetchHint();
}

/** 棋盘点击与按钮共用接管流程，前者在同一请求中落下第一手。 */
async function doTakeover(point?: number): Promise<void> {
  if (!detail?.record_version || loading || takeoverPending) return;
  const source = detail;
  const current = viewOwner();
  const request = loadRequest;
  const moves = curIdx;
  takeoverPending = true;
  updateButtons();
  try {
    const decision = await protect("trial");
    if (!decision || !current() || request !== loadRequest || moves !== curIdx || !isScreen("review")) return;
    const snap = await command("/api/session/takeover", {
      ...decision,
      file: source.file,
      record_version: source.record_version,
      moves,
      point,
    });
    if (!current() || request !== loadRequest || moves !== curIdx || !isScreen("review")) return;
    acceptGame(snap, decision);
    carryReviewHints(detail, snap);
    if (!snap.session?.trials) toast(t("rv.takeover_toast"));
    showScreen("play");
  } catch (e) {
    if (current() && request === loadRequest) toast(errText(e), true);
  } finally {
    takeoverPending = false;
    updateButtons();
  }
}

function render(): void {
  if (!detail) return;
  reviewModel.stale = reviewModel.hints && quickStale;
  reviewModel.hasRecord = true;
  view.current.practice.update(detail, analysis, curIdx);
  if (!reviewModel.hints) drawBowl();
  const grid = projection.at(detail, curIdx);
  const last = detail.moves[curIdx - 1];
  const first = detail.initial_player ?? detail.moves[0]?.color ?? BLACK;
  const toPlay = last ? 3 - last.color : first;
  reviewModel.turn =
    curIdx === detail.moves.length
      ? t("rv.position_end")
      : t("rv.turn", { color: t(toPlay === BLACK ? "stone.black" : "stone.white"), n: curIdx + 1 });
  view.current.board.clickableColor = detail.takeover_with_move && detail.record_version ? toPlay : null;
  if (grid !== lastGrid) {
    view.current.board.setHistory(detail.moves, curIdx);
    view.current.board.setPosition(grid, last?.point ?? null, toPlay);
    lastGrid = grid;
  }

  // 当前手有整谱结果时以它为准。实时归属仅用于显示，不回写胜率曲线。
  const ownership = analysis?.positions[curIdx]?.ownership ?? liveOwnership;
  const current =
    reviewModel.hints && hintData?.move_count === curIdx
      ? { ...hintData, played: playedMove(hintData) }
      : null;
  const prior = analysis?.positions[curIdx - 1];
  if (current?.previous) current.previous = preferReviewBasis(detail, curIdx, current.previous, analysis);
  if (
    prior &&
    current?.previous &&
    typeof current.previous.before === "string" &&
    (curIdx < 2 || detail.moves[curIdx - 2].color !== current.previous.color)
  ) {
    current.previous = { ...current.previous, before: prior };
  }
  view.current.board.setHints(current, reviewModel.territory ? ownership : null, current?.played);

  const key =
    hintStatus === "error"
      ? "rv.hint_failed"
      : hintStatus === "loading"
        ? "rv.hint_loading"
        : "rv.hint_empty";
  view.current.panel.update(
    current,
    reviewModel.hints && !current ? t(key) : "",
    reviewModel.hints && hintStatus === "loading",
  );
  updateButtons();
}

/** 右栏与左栏上一手使用同一份可见报告（含冻结的变化图）。关闭推荐后使用整谱前后局面。 */
function renderMoveInfo(hint: PositionHints | null): void {
  reviewModel.move = describeMove(hint);
}
function describeMove(hint: PositionHints | null) {
  if (!detail || loading) return;
  const { size } = detail;
  const coord = (point: number | null) => (point === null ? t("rv.pass_move") : coordName(point, size));
  const origin = hint ? t("review.live") : t("review.full");
  const after = hint ?? analysis?.positions[curIdx];
  const before = hint?.previous?.before ?? analysis?.positions[curIdx - 1];
  if (curIdx === 0 && after) {
    const best = topPick(after);
    return {
      kind: "start" as const,
      origin,
      grade: "",
      text: t("rv.initial", { p: (after.winrate_black * 100).toFixed(1) }),
      best: best ? coord(best.point) : "—",
    };
  }
  if (!before || typeof before === "string" || !after) {
    const key =
      before === "failed" || before === "stale"
        ? "hint.previous_failed"
        : analysis || hint
          ? "rv.position_pending"
          : "rv.not_analyzed";
    return { kind: "empty" as const, origin, grade: "", text: t(key) };
  }
  const { color, point } = detail.moves[curIdx - 1];
  const sameSide = curIdx > 1 && detail.moves[curIdx - 2].color === color;
  const result = sameSide ? null : assessMove(before, after, point, color);
  const best = sameSide ? null : topPick(before);
  const bestRate = best?.winrate_black == null ? "" : ` (${rateText(best.winrate_black, color)})`;
  const grade = result ? t(`hint.grade_${result.grade}`) : "—";
  const change = winrateChange(before.winrate_black, after.winrate_black, color);
  const lead = t("rv.lead", {
    who: t(after.score_lead_black >= 0 ? "stone.black" : "stone.white"),
    x: Math.abs(after.score_lead_black).toFixed(1),
  });
  return {
    kind: "move" as const,
    origin,
    grade: result?.grade ?? "",
    gradeLabel: grade,
    caption: t("rv.move_n_color", { n: curIdx, color: t(color === BLACK ? "stone.black" : "stone.white") }),
    point: coord(point),
    rate: t("rv.pos_winrate", { p: (after.winrate_black * 100).toFixed(1) }),
    lead,
    change: t("rv.winrate_drop", { p: change }),
    loss: result && result.grade !== "preferred" ? lossText(result) : "",
    best: result?.grade !== "preferred" && best ? coord(best.point) : "",
    bestRate,
  };
}
