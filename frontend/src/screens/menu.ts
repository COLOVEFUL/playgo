import { createApp, shallowReactive, type App } from "vue";
import { nextView, viewOwner } from "../app/ports";
import { leaveImportView } from "../record-import";
import Desk from "../features/desk/Desk.vue";
import type { TrialSummary, SessionInfo, WsEvent } from "../types";
/** 主菜单：新对局 / 继续对局 / 棋谱库 / 引擎管理。 */

import { api, command, onWs, order } from "../api";
import { errPayloadText, errText, t } from "../i18n";
import type { MsgKey } from "../i18n";
import { defaultAiStyle, difficultyDetails, difficultyLabel } from "../difficulty";
import { currentGame, syncMenuGame } from "./play";
import { currentReview, hasReviewSource } from "./review";
import { paintBowl, paintFace } from "../board-art";
import { kit } from "../kit";
import NewGame from "../features/desk/NewGame.vue";
import type { MenuState, Catalog, EnginePackageInfo, EngineStatus, GameState, RecordItem } from "../types";
import { acceptGame, protect, refreshSaveNotice, restoreGame, restoreTrial, session } from "../session";
import { closeDialog, showDialog, toast } from "../ui/dialog";
import { refreshNav, setEngineStatus, showScreen } from "../app/ports";

// 选项表携带字面量键，渲染期再 t()（语言切换后可重渲染）
const TIMES: { id: string; label: string; noteKey: MsgKey }[] = [
  { id: "standard", label: "30:00", noteKey: "time.standard_note" },
  { id: "blitz", label: "5:00", noteKey: "time.blitz_note" },
  { id: "long", label: "60:00", noteKey: "time.long_note" },
  { id: "free", label: "", noteKey: "time.free_note" },
];

const sel = { size: 19, diff: "10k", color: 1, time: "standard" };
let chosenStyle: GameState["ai_style"] | null = null;
let panelMode: "engine" | "records" = "engine";
let menuRequest = 0;
let opening = 0;
let indexRequest: AbortController | undefined;
let setupRequest: AbortController | undefined;

function endSetup(): void {
  ++opening;
  setupRequest?.abort();
  setupRequest = undefined;
}

export function deactivateMenu(): void {
  ++menuRequest;
  endSetup();
  clearTimeout(listTimer);
  indexRequest?.abort();
}

type Preset = typeof sel & { komi: number; style: GameState["ai_style"]; black: string; white: string };
const previousSettings = new Map<string, Preset>();

function savedPreset(mode: string): Preset | undefined {
  const saved = previousSettings.get(mode);
  if (saved) return saved;
  try {
    const preset = JSON.parse(localStorage.getItem("playgo.start." + mode) ?? "null");
    if (
      preset &&
      [9, 13, 19].includes(preset.size) &&
      [7.5, 6.5, 0.5].includes(preset.komi) &&
      TIMES.some((x) => x.id === preset.time) &&
      [1, 2].includes(preset.color) &&
      ["rank", "human"].includes(preset.style) &&
      typeof preset.diff === "string"
    )
      return preset;
  } catch {
    /* 禁用本地存储时只保留当前页面的设置。 */
  }
}

// 页面只跟踪快照替换，避免将盘面、着手序列和所有候选深层代理。
export interface DeskModel {
  game: GameState | null;
  session?: SessionInfo;
  review: string;
  recent?: CatalogView;
  catalog?: CatalogView;
  page: number;
  library: boolean;
  error: string;
  status?: MenuState;
  switching: string | null;
  installing: boolean;
  expanded: boolean | null;
  progress: Record<string, Extract<WsEvent, { type: "download" }>>;
}
const desk = shallowReactive<DeskModel>({
  game: null,
  review: "",
  library: false,
  error: "",
  page: 0,
  switching: null,
  installing: false,
  expanded: null,
  progress: {},
});
let app: App | undefined;
const actions = {
  pageSize: 30,
  page: showRecords,
  resume: () => {
    if (currentGame()?.status !== "ended" && currentGame()) showScreen("play");
  },
  start: showNewGame,
  open: openRow,
  human: () => downloadHuman(),
  home: () => showScreen("menu", "engine"),
  expand: (v: boolean) => {
    desk.expanded = v;
  },
  restore: (event: Event) => restoreGame(event.currentTarget as HTMLButtonElement),
  trial: (trial: TrialSummary, e: Event) => restoreTrial(trial, e.currentTarget as HTMLButtonElement),
  saved: (file: string) => {
    window.dispatchEvent(new CustomEvent("open-review", { detail: file }));
    showScreen("review");
  },
  review: () => {
    const source = currentReview() ?? currentGame()?.review_source;
    if (!source || !hasReviewSource(source.file)) return;
    window.dispatchEvent(
      new CustomEvent("open-review", { detail: { ...source, version: source.version ?? "" } }),
    );
    showScreen("review");
  },
  async select(id: string) {
    if (desk.switching || desk.installing) return;
    const owner = opening;
    desk.switching = id;
    try {
      await command("/api/engines/select", { id });
    } catch (e) {
      if (owner === opening) toast(errText(e), true);
    } finally {
      desk.switching = null;
      if (opening === owner) void refreshMenu();
    }
  },
  async install(pkg: EnginePackageInfo) {
    if (desk.switching || desk.installing) return;
    const owner = opening;
    desk.installing = true;
    try {
      await command("/api/engines/download", { ids: pkg.missing.map((m) => m.id) });
      if (owner === opening) toast(t("dl.started"));
    } catch (e) {
      if (owner === opening) toast(errText(e), true);
    } finally {
      desk.installing = false;
      if (opening === owner) void refreshMenu();
    }
  },
  async recheck() {
    const owner = opening;
    try {
      const status = await api<EngineStatus>("/api/engines/status");
      if (owner !== opening) return;
      setEngineStatus(status);
      void refreshMenu();
    } catch (e) {
      if (owner === opening) toast(errText(e), true);
    }
  },
};
export type DeskActions = typeof actions;

export function initMenu(): void {
  deactivateMenu();
  app?.unmount();
  app = createApp(Desk, { model: desk, actions });
  app.mount("#screen-menu");
  refreshSaveNotice();
}

export function refreshResume(): void {
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  const game = currentGame();
  const review = currentReview();
  refreshNav();
  desk.game = game ? { ...game } : null;
  desk.session = session;
  desk.review = "";
  const source = review ?? game?.review_source;
  const names = review ?? game?.names;
  if (source && names && hasReviewSource(source.file)) {
    const progress = review ? review.moves + " / " + review.total : t("menu.move_n", { n: source.moves });
    const size = review ? review.size : game?.size;
    desk.review = [
      size && t("board.lines", { n: size }),
      progress,
      t("menu.vs", { black: names.black, white: names.white }),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  paintBowl(
    document.getElementById("home-bowl") as HTMLCanvasElement,
    kit,
    session?.paused?.to_play ?? (game && !game.takeover ? game.to_play : 1),
  );
}

window.addEventListener("playgo-kit", refreshResume);

function showLibraryView(library: boolean) {
  if (desk.library !== library) {
    nextView();
    leaveImportView();
    endSetup();
  }
  desk.library = library;
  document.getElementById("screen-menu")!.classList.toggle("library", library);
  refreshNav();
}

export async function refreshMenu(focus?: "engine" | "records"): Promise<void> {
  panelMode = focus ?? panelMode;
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  showLibraryView(panelMode === "records");
  const request = ++menuRequest;
  const previous = currentGame();
  const previousClocks = previous?.clocks;
  const previousSession = session;
  if (panelMode === "engine") libraryPage = 0;
  refreshResume();
  try {
    const st = await api<MenuState>("/api/state");
    if (request !== menuRequest || !document.getElementById("screen-menu")?.classList.contains("active"))
      return;
    // 等待 HTTP 期间若已收到新 WS 快照，不能把新局面退回旧手数。
    if (currentGame() === previous && session === previousSession && order.http(st)) {
      // clocks 消息更新对象内的钟面，不会替换整个对局。保留等待时收到的新余时。
      if (
        previous &&
        st.game &&
        previous.clocks !== previousClocks &&
        st.game.id === previous.id &&
        st.session?.revision === previousSession?.revision
      ) {
        st.game.clocks = previous.clocks;
      }
      syncMenuGame(st.game, st.session);
    }
    refreshResume();
    if (panelMode === "records") return showRecords();
    if (st.session) void listLibrary(request, true);
    desk.status = st;
  } catch {
    /* 后端未就绪 */
  }
  if (request === menuRequest && panelMode === "records") await showRecords();
}

// ── 新对局 ──
async function downloadHuman(source?: HTMLButtonElement): Promise<void> {
  if (desk.installing || desk.switching) return;
  const serial = opening;
  const current = () =>
    serial === opening &&
    panelMode === "engine" &&
    (!source || source.isConnected) &&
    !document.querySelector("dialog[open]");
  desk.installing = true;
  if (source) source.disabled = true;
  try {
    await command("/api/engines/download", { ids: ["human-model"] });
    // 只关闭发起下载的开局窗。后台下载本身可以跨屏继续。
    if (!current()) return;
    if (source) closeDialog();
    toast(t("dl.started"));
    void refreshMenu();
  } catch (e) {
    if (current()) toast(errText(e), true);
  } finally {
    desk.installing = false;
    if (source?.isConnected) source.disabled = false;
  }
}

async function showNewGame(mode: "ai" | "pvp"): Promise<void> {
  leaveImportView();
  nextView();
  let setup: MenuState;
  const serial = ++opening;
  setupRequest?.abort();
  setupRequest = new AbortController();
  try {
    setup = await api<MenuState>("/api/state", undefined, setupRequest.signal);
    if (serial !== opening || panelMode !== "engine" || document.querySelector("dialog[open]")) return;
  } catch (e) {
    if (serial !== opening) return;
    toast(errText(e), true);
    return;
  }
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  const es = { ...setup.engine, downloading: setup.downloading };
  setEngineStatus(es);
  let style = chosenStyle ?? defaultAiStyle(es);
  const sizes = setup.board_sizes ?? [19];
  const previous = savedPreset(mode);
  if (!sizes.includes(sel.size)) sel.size = 19;
  const d = showDialog(NewGame, {
    mode,
    sizes,
    previous,
    es,
    style,
    known: !!setup.board_sizes,
    sel,
    times: TIMES,
  });

  const bindSeg = (id: string, cb: (v: string) => void) => {
    const buttons = d.querySelectorAll<HTMLButtonElement>(`#${id} button`);
    buttons.forEach((b) => {
      b.setAttribute("aria-pressed", String(b.classList.contains("on")));
      b.addEventListener("click", () => {
        buttons.forEach((x) => {
          x.classList.toggle("on", x === b);
          x.setAttribute("aria-pressed", String(x === b));
        });
        cb(b.dataset.v!);
      });
    });
  };
  const updateRankNote = () => {
    const preview = d.querySelector<HTMLCanvasElement>("#setup-board")!;
    preview.setAttribute("aria-label", t("board.lines", { n: sel.size }));
    preview.dataset.size = String(sel.size);
    paintFace(
      preview.getContext("2d")!,
      preview.width,
      sel.size,
      preview.width / (sel.size + 1),
      kit.surface,
    );
    const note = d.querySelector("#difficulty-note");
    if (note) note.textContent = t(sel.size === 19 ? "diff.rank_note" : "ng.small_rank_note");
  };
  bindSeg("seg-size", (v) => {
    sel.size = Number(v);
    updateRankNote();
  });
  updateRankNote();
  if (mode === "ai") {
    const updateDifficulty = () => {
      d.querySelectorAll<HTMLOptionElement>("#in-difficulty option").forEach((option) => {
        const available = style === "human" || es.difficulties.find((x) => x.id === option.value)!.quick;
        option.disabled = !available;
        option.textContent =
          difficultyLabel(option.value, available ? style : "human") +
          (available ? "" : ` · ${t("diff.human_only")}`);
      });
      const unsupported = style === "rank" && !es.difficulties.find((x) => x.id === sel.diff)!.quick;
      d.querySelector("#difficulty-details")!.textContent = unsupported
        ? t("diff.quick_range")
        : difficultyDetails(sel.diff, es, style);
      d.querySelector("#difficulty-high")!.textContent = /^[5-9]d$/.test(sel.diff)
        ? t("diff.high_dan_note")
        : "";
      const missing = style === "human" && sel.diff !== "max" && !es.human_sl.installed;
      (d.querySelector("#human-required") as HTMLElement).hidden = !missing;
      (d.querySelector("#dlg-start") as HTMLButtonElement).disabled = missing || unsupported;
    };
    bindSeg("seg-style", (value) => {
      chosenStyle = style = value === "human" ? "human" : "rank";
      updateDifficulty();
    });
    d.querySelector("#in-difficulty")!.addEventListener("change", (event) => {
      sel.diff = (event.target as HTMLSelectElement).value;
      updateDifficulty();
    });
    d.querySelector("#dlg-human-download")?.addEventListener(
      "click",
      (event) => void downloadHuman(event.currentTarget as HTMLButtonElement),
    );
    updateDifficulty();
  }
  bindSeg("seg-color", (v) => (sel.color = Number(v)));
  bindSeg("seg-time", (v) => (sel.time = v));
  let komi = 7.5;
  bindSeg("seg-komi", (v) => (komi = Number(v)));
  const press = (group: string, value: string | number) => {
    d.querySelector<HTMLButtonElement>(`#seg-${group} [data-v="${value}"]`)?.click();
  };
  d.querySelector("#preset-small")!.addEventListener("click", () => {
    press("size", 9);
    press("time", "free");
  });
  d.querySelector("#preset-last")!.addEventListener("click", () => {
    if (!previous) return;
    press("size", previous.size);
    press("time", previous.time);
    press("komi", previous.komi);
    if (mode === "ai") {
      press("color", previous.color);
      press("style", previous.style);
      const select = d.querySelector<HTMLSelectElement>("#in-difficulty")!;
      if (es.difficulties.some((option) => option.id === previous.diff)) {
        select.value = previous.diff;
        select.dispatchEvent(new Event("change"));
      }
    } else {
      d.querySelector<HTMLInputElement>("#in-black")!.value = previous.black;
      d.querySelector<HTMLInputElement>("#in-white")!.value = previous.white;
    }
  });

  d.querySelector("#dlg-cancel")!.addEventListener("click", closeDialog);
  const start = d.querySelector<HTMLButtonElement>("#dlg-start")!;
  start.addEventListener("click", async () => {
    if (start.disabled) return;
    start.disabled = true;
    const current = viewOwner();
    try {
      const ib = d.querySelector("#in-black") as HTMLInputElement | null;
      const iw = d.querySelector("#in-white") as HTMLInputElement | null;
      if (!setup.session?.revision) throw new Error(t("save.legacy"));
      const decision = await protect("new");
      if (!decision || !start.isConnected || !current()) return;
      const game = await command("/api/session/new", {
        ...decision,
        mode,
        size: sel.size,
        difficulty: sel.diff,
        ai_style: style,
        human_color: sel.color === 2 ? 2 : 1,
        time_preset: sel.time,
        komi,
        black_name: ib?.value || t("play.default_black"),
        white_name: iw?.value || t("play.default_white"),
      });
      acceptGame(game, decision);
      if (!current() || !start.isConnected) return;
      const preset = { ...sel, komi, style, black: game.names.black, white: game.names.white };
      previousSettings.set(mode, preset);
      try {
        localStorage.setItem("playgo.start." + mode, JSON.stringify(preset));
      } catch {
        /* 仅内存 */
      }
      closeDialog();
      showScreen("play");
    } catch (e) {
      if (current() && start.isConnected) toast(errText(e), true);
    } finally {
      start.disabled = false;
      // 原生保护窗关闭时，临时禁用的开始按钮无法接收焦点。
      if (
        start.isConnected &&
        d.closest(".overlay.show") &&
        !d.contains(document.activeElement) &&
        !document.querySelector("dialog[open]")
      ) {
        d.querySelector<HTMLButtonElement>("#dlg-cancel")?.focus();
      }
    }
  });
}

// ── 棋谱库 ──
const PAGE = actions.pageSize;
let libraryPage = 0;
let listTimer: ReturnType<typeof setTimeout> | undefined;

export type CatalogView = Omit<Catalog, "revision" | "scanned" | "found"> &
  Partial<Pick<Catalog, "scanned" | "found">>;
function catalogView(result: Catalog, refresh: boolean): CatalogView {
  // 例行检查刚启动时仍带上轮的完成计数。只按可见内容更新列表，避免闪出 37/37 并丢失焦点。
  const { items, total, invalid, error, scanned = 0, found = 0 } = result;
  const pending = result.scanning && scanned < found;
  const scanning = pending || (result.scanning && (result.revision === 0 || refresh));
  return { items, total, invalid, error, scanning, ...(pending ? { scanned, found } : {}) };
}

function openRow(r: RecordItem): void {
  window.dispatchEvent(
    new CustomEvent("open-review", {
      detail: { file: r.file, moves: r.cursor ?? 0, version: r.record_version },
    }),
  );
  showScreen("review");
}

async function listLibrary(request: number, recent: boolean, refresh = false): Promise<void> {
  clearTimeout(listTimer);
  indexRequest?.abort();
  const controller = (indexRequest = new AbortController());
  const target = document.getElementById(recent ? "home-recent" : "menu-panel")!;
  const current = () =>
    !controller.signal.aborted &&
    request === menuRequest &&
    target.isConnected &&
    document.getElementById("screen-menu")!.classList.contains("active");
  const offset = recent ? 0 : libraryPage * PAGE;
  try {
    const data = await api<Catalog | RecordItem[]>(
      `/api/records?meta=true&offset=${offset}&limit=${recent ? 3 : PAGE}&refresh=${refresh}`,
      undefined,
      controller.signal,
    );
    if (!current()) return;
    const catalog = Array.isArray(data)
      ? {
          total: data.length,
          scanning: false,
          invalid: 0,
          error: false,
          scanned: data.length,
          found: data.length,
          revision: 0,
          items: data.slice(offset, offset + PAGE),
        }
      : data;
    if (!recent && offset && offset >= catalog.total && !catalog.scanning) return showRecords(0);
    const result = catalogView(catalog, refresh);
    if (recent) desk.recent = result;
    else {
      desk.page = libraryPage;
      desk.catalog = result;
      desk.error = "";
    }
    if (!Array.isArray(data))
      listTimer = setTimeout(
        () => {
          if (current()) void listLibrary(request, recent);
        },
        catalog.scanning ? 160 : 4500,
      );
  } catch (e) {
    if (current() && !recent) desk.error = errText(e);
  }
}

async function showRecords(page = libraryPage, refresh = false): Promise<void> {
  const request = ++menuRequest;
  libraryPage = Math.max(0, page);
  panelMode = "records";
  showLibraryView(true);
  // 后台引擎状态和扫描刷新沿用当前页，保留已聚焦的行与滚动位置。
  const keep = !!desk.catalog && desk.page === libraryPage;
  if (!keep) desk.catalog = undefined;
  desk.error = "";
  await listLibrary(request, false, refresh);
  if (!keep && request === menuRequest)
    document.querySelector<HTMLElement>("#screen-menu .menu-main")!.scrollTop = 0;
}

// 两个包可能共用一个下载项，所有对应行都要更新，错误只提示一次。
onWs((ev) => {
  if (ev.type !== "download") return;
  if (ev.phase === "error" && ev.error) toast(errPayloadText(ev.error), true);
  desk.progress = { ...desk.progress, [ev.id]: ev };
});
