let toastTimer = 0;
export function toast(msg: string, isError = false): void {
  const el = document.getElementById("toast")!;
  el.textContent = msg;
  el.className = `show${isError ? " error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => (el.className = ""), isError ? 4200 : 2400);
}

let restoreFocus: HTMLElement | null = null;
export function showDialog(html: string): HTMLElement {
  if (!document.getElementById("overlay")!.classList.contains("show")) {
    restoreFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  }
  document.getElementById("overlay")!.classList.add("show");
  const d = document.getElementById("dialog")!;
  d.innerHTML = html;
  const title = d.querySelector("h2");
  if (title) title.id = "dialog-title";
  d.scrollTop = 0;
  // 长开局窗优先聚焦顶部的可用预设，旧服务无预设时聚焦标题。认输仍默认取消。
  const preset = d.querySelector<HTMLButtonElement>("#preset-small");
  if (title) title.tabIndex = -1;
  const first = preset ? (preset.disabled ? title : preset)
    : d.querySelector<HTMLElement>("#dlg-cancel, [autofocus], #dlg-review, #dlg-close");
  (first ?? d).focus();
  return d;
}
export function closeDialog(): void {
  document.getElementById("overlay")!.classList.remove("show");
  if (restoreFocus?.isConnected) restoreFocus.focus({ preventScroll: true });
  restoreFocus = null;
}

document.addEventListener("keydown", event => {
  const dialog = document.querySelector<HTMLElement>("#overlay.show #dialog");
  if (!dialog || document.querySelector("dialog[open]")) return;
  event.stopPropagation();
  if (event.key === "Escape") { event.preventDefault(); closeDialog(); }
  if (event.key !== "Tab") return;
  const items = [...dialog.querySelectorAll<HTMLElement>("button, input, select, summary")]
    .filter(e => !e.matches(":disabled") && e.getClientRects().length);
  const i = items.indexOf(document.activeElement as HTMLElement);
  if (i < 0 || (event.shiftKey ? i === 0 : i === items.length - 1)) {
    event.preventDefault();
    items[event.shiftKey ? items.length - 1 : 0]?.focus();
  }
}, true);

/** 外部棋谱的姓名/结果只显示为文字，不能成为HTML标签或属性。 */
export function escapeHtml(text: string): string {
  const entities: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return text.replace(/[&<>"']/g, (char) => entities[char]);
}
