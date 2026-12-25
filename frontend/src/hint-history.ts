/** 推荐行和上一手共用本次搜索的根胜率，只补算缺失的落子前局面。 */
import { api, command, ApiError, onWs, streamHint } from "./api";
import { reviewQuickHint, validReport } from "./review-quick";
import type { GameState, HintData, HintPosition, PositionHints, RecordDetail, ReviewAnalysis, SessionView } from "./types";

type Source = GameState | RecordDetail;
type Previous = NonNullable<PositionHints["previous"]>;

// 同一局面可保留更深的已接纳报告。换引擎由 api.ts 统一转换为 engine_restarted。
const recent = new Map<string, HintPosition>();
let recentEngine: string | null = null;
let engineEpoch = 0;
onWs(event => {
  if (event.type === "engine_restarted") {
    engineEpoch++;
    recent.clear();
    recentEngine = event.engine?.engine?.engine_id ?? null;
  }
});

function prefixKey(source: Source, count: number): string {
  const id = "id" in source ? source.id : [source.file, source.record_version, source.initial_player, source.initial_stones];
  return JSON.stringify([id, source.size, source.komi,
    source.moves.slice(0, count).map(m => [m.color, m.point])]);
}

function remember(key: string, position: HintPosition): void {
  const prior = recent.get(key);
  if (prior && prior.to_play === position.to_play
    && depth(prior) > depth(position)) return;
  recent.delete(key);
  recent.set(key, position);
  if (recent.size > 32) recent.delete(recent.keys().next().value!);
}

function depth(position: HintPosition): number {
  return "visits" in position && typeof position.visits === "number" ? position.visits : 0;
}

/** 接管时保留原谱已显示的评价依据，点击一选试下后仍能认出当时的一选。 */
export function carryReviewHints(record: RecordDetail, trial: GameState): void {
  const start = trial.review_source;
  if (!start || start.file !== record.file || !record.record_version || start.version !== record.record_version
    || trial.size !== record.size || trial.komi !== record.komi
    || start.moves > trial.moves.length || start.moves > record.moves.length) return;
  if (trial.moves.slice(0, start.moves).some((m, i) =>
    m.color !== record.moves[i].color || m.point !== record.moves[i].point)) return;
  // 按钮接管时上一手在原谱内，点棋盘接管时第一手试下刚刚落在接管点之后。
  for (let n = Math.max(0, start.moves - 1); n <= start.moves; n++) {
    const hint = recent.get(prefixKey(record, n));
    if (hint) remember(prefixKey(trial, n), hint);
  }
}

/** 已接纳的实时推荐优先，其次为当前整谱的完整一选，最后才用单次快搜。 */
export function preferReviewBasis(
  record: RecordDetail, count: number, previous: Previous, analysis: ReviewAnalysis | null,
): Previous {
  const before = previous.before;
  // 运行中整谱的局面可能因重算或失败而失效。保留实时和快搜的独立报告。
  if (typeof before !== "string" && "n" in before && before !== analysis?.positions[count - 1]) {
    previous = { ...previous, before: "pending" };
  }
  if (typeof before !== "string" && "move_count" in before && !("record_version" in before)) return previous;
  if (!analysis || (analysis.file && analysis.file !== record.file)
    || (analysis.record_version && analysis.record_version !== record.record_version)
    || (count > 1 && record.moves[count - 2].color === previous.color)) return previous;
  const prior = analysis.positions[count - 1];
  if (prior?.n !== count - 1 || !prior.best || !Number.isFinite(prior.best.score_lead_black)
    || !Number.isFinite(prior.best.winrate_black)) return previous;
  return { ...previous, before: prior };
}

export async function streamPositionHints(
  source: Source, count: number, outerSignal: AbortSignal, update: (hint: PositionHints) => boolean | void,
  currentAnalysis: () => ReviewAnalysis | null = () => "file" in source ? source.analysis : null,
): Promise<void> {
  const requested=performance.now();
  let epoch = engineEpoch;
  const lifetime = new AbortController();
  const signal = AbortSignal.any([outerSignal, lifetime.signal]);
  let streamEngine: string | null | undefined;
  let first = true;
  const record = "file" in source ? source : null;
  const file = record ? encodeURIComponent(record.file) : null;
  const version = record?.record_version;
  if (record && !version?.trim()) throw new ApiError("record.stale", {});
  const position = "id" in source && source.position_id ? "position_id="+encodeURIComponent(source.position_id) : "";
  const path = file === null ? "/api/game/hint/stream" + (position ? "?"+position : "")
    : `/api/review/hint/stream?file=${file}&moves=${count}&record_version=${encodeURIComponent(version!)}`;
  const key = prefixKey(source, count);
  const last = source.moves[count - 1];
  const priorKey = last ? prefixKey(source, count - 1) : "";
  const cached = recent.get(priorKey);
  let previous: Previous | undefined = last && {
    color: last.color, point: last.point,
    before: cached?.to_play === last.color ? cached : "pending",
  };
  function latestBasis(value: Previous): Previous {
    return "file" in source ? preferReviewBasis(source, count, value, currentAnalysis()) : value;
  }
  let latest: HintData | undefined;
  let pending: Promise<void> | undefined;

  async function positionChanged(signal: AbortSignal): Promise<boolean> {
    if (!("id" in source)) return false;
    // 快照只用来辨别旧请求，棋盘更新和新局面推荐仍由 WS 驱动。
    const { game } = await api<SessionView>("/api/state", undefined, signal);
    return game?.status !== "playing" || game.to_play !== source.to_play
      || prefixKey(game, game.moves.length) !== key;
  }

  async function evaluatePrevious(): Promise<void> {
    let before: Previous["before"] = "failed";
    try {
      const result = "file" in source
        ? await reviewQuickHint(source, count - 1, last.color, signal)
        : await api<HintPosition | null>("/api/game/hint?previous=true"+(position ? "&"+position : ""), undefined, signal);
      if (signal.aborted || epoch !== engineEpoch) return;
      if (result?.move_count === count - 1 && result.to_play === last.color && validReport(result, source.size)) {
        before = result;
      } else if (file === null && result?.move_count === count) {
        // 旧版对局服务会忽略 previous 参数，不能把当前候选当成上一手的评价依据。
        before = "legacy";
      }
    } catch (e) {
      if (signal.aborted || epoch !== engineEpoch) return;
      if (e instanceof ApiError && e.code === "record.stale") before = "stale";
    }
    // HTTP 等待期间，整谱可能已经通过 WS 补齐前一局面。
    if (!latest || signal.aborted || epoch !== engineEpoch) return;
    previous = latestBasis({ color: last.color, point: last.point, before });
    // 页面确认仍在当前请求后，补算才能成为后续评价或试下的依据。
    if (update({ ...latest, previous }) !== false && !signal.aborted
      && typeof before !== "string" && previous.before === before) {
      remember(priorKey, before);
    }
  }

  // 先送出首报。每个局面仅在缺少上一手报告时发一次快搜，与实时推荐一同取消。
  try {
    await streamHint(path, signal, raw => {
      if (signal.aborted || epoch !== engineEpoch || raw.move_count !== count) return;
      if (raw.engine_id && recentEngine !== raw.engine_id) {
        // 首报也携带实例标识，覆盖断线期间错过的切换通知。
        recent.clear();
        if (recentEngine) epoch = ++engineEpoch;
        recentEngine = raw.engine_id;
        if (last) previous = {color:last.color, point:last.point, before:"pending"};
      }
      // 版本只属于传输封套。历史中的实时报告不能误当成单次快搜。
      const hint = { ...raw };
      if ("record_version" in hint) delete hint.record_version;
      if ("id" in source && source.to_play != null && source.to_play !== hint.to_play) return;
      const selected = recent.get(key);
      // 重新开启时根估值、候选和归属取自相同的深报告。
      const report = selected && selected.to_play === hint.to_play && depth(selected) > depth(hint)
        ? { ...selected as HintData, retained: true } : hint;
      if (previous) previous = latestBasis(previous);
      // 例如当前形势有更高访问量时，未显示的浅报不能成为下一手的评价依据。
      if (update({ ...report, previous }) === false || signal.aborted) return;
      if (report===hint && hint.trace_id && /^[0-9a-f]{12}$/.test(hint.trace_id) && typeof requestAnimationFrame !== "undefined") {
        const id=hint.trace_id, accepted=performance.now()-requested;
        requestAnimationFrame(()=>{
          if (outerSignal.aborted || epoch!==engineEpoch) return;
          void command("/api/diagnostics/render",{id,accepted,paint:performance.now()-requested}).catch(()=>{});
        });
      }
      latest = report;
      remember(key, report);
      if (!pending && previous?.before === "pending") pending = evaluatePrevious();
    }, positionChanged, frame => {
      if (!first && streamEngine !== frame.engine_id) throw new ApiError("engine.exited", {});
      streamEngine = frame.engine_id;
      first = false;
      if (!record) {
        if (!validReport(frame, source.size) || frame.ownership?.length !== source.size ** 2)
          throw new ApiError("review.invalid_result", {});
        return;
      }
      const turn = count ? 3 - record.moves[count - 1].color : record.initial_player ?? 1;
      if (frame.record_version !== version || frame.move_count !== count || frame.to_play !== turn)
        throw new ApiError("record.stale", {});
      if (!validReport(frame, record.size) ||
          (frame.ownership && (frame.ownership.length !== record.size ** 2 ||
            frame.ownership.some(v => !Number.isFinite(v) || Math.abs(v) > 1))))
        throw new ApiError("review.invalid_result", {});
    });
    await pending;
  } catch (error) {
    // 流已失败时，上一手即使稍后成功，也没有可更新的有效首报。
    if (epoch === engineEpoch && recent.get(key) === latest) recent.delete(key);
    throw error;
  } finally {
    lifetime.abort();
  }
}
