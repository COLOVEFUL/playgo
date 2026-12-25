import type { EngineStatus, GameState, SessionInfo } from "../types";

interface Navigation {
  showScreen(name: "menu" | "play" | "review", focus?: "engine" | "records"): void;
  refreshNav(): void;
  currentGame(): GameState | null;
  syncMenuGame(game: GameState | null, info?: SessionInfo): void;
}

export let showScreen: Navigation["showScreen"];
export let refreshNav: Navigation["refreshNav"];
export let currentGame: Navigation["currentGame"];
export let syncMenuGame: Navigation["syncMenuGame"];

export function connectNavigation(ports: Navigation): void {
  ({ showScreen, refreshNav, currentGame, syncMenuGame } = ports);
}

export let engineStatus: EngineStatus | null = null;

/** 手动刷新状态后回写全局（import 绑定只读，经此更新） */
export function setEngineStatus(s: EngineStatus): void {
  engineStatus = s;
}

// 响应可以更新受版本保护的本机事实，跳转和弹窗则只属于发起它的那次导航。
let navigation = Symbol();
export function nextView() {
  navigation = Symbol();
}
export function viewOwner(): () => boolean {
  const source = navigation;
  return () => source === navigation;
}
