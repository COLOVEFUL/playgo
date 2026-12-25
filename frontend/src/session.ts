import { createApp } from "vue";
import SessionGuard from "./ui/SessionGuard.vue";
/** 未完局的版本随棋局变更，普通的秒级走时不改变版本。 */
import { api, command, ApiError, order } from "./api";
import { errPayloadText, errText, lang, t } from "./i18n";
import { coordName, fmtClock } from "./domain/format";
import { closeDialog, toast } from "./ui/dialog";
import { viewOwner, showScreen } from "./app/ports";
import { currentGame, syncMenuGame } from "./app/ports";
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

export function refreshSaveNotice(): void {
  const next = session;
  const bar = document.getElementById("save-notice")!;
  if (!next?.revision) {
    bar.hidden = !serverKnown;
    bar.querySelector("span")!.textContent = t("save.legacy");
    bar.querySelector("button")!.hidden = true;
    return;
  }
  const error =
    next.trial_error === "trial.save_failed" ? next.trial_error : (next.error ?? next.trial_error);
  bar.hidden = !error;
  if (!error) return;
  const btn = bar.querySelector("button")!;
  bar.querySelector("span")!.textContent = errPayloadText({
    code: next.finishing && error === "recovery.save_failed" ? "recovery.result_pending" : error,
    args: {},
  });
  btn.hidden = error !== "recovery.save_failed" && error !== "trial.save_failed";
  btn.textContent = t("save.retry");
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      const view = await command("/api/game/retry-save", { revision: next.revision });
      if (session?.revision === next.revision && order.http(view)) setSession(view.session);
      const remaining = error === "trial.save_failed" ? view.session?.trial_error : view.session?.error;
      if (!remaining) toast(t("save.retry_ok"));
      else toast(errPayloadText({ code: remaining, args: {} }), true);
    } catch (e) {
      toast(errText(e), true);
    } finally {
      btn.disabled = false;
    }
  };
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

export async function suspendGame(btn: HTMLButtonElement): Promise<void> {
  if (btn.disabled || !session) return;
  const revision = session.revision;
  btn.disabled = true;
  const current = viewOwner();
  try {
    const view = await command("/api/game/suspend", { revision });
    if (session.revision === revision && order.http(view)) syncMenuGame(null, view.session);
    if (current() && session?.revision === view.session?.revision) {
      showScreen("menu");
      toast(t("save.done"));
    }
  } catch (e) {
    if (current()) toast(errText(e), true);
  } finally {
    btn.disabled = false;
  }
}

export async function restoreGame(btn?: HTMLButtonElement): Promise<void> {
  if (!session?.paused || btn?.disabled) return;
  if (btn) btn.disabled = true;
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
    if (btn) btn.disabled = false;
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

export let restoringTrial: string | null = null;

export async function restoreTrial(trial: TrialSummary, button: HTMLButtonElement): Promise<void> {
  if (restoringTrial || button.disabled) return;
  if (currentGame()?.id === trial.id) {
    showScreen("play");
    return;
  }
  restoringTrial = trial.id;
  button.disabled = true;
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
    restoringTrial = null;
    button.disabled = false;
  }
}

/** 唯一的替换确认入口。记住弹窗打开时的版本，不能用后续 WS 版本重新签发确认。 */
export async function protect(kind: Action): Promise<Decision | null> {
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
  const dialog = document.createElement("dialog");
  dialog.id = "session-guard";
  dialog.className = "dialog guard";
  dialog.setAttribute("aria-labelledby", "guard-title");
  dialog.dataset.revision = version;
  const choice = await new Promise<string>((resolve) => {
    const app = createApp(SessionGuard, {
      gameClocks,
      savedInfo,
      title,
      active,
      paused,
      kind,
      saveTrial,
      onlyTrial,
      finish: (value: string) => dialog.close(value),
    });
    app.mount(dialog);
    dialog.onclose = () => {
      app.unmount();
      dialog.remove();
      resolve(dialog.returnValue);
    };
    document.body.append(dialog);
    dialog.showModal();
  });
  if (!choice) return null;
  if (session?.revision !== version) throw new ApiError("game.stale", {});
  if (choice === "return") {
    closeDialog();
    if (active) showScreen("play");
    else await restoreGame();
    return null;
  }
  return { revision: version, decision: choice === "suspend" ? "suspend" : "discard" };
}
