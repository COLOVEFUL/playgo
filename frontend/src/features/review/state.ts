import * as guards from "../../generated/guards";
import type { RecordDetail, ReviewAnalysis, ReviewEvent, ReviewSnapshot, ReviewPosition } from "../../types";

export interface ReviewState {
  job: ReviewSnapshot | null;
  analysis: ReviewAnalysis | null;
}
export type Update = { accepted: ReviewState } | "ignore" | "snapshot";

function validPosition(p: ReviewPosition, n: number, size: number): boolean {
  const point = p?.best?.point;
  if (size && (point != null && (point < 0 || point >= size ** 2) ||
      p?.ownership?.length && p.ownership.length !== size ** 2)) return false;
  return p?.n === n && Number.isFinite(p.winrate_black) && p.winrate_black >= 0 &&
    p.winrate_black <= 1 && Number.isFinite(p.score_lead_black);
}

/** 详情中的完整缓存已由服务端核对开局和棋盘，运行中的增量永远不能作为回退来源。 */
export function publishedAnalysis(detail: RecordDetail): ReviewAnalysis | null {
  const saved = detail.analysis;
  if (!detail.record_version?.trim() || !saved || !guards.ReviewAnalysis(saved)
      || (saved.pick_version === 2 && (!saved.record_version || !saved.file)) || saved.perspective !== "black" || (saved.file && saved.file !== detail.file) ||
      (saved.record_version && saved.record_version !== detail.record_version) ||
      saved.positions.length !== detail.moves.length + 1 ||
      saved.positions.some((p, i) => !validPosition(p, i, detail.size))) return null;
  return saved;
}

/** 未知任务只能经控制接口或只读快照确认。旧事件不能选择新任务。 */
export function mergeReview(
  detail: RecordDetail, state: ReviewState, job: ReviewSnapshot, event?: ReviewEvent,
): Update {
  if (!job || job.file !== detail.file || job.record_version !== detail.record_version ||
      !job.record_version || !job.job_id || job.total !== detail.moves.length + 1 ||
      !Number.isInteger(job.seq) || job.seq < 0 || !Number.isInteger(job.progress) ||
      job.progress < 0 || job.progress > job.total ||
      !["queued", "running", "paused", "done", "error"].includes(job.status)) return "ignore";
  const same = job.job_id === state.job?.job_id;
  if (same && state.job) {
    if (job.seq < state.job.seq) return "ignore";
    // WS 重复帧不接纳。同序号只读快照只能补齐该任务同一进度的完整前缀。
    if (job.seq === state.job.seq && (event || !job.analysis ||
        job.progress !== state.job.progress || job.status !== state.job.status)) return "ignore";
  }
  if (event && ((event.type === "review_done") !== (job.status === "done") ||
      (event.type === "review_error") !== (job.status === "error"))) return "ignore";
  if (event && (!same || job.seq !== state.job!.seq + 1)) return "snapshot";
  if (same && state.job && job.progress < state.job.progress) return "ignore";
  if (job.status === "done" && job.progress !== job.total) return "ignore";
  // 未完成的前缀只属于产生它的作业。失败后服务端也不再接受该前缀出题。
  const reset = !same || !job.progress || job.status === "error" ||
    (job.status === "done" && state.analysis?.positions.length !== job.total);
  let analysis = reset ? publishedAnalysis(detail) : state.analysis;
  if (job.analysis && job.status !== "error") {
    const a = job.analysis;
    if (a.file !== job.file || a.record_version !== job.record_version || a.perspective !== "black" ||
        !Array.isArray(a.positions) || a.positions.length !== job.progress ||
        a.positions.some((p,i) => !validPosition(p,i,detail.size))) return "ignore";
    if (job.progress) analysis = a;
  } else if (event?.type === "review_progress") {
    const n = job.progress - 1;
    if (!validPosition(event.position, n, detail.size) || n !== state.job?.progress ||
        !job.visits || !job.model || !job.backend) return "snapshot";
    if (n && (analysis?.positions.length !== n || analysis.visits !== job.visits ||
        analysis.model !== job.model || analysis.backend !== job.backend)) return "snapshot";
    analysis = { file: job.file, record_version: job.record_version, visits: job.visits,
      model: job.model, backend: job.backend, pick_version: 2, perspective: "black",
      positions: [...(n ? analysis!.positions : []), event.position] };
  } else if (job.progress && job.status !== "done" && job.status !== "error" &&
      (!same || job.progress !== state.job?.progress)) return "snapshot";
  return { accepted: { job, analysis } };
}
