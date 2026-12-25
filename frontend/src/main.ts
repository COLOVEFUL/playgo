/** 入口：页面骨架、简单路由、共享 UI 工具、语言切换编排。 */

import "./style.css";
import "./practice.css";
import "./layout.css";
import "./review.css";
import "./kit.css";
import "./board-scale.css";
import { boardScaleControl, collapseScale } from "./board-scale";
import { openKit } from "./kit-picker";
import { icon } from "./icons";
import { api, connectWs, disconnectWs, onWs } from "./api";
import { confirmExit } from "./exit";
import { initLang, lang, onLangChange, setLang, t } from "./i18n";
import type { EngineStatus, WsEvent } from "./types";
import { initMenu, refreshMenu, refreshResume } from "./screens/menu";
import { initPlay, currentGame, activatePlay, deactivatePlay, onGameEvent, reapplyPlay } from "./screens/play";
import { restoreGame, session } from "./session";
import { currentReview, hasReviewSource, initReview, activateReview, deactivateReview, reapplyReview } from "./screens/review";

// 语言须在首次渲染前就位（跟随浏览器 / localStorage）
initLang();
window.matchMedia("(max-width:1040px)").addEventListener("change", collapseScale);

// ── 骨架 ──
const app = document.getElementById("app")!;
app.innerHTML = `
  <header>
    <button class="logo" id="nav-home"><span class="badge">弈</span><span class="name">PlayGo</span><span class="sub">${t("app.tagline")}</span></button>
    <nav class="navigation">
      <button id="nav-desk"></button>
      <button id="nav-play" hidden></button>
      <button id="nav-review" hidden></button>
      <button id="nav-records"></button>
    </nav>
    <div class="spacer"></div>
    <span class="mode-chip" id="top-chip" style="display:none"></span>
    <button class="icon-btn" id="nav-kit">${icon("board")}<span></span></button>
    <button class="icon-btn" id="nav-lang" title="${t("app.lang_tip")}">EN</button>
    <button class="icon-btn" id="nav-exit" aria-haspopup="dialog">${icon("power")}<span></span></button>
  </header>
  <div id="save-notice" role="alert" hidden><span></span><button class="btn" id="retry-save"></button></div>
  <section class="screen" id="screen-menu"></section>
  <section class="screen" id="screen-play"></section>
  <section class="screen" id="screen-review"></section>
  <div class="overlay" id="overlay"><div class="dialog" id="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title" tabindex="-1"></div></div>
  <div id="toast"></div>
`;

/** 顶栏文案按当前语言刷新（语言切换时只改文本，不重建、监听器不丢）。 */
function updateHeader(): void {
  document.querySelector("#nav-home .sub")!.textContent = t("app.tagline");
  document.getElementById("nav-desk")!.textContent = t("nav.desk");
  document.getElementById("nav-play")!.textContent = t("nav.play");
  document.getElementById("nav-review")!.textContent = t("nav.review");
  document.getElementById("nav-records")!.textContent = t("menu.card_review");
  const kitButton = document.getElementById("nav-kit")!;
  document.querySelector("header .board-scale")?.remove();
  kitButton.before(boardScaleControl());
  kitButton.querySelector("span")!.textContent = t("kit.title");
  kitButton.title = t("kit.settings");
  kitButton.setAttribute("aria-label", t("kit.settings"));
  const langBtn = document.getElementById("nav-lang")!;
  langBtn.textContent = lang() === "zh" ? "EN" : "中";
  langBtn.title = t("app.lang_tip");
  const exit = document.getElementById("nav-exit")!;
  exit.querySelector("span")!.textContent = exit.title = t("nav.exit");
  exit.setAttribute("aria-label", exit.title);
  document.getElementById("nav-records")!.title = t("app.records_tip");
}

// ── 共享工具 ──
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

export function refreshNav(): void {
  const game = currentGame();
  const source = currentReview() ?? game?.review_source;
  const page = document.querySelector(".screen.active")?.id;
  const active = page === "screen-menu"
    ? (document.getElementById(page)?.classList.contains("library") ? "records" : "desk")
    : page?.slice(7);
  const play = document.getElementById("nav-play")!;
  play.hidden = active !== "play" && (!game || game.status === "ended") && !session?.paused;
  play.textContent = t(game?.takeover && game.status !== "ended" ? "nav.trial" : "nav.play");
  document.getElementById("nav-review")!.hidden = active !== "review" && (!source || !hasReviewSource(source.file));
  document.querySelectorAll(".navigation button").forEach(button => {
    if (button.id === "nav-" + active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

export function showScreen(name: "menu" | "play" | "review", focus?: "engine" | "records"): void {
  collapseScale();
  document.querySelectorAll<HTMLElement>(".screen").forEach((s) => s.classList.remove("active"));
  document.getElementById(`screen-${name}`)!.classList.add("active");
  if (name === "play") activatePlay();
  else deactivatePlay();
  if (name === "review") activateReview();
  else deactivateReview();
  if (name === "menu") {
    document.querySelector<HTMLElement>("#screen-menu .menu-main")!.scrollTop = 0;
    void refreshMenu(focus ?? "engine");
  }
  refreshNav();
}

export function fmtClock(sec: number, inByo: boolean): string {
  if (sec < 0) return "∞";
  const s = Math.max(0, Math.ceil(sec));
  if (inByo || s < 60) return `${s}`;
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export const LET = "ABCDEFGHJKLMNOPQRST";
export function coordName(point: number, size: number): string {
  const x = point % size;
  const y = Math.floor(point / size);
  return `${LET[x]}${size - y}`;
}

/** 从第 end 手往前，越过末尾停着，返回最近一次落子之前的手数。 */
export function beforeLastStone(moves: { point: number | null }[], end = moves.length): number {
  while (end > 0 && moves[end - 1].point === null) end--;
  return Math.max(0, end - 1);
}

// ── 路由 ──
document.getElementById("nav-home")!.addEventListener("click", () => showScreen("menu", "engine"));
document.getElementById("nav-records")!.addEventListener("click", () => showScreen("menu", "records"));
document.getElementById("nav-desk")!.onclick = () => showScreen("menu", "engine");
document.getElementById("nav-play")!.onclick = () => {
  const game = currentGame();
  if (game && game.status !== "ended") showScreen("play");
  else if (session?.paused) void restoreGame(document.getElementById("nav-play") as HTMLButtonElement);
};
document.getElementById("nav-review")!.onclick = () => {
  if (!document.getElementById("screen-review")!.classList.contains("active")) {
    document.getElementById("card-resume-review")!.click();
  }
};
window.addEventListener("review-loaded", () => { refreshNav(); refreshResume(); });
document.getElementById("nav-kit")!.addEventListener("click", openKit);
document.getElementById("nav-exit")!.onclick = () => confirmExit(session?.revision, finishExit);
document.getElementById("nav-lang")!.addEventListener("click", () => {
  setLang(lang() === "zh" ? "en" : "zh");
});

/** 退出响应和广播可能先后抵达。保留原有节点供在途回调收尾。 */
function finishExit(): void {
  if (app.hidden) return;
  disconnectWs();
  app.hidden = true;
  app.querySelector(".screen.active")?.classList.remove("active");
  deactivatePlay();
  deactivateReview();
  document.querySelectorAll<HTMLDialogElement>("dialog[open]").forEach(d => d.close());
  const notice = document.createElement("main");
  notice.id = "exit-screen";
  notice.tabIndex = -1;
  notice.innerHTML = `<span class="logo"><span class="badge">弈</span></span>
    <h1>${t("exit.done")}</h1><p>${t("exit.close_tab")}</p>`;
  document.body.append(notice);
  notice.focus();
}

// 语言切换：重建三屏并重放当前状态（棋局在后端，曲线历史等模块内保留）
onLangChange(() => {
  updateHeader();
  closeDialog();
  initMenu();
  initPlay();
  initReview();
  void refreshMenu();
  reapplyPlay();
  reapplyReview();
  refreshNav();
});

// ── 引擎状态（顶栏角标 + 全局事件） ──
export let engineStatus: EngineStatus | null = null;

/** 手动刷新状态后回写全局（import 绑定只读，经此更新） */
export function setEngineStatus(s: EngineStatus): void {
  engineStatus = s;
}

onWs((ev: WsEvent) => {
  switch (ev.type) {
    case "exiting":
      finishExit();
      return;
    case "engine":
    case "engine_restarted":
      engineStatus = ev.engine;
      refreshMenu();
      break;
    default:
      break;
  }
  onGameEvent(ev);
  if (ev.type === "state") refreshNav();
  if (ev.type === "state" || ev.type === "clocks") refreshResume();
});

// 初始拉取（成功后刷新菜单，启动早期没赶上预热广播时引擎面板也能渲染）
void api<EngineStatus>("/api/engines/status").then((s) => {
  engineStatus = s;
  void refreshMenu();
});

updateHeader();
initMenu();
initPlay();
initReview();
connectWs();
showScreen("menu");
