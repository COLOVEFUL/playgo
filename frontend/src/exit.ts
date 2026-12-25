/** 全局退出确认。打开时固定会话版本，避免替其他页面的新局确认。 */
import { api, ApiError } from "./api";
import { errText, t } from "./i18n";
import type { ExitReply } from "./types";

export function confirmExit(revision: string | undefined, onExit: () => void): void {
  if (document.querySelector("dialog[open]")) return;
  const modal = document.createElement("dialog");
  modal.id = "exit-dialog";
  modal.className = "dialog guard";
  modal.setAttribute("aria-labelledby", "exit-title");
  modal.setAttribute("aria-describedby", "exit-detail");
  modal.innerHTML = `<h2 id="exit-title">${t("exit.title")}</h2>
    <p class="body" id="exit-detail">${t("exit.detail")}</p>
    <p role="alert"></p>
    <div class="actions">
      <button id="exit-cancel" class="btn" autofocus>${t("ng.cancel")}</button>
      <button id="exit-confirm" class="btn">${t("nav.exit")}</button>
    </div>`;
  const cancel = modal.querySelector<HTMLButtonElement>("#exit-cancel")!;
  const confirm = modal.querySelector<HTMLButtonElement>("#exit-confirm")!;
  const error = modal.querySelector<HTMLElement>('[role="alert"]')!;
  modal.onclose = () => modal.remove();
  modal.oncancel = event => { if (cancel.disabled) event.preventDefault(); };
  cancel.onclick = () => modal.close();
  confirm.onclick = async () => {
    if (confirm.disabled) return;
    cancel.disabled = confirm.disabled = true;
    confirm.textContent = t("exit.busy");
    error.textContent = "";
    try {
      if (!revision) throw new ApiError("app.exit_unavailable", {});
      const reply = await api<ExitReply>("/api/app/exit", { revision }, AbortSignal.timeout(10000));
      if (reply.exiting !== true) throw new Error();
      onExit();
    } catch (e) {
      if (!modal.open) return;
      const code = e instanceof ApiError ? e.code : "";
      error.textContent = code === "download.busy" ? t("exit.download")
        : code ? errText(e) : t("exit.unknown");
      // 过期的确认不能自动改用最新局面重试。
      confirm.hidden = ["game.stale", "app.exit_unavailable", "app.exit_forbidden"].includes(code);
      confirm.textContent = t("nav.exit");
      cancel.disabled = confirm.disabled = false;
      cancel.focus();
    }
  };
  document.body.append(modal);
  modal.showModal();
}
