import { shallowReactive } from "vue";
import { untilExit } from "./lifetime";
import type { EngineStatus, GameState, SessionInfo } from "../types";

export type Screen = "menu" | "play" | "review";
export const navigation = shallowReactive({
  screen: "menu" as Screen,
  canPlay: false,
  canReview: false,
  trial: false,
});
export function isScreen(screen: Screen) {
  return !untilExit.aborted && navigation.screen === screen;
}

interface Navigation {
  finishExit(): void;
  showScreen(name: Screen, focus?: "engine" | "records"): void;
  refreshNav(): void;
  currentGame(): GameState | null;
  syncMenuGame(game: GameState | null, info?: SessionInfo): void;
}

export let finishExit: Navigation["finishExit"];
export let showScreen: Navigation["showScreen"];
export let refreshNav: Navigation["refreshNav"];
export let currentGame: Navigation["currentGame"];
export let syncMenuGame: Navigation["syncMenuGame"];

export function connectNavigation(ports: Navigation): void {
  ({ finishExit, showScreen, refreshNav, currentGame, syncMenuGame } = ports);
}

export let engineStatus: EngineStatus | null = null;

/** 手动刷新状态后回写全局（import 绑定只读，经此更新） */
export function setEngineStatus(s: EngineStatus): void {
  engineStatus = s;
}

// 响应可以更新受版本保护的本机事实，跳转和弹窗则只属于发起它的那次导航。
let viewToken = Symbol();
export function nextView() {
  viewToken = Symbol();
}
export function viewOwner(): () => boolean {
  const source = viewToken;
  return () => source === viewToken;
}
