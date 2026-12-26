import { navigation, nextView, connectNavigation, setEngineStatus } from "./ports";
/** 入口：页面骨架、简单路由、共享 UI 工具、语言切换编排。 */

import "../style.css";
import "../practice.css";
import "../layout.css";
import "../review.css";
import "../kit.css";
import "../board-scale.css";
import { collapseScale } from "../board-scale";
import { leaveImportView } from "../record-import";
import { createApp, nextTick, shallowReactive } from "vue";
import Shell from "./Shell.vue";
import { endInteraction, untilExit } from "./lifetime";
import { releaseViews } from "../ui/mount";
import { api, connectWs, disconnectWs, onWs } from "../api";
import { initLang, onLangChange } from "../i18n";
import type { EngineStatus, WsEvent } from "../types";
import { deactivateMenu, refreshMenu, refreshResume } from "../screens/menu";
import {
  syncMenuGame,
  currentGame,
  activatePlay,
  deactivatePlay,
  onGameEvent,
  reapplyPlay,
} from "../screens/play";
import { session } from "../session";
import { currentReview, hasReviewSource, activateReview, deactivateReview } from "../screens/review";

import { closeDialog } from "../ui/dialog";

// 语言须在首次渲染前就位（跟随浏览器 / localStorage）
initLang();
window.matchMedia("(max-width:1040px)").addEventListener("change", collapseScale, { signal: untilExit });

// ── 骨架 ──
connectNavigation({ finishExit, showScreen, refreshNav, currentGame, syncMenuGame });
const state = shallowReactive({ generation: 0, exited: false });
createApp(Shell, { state }).mount("#app");

function refreshNav(): void {
  const game = currentGame();
  const source = currentReview() ?? game?.review_source;
  navigation.canPlay = (!!game && game.status !== "ended") || !!session?.paused;
  navigation.trial = !!game?.takeover && game.status !== "ended";
  navigation.canReview = !!source && hasReviewSource(source.file);
}

function showScreen(name: "menu" | "play" | "review", focus?: "engine" | "records"): void {
  if (state.exited) return;
  nextView();
  if (navigation.screen !== name) leaveImportView();
  collapseScale();
  navigation.screen = name;
  if (name === "play") activatePlay();
  else deactivatePlay();
  if (name === "review") activateReview();
  else deactivateReview();
  deactivateMenu();
  if (name === "menu") {
    document.querySelector<HTMLElement>("#screen-menu .menu-main")!.scrollTop = 0;
    void refreshMenu(focus ?? "engine");
  }
  refreshNav();
}

window.addEventListener(
  "review-loaded",
  () => {
    refreshNav();
    refreshResume();
  },
  { signal: untilExit },
);
/** 同一窗口只处理第一次确认，后续广播和请求收尾不再操作页面。 */
function finishExit(): void {
  if (state.exited) return;
  state.exited = true;
  nextView();
  leaveImportView();
  endInteraction();
  disconnectWs();
  deactivateMenu();
  deactivatePlay();
  deactivateReview();
  closeDialog();
  for (const modal of document.querySelectorAll("dialog")) {
    modal.close();
    modal.remove();
  }
  releaseViews();
  void nextTick(() => document.getElementById("exit-screen")?.focus());
}

// 语言切换：重建三屏并重放当前状态（棋局在后端，曲线历史等模块内保留）
const stopLanguage = onLangChange(() => {
  nextView();
  leaveImportView();
  closeDialog();
  const generation = ++state.generation;
  void nextTick(() => {
    if (generation !== state.generation || state.exited) return;
    void refreshMenu();
    reapplyPlay();
    refreshNav();
  });
});
untilExit.addEventListener("abort", stopLanguage, { once: true });

// ── 引擎状态（顶栏角标 + 全局事件） ──
onWs((ev: WsEvent) => {
  switch (ev.type) {
    case "exiting":
      finishExit();
      return;
    case "engine":
    case "engine_restarted":
      setEngineStatus(ev.engine);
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
void api<EngineStatus>("/api/engines/status")
  .then((s) => {
    if (state.exited) return;
    setEngineStatus(s);
    void refreshMenu();
  })
  .catch(() => {
    /* 首次读取失败可由引擎广播补齐 */
  });

connectWs();
showScreen("menu");
