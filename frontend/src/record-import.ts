import { versionHeaders } from "./build";
/** 棋谱库与复盘共用本地棋谱导入，原始字节直接发送至本机服务。 */
import { ApiError, responseError } from "./api";
import { errText, t } from "./i18n";
import { toast } from "./ui/dialog";
import { showScreen } from "./app/ports";

// 仅发起此次导入的视图可以跳转或报错。已经送到服务的写操作仍正常结束。
let pending: symbol | null = null;
export function leaveImportView(): void {
  if (pending === null) return;
  pending = null;
  updateImportButtons();
}

function updateImportButtons(): void {
  const importing = pending !== null;
  document.querySelectorAll<HTMLButtonElement>("[data-record-import]").forEach((button) => {
    button.disabled = importing;
    (button.querySelector("span") ?? button).textContent = t(importing ? "rec.importing" : "rec.import");
  });
}

export function bindRecordImport(button: HTMLButtonElement, input: HTMLInputElement): void {
  input.accept = ".sgf,.gib,.ngf,.ugf,.ugi,application/x-go-sgf";
  updateImportButtons();
  button.addEventListener("click", () => input.click());
  input.addEventListener("change", async () => {
    const file = input.files?.[0];
    input.value = ""; // 同一文件失败后可重新选择
    if (!file || pending || !input.closest(".screen.active") || !button.isConnected) return;
    const id = (pending = Symbol());
    const ownsView = () =>
      pending === id && input.isConnected && button.isConnected && !!input.closest(".screen.active");
    updateImportButtons();
    try {
      if (file.size > 2 * 1024 * 1024) throw new ApiError("record.too_large", { max_mb: 2 });
      const type = file.name.toLowerCase().endsWith(".sgf")
        ? "application/x-go-sgf"
        : "application/octet-stream";
      const response = await fetch(`/api/records/import?filename=${encodeURIComponent(file.name)}`, {
        method: "POST",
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
      if (pending === id) leaveImportView();
    }
  });
}
