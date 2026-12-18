/** 推荐行和上一手共用本次搜索的根胜率，只补算缺失的落子前局面。 */
import { api, onWs, streamHint } from "./api";
import type { GameState, HintData, HintPosition, PositionHints, RecordDetail } from "./types";

type Source = GameState | RecordDetail;
type Previous = NonNullable<PositionHints["previous"]>;

// 只用来评价已落子的上一手，绝不拿旧报告代替新局面的连续搜索。
const recent = new Map<string, HintPosition>();
onWs(event => {
  if (event.type === "engine" || event.type === "engine_restarted") recent.clear();
});

function prefixKey(source: Source, count: number): string {
  const id = "id" in source ? source.id : [source.file, source.initial_player, source.initial_stones];
  return JSON.stringify([id, source.size, source.komi,
    source.moves.slice(0, count).map(m => [m.color, m.point])]);
}

function remember(key: string, position: HintPosition): void {
  recent.delete(key);
  recent.set(key, position);
  if (recent.size > 32) recent.delete(recent.keys().next().value!);
}

/** 接管时保留原谱已显示的评价依据，点击一选试下后仍能认出当时的一选。 */
export function carryReviewHints(record: RecordDetail, trial: GameState): void {
  const start = trial.review_source;
  if (!start || start.file !== record.file || trial.size !== record.size || trial.komi !== record.komi
    || start.moves > trial.moves.length || start.moves > record.moves.length) return;
  if (trial.moves.slice(0, start.moves).some((m, i) =>
    m.color !== record.moves[i].color || m.point !== record.moves[i].point)) return;
  // 按钮接管时上一手在原谱内，点棋盘接管时第一手试下刚刚落在接管点之后。
  for (let n = Math.max(0, start.moves - 1); n <= start.moves; n++) {
    const hint = recent.get(prefixKey(record, n));
    if (hint) remember(prefixKey(trial, n), hint);
  }
}

export async function streamPositionHints(
  source: Source, count: number, signal: AbortSignal, update: (hint: PositionHints) => void,
): Promise<void> {
  const file = "file" in source ? encodeURIComponent(source.file) : null;
  const path = file === null ? "/api/game/hint/stream"
    : `/api/review/hint/stream?file=${file}&moves=${count}`;
  const key = prefixKey(source, count);
  const last = source.moves[count - 1];
  const priorKey = last ? prefixKey(source, count - 1) : "";
  const cached = recent.get(priorKey);
  // 整谱已经给出一选的两项估计时，复用它，避免用额外的低预算快搜替换深度复盘。
  const prior = "file" in source ? source.analysis?.positions[count - 1] : undefined;
  let previous: Previous | undefined = last && {
    color: last.color, point: last.point,
    before: cached?.to_play === last.color ? cached
      : prior?.n === count - 1 && prior.best?.score_lead_black != null && prior.best.winrate_black != null
        ? prior : "pending",
  };
  let latest: HintData;
  let pending: Promise<void> | undefined;

  async function evaluatePrevious(): Promise<void> {
    const url = file === null ? "/api/game/hint?previous=true"
      : `/api/review/hint?file=${file}&moves=${count - 1}`;
    let before: Previous["before"] = "failed";
    try {
      const result = await api<HintPosition | null>(url, undefined, signal);
      if (signal.aborted) return;
      if (result?.move_count === count - 1 && result.to_play === last.color) {
        before = result;
        remember(priorKey, result);
      } else if (file === null && result?.move_count === count) {
        // 旧版对局服务会忽略 previous 参数，不能把当前候选当成上一手的评价依据。
        before = "legacy";
      }
    } catch {
      if (signal.aborted) return;
    }
    previous = { color: last.color, point: last.point, before };
    update({ ...latest, previous });
  }

  // 先送出首报。每个局面仅在缺少上一手报告时发一次快搜，与实时推荐一同取消。
  await streamHint(path, signal, hint => {
    if (signal.aborted || hint.move_count !== count) return;
    latest = hint;
    remember(key, hint);
    update({ ...hint, previous });
    if (!pending && previous?.before === "pending") pending = evaluatePrevious();
  });
  await pending;
}
