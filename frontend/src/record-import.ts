import { computed, shallowRef } from "vue";
import { untilExit } from "./app/lifetime";
import { versionHeaders } from "./build";
/** 棋谱库与复盘共用本地棋谱导入，原始字节直接发送至本机服务。 */
import { ApiError, responseError } from "./api";
import { errText, t } from "./i18n";
import { toast } from "./ui/dialog";
import { showScreen } from "./app/ports";

// 仅发起此次导入的视图可以跳转或报错。已经送到服务的写操作仍正常结束。
const pending = shallowRef<{ active: () => boolean } | null>(null);
export const importing = computed(() => pending.value !== null);
export function leaveImportView(owner?: () => boolean): void {
  if (!owner || pending.value?.active === owner) pending.value = null;
}

export async function importRecord(file: File, active: () => boolean) {
  if (untilExit.aborted || importing.value || !active()) return;
  const id = (pending.value = { active });
  const ownsView = () => pending.value === id && active();
  try {
    if (file.size > 2 * 1024 * 1024) throw new ApiError("record.too_large", { max_mb: 2 });
    const type = file.name.toLowerCase().endsWith(".sgf")
      ? "application/x-go-sgf"
      : "application/octet-stream";
    const response = await fetch(`/api/records/import?filename=${encodeURIComponent(file.name)}`, {
      method: "POST",
      signal: untilExit,
      headers: { ...versionHeaders, "Content-Type": type },
      body: file,
    });
    if (!response.ok) await responseError(response, "/api/records/import");
    const result = await response.json();
    if (!ownsView()) return;
    window.dispatchEvent(new CustomEvent("open-review", { detail: result.file }));
    showScreen("review");
    toast(t("rec.imported"));
  } catch (error) {
    if (ownsView()) toast(errText(error), true);
  } finally {
    if (pending.value === id) leaveImportView();
  }
}
