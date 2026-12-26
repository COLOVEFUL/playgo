import { untilExit } from "../app/lifetime";
import { h, shallowReactive, type Component } from "vue";
import { renderView } from "./mount";
export const message = shallowReactive({ text: "", error: false, visible: false });
let toastTimer = 0;
untilExit.addEventListener("abort", () => clearTimeout(toastTimer), { once: true });
export function toast(msg: string, isError = false): void {
  if (untilExit.aborted) return;
  Object.assign(message, { text: msg, error: isError, visible: true });
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(
    () => {
      message.visible = false;
    },
    isError ? 4200 : 2400,
  );
}

let restoreFocus: HTMLElement | null = null;
export function showDialog(component: Component, props: Record<string, unknown> = {}): HTMLElement {
  if (!document.getElementById("overlay")!.classList.contains("show")) {
    restoreFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  }
  document.getElementById("overlay")!.classList.add("show");
  const d = document.getElementById("dialog")!;
  renderView(null, d);
  renderView(h(component, props), d);
  const title = d.querySelector("h2");
  if (title) title.id = "dialog-title";
  d.scrollTop = 0;
  // 长开局窗优先聚焦顶部的可用预设，旧服务无预设时聚焦标题。认输仍默认取消。
  const preset = d.querySelector<HTMLButtonElement>("#preset-small");
  if (title) title.tabIndex = -1;
  const first = preset
    ? preset.disabled
      ? title
      : preset
    : d.querySelector<HTMLElement>("#dlg-cancel, [autofocus], #dlg-review, #dlg-close");
  (first ?? d).focus();
  return d;
}
export function closeDialog(): void {
  const dialog = document.getElementById("dialog");
  if (!dialog) return;
  renderView(null, dialog);
  document.getElementById("overlay")!.classList.remove("show");
  if (restoreFocus?.isConnected) restoreFocus.focus({ preventScroll: true });
  restoreFocus = null;
}

document.addEventListener(
  "keydown",
  (event) => {
    const dialog = document.querySelector<HTMLElement>("#overlay.show #dialog");
    if (!dialog || document.querySelector("dialog[open]")) return;
    event.stopPropagation();
    if (event.key === "Escape") {
      event.preventDefault();
      closeDialog();
    }
    if (event.key !== "Tab") return;
    const items = [...dialog.querySelectorAll<HTMLElement>("button, input, select, summary")].filter(
      (e) => !e.matches(":disabled") && e.getClientRects().length,
    );
    const i = items.indexOf(document.activeElement as HTMLElement);
    if (i < 0 || (event.shiftKey ? i === 0 : i === items.length - 1)) {
      event.preventDefault();
      items[event.shiftKey ? items.length - 1 : 0]?.focus();
    }
  },
  { capture: true, signal: untilExit },
);

/** 原生保护窗可以覆盖已有弹层，浏览器负责焦点陷阱和返回入口。 */
export function createGuard(id: string, title: string, description?: string) {
  const dialog = document.createElement("dialog");
  dialog.id = id;
  dialog.className = "dialog guard";
  dialog.setAttribute("aria-labelledby", title);
  if (description) dialog.setAttribute("aria-describedby", description);
  return dialog;
}
