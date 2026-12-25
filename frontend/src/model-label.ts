/** 只负责界面上的模型名称。请求、缓存及引擎身份仍用完整权重标识。 */
import { t } from "./i18n";

export function modelLabel(file?: string | null): string {
  if (typeof file !== "string") return t("model.unknown");
  const name = file.split(/[\\/]/).pop()?.toLowerCase() ?? "";
  if (/^(?:kata1-)?tf3-b11c768(?:-s\d+m-d\d+m)?(?:\.bin\.gz)?$/.test(name)) return t("model.tf3");
  if (name === "kata1-b18c384nbt.bin.gz") return t("model.classic");
  if (name === "g170e-b10c128.bin.gz") return t("model.lite");
  if (name === "lionffen_b6c64.txt.gz") return t("model.legacy");
  if (name === "b18c384nbt-humanv0.bin.gz") return t("model.human");
  return t("model.unknown");
}

export function analysisSource(file?: string | null, visits?: number | null): string {
  return [
    file ? t("model.source", { model: modelLabel(file) }) : "",
    visits && Number.isInteger(visits) && visits > 0 ? t("model.budget", { n: visits }) : "",
  ].filter(Boolean).join(" · ");
}
