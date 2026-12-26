import { isScreen, viewOwner, showScreen, currentGame, syncMenuGame } from "./app/ports";
import { untilExit } from "./app/lifetime";
import { h, ref, shallowReactive } from "vue";
import { renderView } from "./ui/mount";
import SessionGuard from "./ui/SessionGuard.vue";
/** 未完局的版本随棋局变更，普通的秒级走时不改变版本。 */
import { api, command, ApiError, order } from "./api";
import { errPayloadText, errText, lang, t } from "./i18n";
import { coordName, fmtClock } from "./domain/format";
import { createGuard, closeDialog, toast } from "./ui/dialog";
import type {
  ClockView,
  GameReply,
  GameState,
  PausedGame,
  SessionInfo,
  SessionView,
  TrialSummary,
} from "./types";

export let session: SessionInfo | undefined;
let serverKnown = false;
type Action = "new" | "trial" | "restore" | "resumeTrial";
type Decision = { revision?: string; decision?: "suspend" | "discard" };

export function setSession(next?: SessionInfo): void {
  session = next;
  serverKnown = true;
  refreshSaveNotice();
}

export const notice = shallowReactive({ text: "", retry: false, busy: false });

function saveError() {
  return session?.trial_error === "trial.save_failed"
    ? session.trial_error
    : (session?.error ?? session?.trial_error);
}
export function refreshSaveNotice(): void {
  const error = saveError();
  notice.retry = !!session?.revision && (error === "recovery.save_failed" || error === "trial.save_failed");
  notice.text = !session?.revision
    ? serverKnown
      ? t("save.legacy")
      : ""
    : error
      ? errPayloadText({
          code: session.finishing && error === "recovery.save_failed" ? "recovery.result_pending" : error,
          args: {},
        })
      : "";
}

export async function retrySave(): Promise<void> {
  const next = session;
  if (!next?.revision || !notice.retry || notice.busy || untilExit.aborted) return;
  const error = saveError();
  notice.busy = true;
  try {
    const view = await command("/api/game/retry-save", { revision: next.revision });
    if (session?.revision !== next.revision) return;
    if (order.http(view)) setSession(view.session);
    const remaining = error === "trial.save_failed" ? view.session?.trial_error : view.session?.error;
    if (!remaining) toast(t("save.retry_ok"));
    else toast(errPayloadText({ code: remaining, args: {} }), true);
  } catch (e) {
    toast(errText(e), true);
  } finally {
    notice.busy = false;
  }
}

const guardClock = shallowReactive({ revision: "", text: "" });
export function updateGuardClock(game: GameState, revision?: string | null) {
  if (revision && revision === guardClock.revision) guardClock.text = gameClocks(game);
}

export function gameClocks(game: GameState): string {
  if (game.status === "scoring") return t("save.scoring");
  if (game.takeover) {
    if (session?.trial_error === "trial.save_failed") return t("trial.pending");
    return t(session?.trials ? "trial.active" : "save.active_trial");
  }
  if (game.clocks["1"].unlimited) return t("time.free_label");
  const remaining = (v: ClockView) =>
    fmtClock(v.display, v.in_byo) + (v.in_byo ? " " + t("save.byo", { n: v.byo_periods }) : "");
  return [
    t("save.timing"),
    t("stone.black") + " " + remaining(game.clocks["1"]),
    t("stone.white") + " " + remaining(game.clocks["2"]),
  ].join("  ·  ");
}

export function savedInfo(saved: PausedGame, showPhase = true): string {
  const date = new Date(saved.saved_at).toLocaleString(lang() === "zh" ? "zh-CN" : "en", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const phase =
    saved.status === "scoring"
      ? t("save.scoring")
      : t("save.turn", { color: t(saved.to_play === 1 ? "stone.black" : "stone.white") });
  return [
    t("board.lines", { n: saved.size }),
    t("save.move_count", { n: saved.move_count }),
    showPhase && phase,
    t("save.saved_at", { date }),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** 不把 REST 旧快照覆盖到 WS 先到的 AI 回复上。 */
export function acceptGame(game: GameReply, decision: Decision): void {
  if (
    session?.revision === decision.revision &&
    game.session &&
    order.http({ ...game, session: game.session })
  ) {
    syncMenuGame(game, game.session);
  } else if (currentGame()?.id !== game.id) {
    throw new ApiError("game.stale", {});
  }
}

// 交互期可能跨越组件重挂和会话更新。旧请求只解除自身版本的占用。
export const suspendingGames = shallowReactive(new Set<string>());
export async function suspendGame(revision: string): Promise<void> {
  if (untilExit.aborted || !revision || session?.revision !== revision || suspendingGames.has(revision))
    return;
  suspendingGames.add(revision);
  const current = viewOwner();
  try {
    const view = await command("/api/game/suspend", { revision });
    if (session.revision === revision && order.http(view)) syncMenuGame(null, view.session);
    if (current() && session?.revision === view.session?.revision) {
      showScreen("menu");
      toast(t("save.done"));
    }
  } catch (e) {
    if (isScreen("play") && session?.revision === revision) toast(errText(e), true);
  } finally {
    suspendingGames.delete(revision);
  }
}

// 顶栏与棋桌共享同一笔恢复，两个入口在 Vue 刷新前的连点也只提交一次。
export const restoringGame = ref(false);
export async function restoreGame(): Promise<void> {
  if (untilExit.aborted || !session?.paused || restoringGame.value) return;
  restoringGame.value = true;
  const current = viewOwner();
  try {
    const decision = await protect("restore");
    if (!decision || !current()) return;
    const game = await command("/api/game/restore", decision);
    acceptGame(game, decision);
    if (!current()) return;
    closeDialog();
    showScreen("play");
  } catch (e) {
    if (current()) toast(errText(e), true);
  } finally {
    restoringGame.value = false;
  }
}

export function trialInfo(trial: TrialSummary, active?: GameState): string {
  // 保存失败时活动盘可能比磁盘上的摘要多走几手，仍应以当前棋盘为准。
  const n = active ? active.moves.length : trial.move_count;
  const point = active ? active.last_move : trial.last_move;
  const phase = active?.status ?? trial.status;
  return [
    t("board.lines", { n: trial.size }),
    t("trial.moves", { from: trial.source_move, n }),
    n > 0 &&
      point !== undefined &&
      t("trial.last", {
        move: point === null ? t("play.passed") : coordName(point, trial.size),
      }),
    phase === "ended" ? t("trial.ended") : phase === "scoring" ? t("save.scoring") : "",
    t("menu.vs", trial.names),
  ]
    .filter(Boolean)
    .join(" · ");
}

export const restoringTrial = ref<string | null>(null);

export async function restoreTrial(trial: TrialSummary | undefined): Promise<void> {
  if (untilExit.aborted || restoringTrial.value || !trial) return;
  if (currentGame()?.id === trial.id) {
    showScreen("play");
    return;
  }
  restoringTrial.value = trial.id;
  const current = viewOwner();
  try {
    const decision = await protect("resumeTrial");
    if (!decision || !current()) return;
    const game = await command("/api/session/trial", { ...decision, id: trial.id });
    acceptGame(game, decision);
    if (!current()) return;
    showScreen("play");
  } catch (e) {
    if (current()) toast(errText(e), true);
  } finally {
    restoringTrial.value = null;
  }
}

/** 唯一的替换确认入口。记住弹窗打开时的版本，不能用后续 WS 版本重新签发确认。 */
export async function protect(kind: Action): Promise<Decision | null> {
  if (untilExit.aborted) return null;
  if (!serverKnown) {
    const fallback = await api<SessionView>("/api/state");
    if (!serverKnown && order.http(fallback)) syncMenuGame(fallback.game, fallback.session);
  }
  // 旧服务没有原子替换能力；一次空盘查询也不能证明提交时仍为空盘。
  if (!session?.revision) throw new Error(t("save.legacy"));
  if (session.finishing) {
    throw new ApiError(
      session.error === "recovery.result_invalid" ? "recovery.result_invalid" : "recovery.result_pending",
      {},
    );
  }
  const version = session.revision;
  const game = currentGame();
  // 自动保存由服务端承诺。旧服务没有 trials 字段时保留放弃确认，避免静默丢失。
  const active = game && game.status !== "ended" && !(game.takeover && session.trials) ? game : null;
  const paused = session?.paused;
  if (!active && !(paused && kind === "new")) return { revision: version };
  if (document.getElementById("session-guard")) return null;

  const saveTrial = (kind === "trial" || kind === "resumeTrial") && !!active && !active.takeover;
  const onlyTrial = !!active?.takeover && (kind !== "new" || !paused);
  const title = saveTrial ? t("save.trial_title") : onlyTrial ? t("save.exit_title") : t("save.protect");
  const dialog = createGuard("session-guard", "guard-title");
  dialog.dataset.revision = version;
  guardClock.revision = version;
  guardClock.text = active ? gameClocks(active) : "";
  const choice = await new Promise<string>((resolve) => {
    renderView(
      h(SessionGuard, {
        clock: guardClock,
        savedInfo,
        title,
        active,
        paused,
        kind,
        saveTrial,
        onlyTrial,
        finish: (value: string) => dialog.close(value),
      }),
      dialog,
    );
    dialog.onclose = () => {
      guardClock.revision = "";
      renderView(null, dialog);
      dialog.remove();
      resolve(dialog.returnValue);
    };
    document.body.append(dialog);
    dialog.showModal();
  });
  if (!choice || untilExit.aborted) return null;
  if (session?.revision !== version) throw new ApiError("game.stale", {});
  if (choice === "return") {
    closeDialog();
    if (active) showScreen("play");
    else await restoreGame();
    return null;
  }
  return { revision: version, decision: choice === "suspend" ? "suspend" : "discard" };
}
