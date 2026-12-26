import { createGuard } from "./ui/dialog";
import { h, shallowReactive } from "vue";
import { renderView } from "./ui/mount";
import ExitConfirmation from "./ui/ExitConfirmation.vue";
/** 全局退出确认。打开时固定会话版本，避免替其他页面的新局确认。 */
import { command, ApiError } from "./api";
import { errText, t } from "./i18n";

export function confirmExit(revision: string | undefined, onExit: () => void): void {
  if (document.querySelector("dialog[open]")) return;
  const modal = createGuard("exit-dialog", "exit-title", "exit-detail");
  const state = shallowReactive({ busy: false, error: "", retry: true });
  renderView(h(ExitConfirmation, { state, cancel: () => modal.close(), confirm: submit }), modal);
  modal.onclose = () => {
    renderView(null, modal);
    modal.remove();
  };
  modal.oncancel = (event) => {
    if (state.busy) event.preventDefault();
  };
  async function submit() {
    if (!modal.open || state.busy || !state.retry) return;
    state.busy = true;
    state.error = "";
    try {
      if (!revision) throw new ApiError("app.exit_unavailable", {});
      const reply = await command("/api/app/exit", { revision }, AbortSignal.timeout(10000));
      if (reply.exiting !== true) throw new Error();
      onExit();
    } catch (e) {
      if (!modal.open) return;
      const code = e instanceof ApiError ? e.code : "";
      state.error = code === "download.busy" ? t("exit.download") : code ? errText(e) : t("exit.unknown");
      // 过期的确认不能自动改用最新局面重试。
      state.retry = !["game.stale", "app.exit_unavailable", "app.exit_forbidden"].includes(code);
      state.busy = false;
    }
  }
  document.body.append(modal);
  modal.showModal();
}
