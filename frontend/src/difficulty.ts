/** 段级位文案与实际运行参数；保持菜单、对局页一致。 */
import { t } from "./i18n";
import { modelLabel } from "./model-label";
import type { EngineStatus, GameState } from "./types";

/** 默认优先采用对应段级位的 Human SL。旧服务也能接受显式的 human。 */
export function defaultAiStyle(status: EngineStatus): GameState["ai_style"] {
  return status.default_ai_style ?? (status.human_sl.installed ? "human" : "rank");
}

export function difficultyLabel(id: string, style = "human"): string {
  const rank = ({ easy: "15k", medium: "1d", hard: "max" } as Record<string, string>)[id] ?? id;
  if (rank === "max") return t("diff.max");
  const suffix = t(style === "rank" ? "diff.estimate" : "diff.target");
  if (/^([1-9]|1[0-9]|20)k$/.test(rank)) return t("diff.kyu", { n: parseInt(rank), suffix });
  if (/^[1-9]d$/.test(rank)) return t("diff.dan", { n: parseInt(rank), suffix });
  return rank;
}

export function difficultyDetails(id: string, status: EngineStatus | null, style = "human"): string {
  const engine = status?.engine;
  if (!engine) return t("diff.pending");
  const preset = status?.difficulties.find((x) => x.id === id);
  const visits = id !== "max" && style === "rank" ? 1 : preset ? (engine.gpu ? preset.visits : preset.cpu_visits) : "—";
  const scale = engine.model.match(/(?:tf\d+-)?b\d+c\d+(?:nbt)?/)?.[0] ?? "—";
  const main = t("diff.engine_details", {
    backend: engine.backend, model: modelLabel(engine.model), scale,
    budget: visits === 1 ? "1 visit" : `${visits} visits`,
  });
  if (id === "max") return `${t("diff.max_note")} ${main}`;
  if (style === "rank") {
    return `${t(status?.default_ai_style ? "diff.quick_note" : "diff.legacy_quick")} ${main}`;
  }
  return `${t("diff.human_details", {
    rank: id.toUpperCase(), model: t("model.human"),
  })} ${main}`;
}

export function difficultySummary(id: string, status: EngineStatus | null, style = "human"): string {
  if (!status?.engine) return t("diff.pending");
  const preset = status.difficulties.find((x) => x.id === id);
  const visits = id !== "max" && style === "rank" ? 1 : preset ? (status.engine.gpu ? preset.visits : preset.cpu_visits) : "—";
  return t(id === "max" ? "diff.active_max" : style === "rank" ? "diff.active_quick" : "diff.active_human", {
    rank: id.toUpperCase(), model: modelLabel(status.engine.model),
    backend: status.engine.backend, visits,
  });
}
