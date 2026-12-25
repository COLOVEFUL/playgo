import { createApp } from "vue";
import Diagnostics from "../ui/Diagnostics.vue";
/** 主菜单：新对局 / 继续对局 / 棋谱库 / 引擎管理。 */

import { api, command, onWs, order } from "../api";
import { errPayloadText, errText, t } from "../i18n";
import type { MsgKey } from "../i18n";
import { defaultAiStyle, difficultyDetails, difficultyLabel } from "../difficulty";
import { modelLabel } from "../model-label";
import { bindRecordImport } from "../record-import";
import { currentGame, syncMenuGame } from "./play";
import { currentReview, hasReviewSource } from "./review";
import { paintBowl, paintFace } from "../board-art";
import { kit } from "../kit";
import { icon } from "../icons";
import type { MenuState, Catalog, EnginePackageInfo, EngineStatus, GameState, RecordItem } from "../types";
import { acceptGame, gameClocks, protect, refreshSaveNotice, restoreGame, restoreTrial, savedInfo, session, trialInfo } from "../session";
import { closeDialog, escapeHtml, showDialog, toast } from "../ui/dialog";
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
let engineExpanded: boolean | null = null;
type Preset = typeof sel & { komi: number; style: GameState["ai_style"]; black: string; white: string };
const previousSettings = new Map<string, Preset>();

function savedPreset(mode: string): Preset | undefined {
  const saved = previousSettings.get(mode);
  if (saved) return saved;
  try {
    const preset = JSON.parse(localStorage.getItem("playgo.start." + mode) ?? "null");
    if (preset && [9, 13, 19].includes(preset.size) && [7.5, 6.5, 0.5].includes(preset.komi)
      && TIMES.some(x => x.id === preset.time) && [1, 2].includes(preset.color)
      && ["rank", "human"].includes(preset.style) && typeof preset.diff === "string") return preset;
  } catch { /* 禁用本地存储时只保留当前页面的设置。 */ }
}

// 引擎包卡片：包内下载项 → 标签键（渲染期 t()，语言切换可重建）
const ITEM_LABEL: Record<string, MsgKey> = {
  "eigen-exe": "dl.eigen",
  "lite-model": "dl.lite_model",
  "opencl-exe": "dl.opencl",
  "strong-model": "dl.strong_model",
  "transformer-model": "dl.transformer",
  "tensorrt-exe": "dl.tensorrt",
  "tensorrt-libs": "dl.trt_libs",
  "cuda-runtime": "dl.cuda",
};

let switching: string | null = null; // 切换中的包 id（按钮转"切换中…"并禁用）

export function initMenu(): void {
  const root = document.getElementById("screen-menu")!;
  root.innerHTML = `
  <div class="menu-main">
    <section class="desk-top">
      <div class="desk-hero">
        <canvas width="610" height="610" class="bowl" id="home-bowl" aria-hidden="true"></canvas>
        <div id="formal">
          <button id="card-paused" hidden>
            <strong></strong><span class="desk-turn"></span><small></small>
            <span class="save-cta"></span>
          </button>
          <button id="card-resume" hidden>
            ${icon("board")}<span class="resume-copy"><strong></strong><span class="desk-turn"></span><small></small><span class="resume-time"></span></span>
            <span class="save-cta">${t("menu.resume")}</span>
          </button>
          <div id="welcome"><h1>${t("menu.slogan")}</h1></div>
        </div>
      </div>
      <div id="research" hidden>
        <h2>${t("menu.study")}</h2>
        <button class="resume-link" id="card-resume-review" hidden>
          ${icon("records")}<span><strong>${t("menu.resume_review")}</strong><small></small></span>
        </button>
        <div id="trials">
          <button class="resume-link" id="card-current-trial" hidden>
            ${icon("board")}<span><strong>${t("trial.current")}</strong><small></small></span>
          </button>
          <button class="resume-link" id="card-previous-trial" hidden>
            ${icon("swap")}<span><strong>${t("trial.previous")}</strong><small></small></span>
          </button>
        </div>
      </div>
    </section>
    <section class="home-start">
      <h2>${t("menu.more")}</h2>
      <button id="card-new" class="btn">${icon("board")}<span>${t("menu.card_ai")}<small>${t("menu.card_ai_desc")}</small></span></button>
      <button id="card-pvp" class="btn">${icon("users")}<span>${t("menu.card_pvp")}<small>${t("menu.card_pvp_desc")}</small></span></button>
    </section>
    <section class="home-library">
      <div class="library-heading"><h2>${t("menu.recent")}</h2>
        <button id="home-import" class="btn" data-record-import>${icon("import")}<span>${t("rec.import")}</span></button>
        <input type="file" id="home-file" hidden>
        <button id="card-records" class="btn">${icon("records")}${t("menu.card_review")}</button>
      </div>
      <div id="home-recent"></div>
    </section>
    <button id="library-clock" hidden></button>
    <div class="panel menu-panel" id="menu-panel"></div>
    <div style="height:12px"></div>
  </div>`;

  const paused = document.getElementById("card-paused") as HTMLButtonElement;
  bindRecordImport(document.getElementById("home-import") as HTMLButtonElement, document.getElementById("home-file") as HTMLInputElement);
  paused.onclick = () => void restoreGame(paused);
  refreshSaveNotice();
  document.getElementById("card-resume")!.addEventListener("click", () => {
    const game = currentGame();
    if (game && game.status !== "ended") showScreen("play");
  });
  document.getElementById("card-resume-review")!.addEventListener("click", () => {
    // 同页往返保留复盘开关和进度。刷新页面后也可通过试下快照恢复原谱。
    const source = currentReview() ?? currentGame()?.review_source;
    if (!source || !hasReviewSource(source.file)) return;
    window.dispatchEvent(new CustomEvent("open-review", { detail: { ...source, version: source.version ?? "" } }));
    showScreen("review");
  });
  document.getElementById("card-new")!.addEventListener("click", () => showNewGame("ai"));
  document.getElementById("card-pvp")!.addEventListener("click", () => showNewGame("pvp"));
  document.getElementById("card-records")!.addEventListener("click", () => showRecords());
  document.getElementById("library-clock")!.onclick = () => {
    if (currentGame()?.status === "playing") showScreen("play");
  };
}

/** 单张引擎包卡片：标题/描述 + 动作按钮（使用中/切换/下载）+ 缺失项进度行 */
function renderPkgCard(p: EnginePackageInfo, busy: boolean): string {
  const disabled = busy ? " disabled" : "";
  const download = `<button class="btn primary" data-dl="${p.id}"${disabled}>${
    t(p.installed ? "pkg.upgrade" : "pkg.download", { n: p.size_mb })
  }</button>`;
  const action = p.active
    ? `<span class="chip">${t("pkg.active")}</span>`
    : p.installed
      ? `<button class="btn" data-switch="${p.id}"${disabled}>${
          switching === p.id ? t("pkg.switching") : t("pkg.switch")
        }</button>`
      : download;
  return `
    <div class="pkg-card${p.active ? " active" : ""}" data-pkg="${p.id}">
      <div class="pkg-head"><b>${t(`pkg.${p.id}_title`)}</b>${action}</div>
      <p class="pkg-desc">${t(`pkg.${p.id}_desc`)}</p>
      ${p.model.startsWith("lionffen_") ? `<p class="pkg-desc">${t("pkg.cpu_upgrade")}</p>` : ""}
      ${p.installed && p.missing.length ? download : ""}
      ${p.missing
        .map(
          (m) => `<div class="dl-row" data-id="${m.id}">
        <div class="label"><span>${t(ITEM_LABEL[m.id])} (${m.size_mb} MB)</span><span class="pct-label"></span></div>
        <div class="progress"><i></i></div>
      </div>`,
        )
        .join("")}
    </div>`;
}

/** 各入口独立更新，后台落子时不重建引擎面板或棋谱列表。 */
export function refreshResume(): void {
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  const game = currentGame();
  const review = currentReview();
  refreshNav();
  const formal = document.getElementById("formal")!;
  const trialsSlot = document.getElementById("trials")!;
  const playButton = document.getElementById("card-resume")!;
  const reviewButton = document.getElementById("card-resume-review")!;
  const pausedButton = document.getElementById("card-paused")!;
  const paused = session?.paused;
  const turn = (toPlay: number, status: string) => status === "scoring" ? t("save.scoring")
    : t("save.turn", { color: t(toPlay === 1 ? "stone.black" : "stone.white") });
  pausedButton.hidden = !paused;
  if (paused) {
    pausedButton.querySelector(".desk-turn")!.textContent = turn(paused.to_play, paused.status);
    pausedButton.querySelector("strong")!.textContent =
      t(session?.recovered ? "save.recovered" : "save.paused") + " · " + t("menu.vs", paused.names);
    pausedButton.querySelector("small")!.textContent = savedInfo(paused, false);
    pausedButton.querySelector(".save-cta")!.textContent = t(paused.status === "scoring" ? "save.score" : "save.play");
  }
  playButton.hidden = !game || game.status === "ended";
  const slot = game?.takeover ? trialsSlot : formal;
  if (playButton.parentElement !== slot) slot.prepend(playButton);
  if (game && !playButton.hidden) {
    playButton.querySelector(".desk-turn")!.textContent = turn(game.to_play, game.status);
    const mode = game.mode === "ai" ? t("menu.resume_ai", {
      diff: difficultyLabel(game.difficulty, game.ai_style),
      color: t(game.human_color === 1 ? "common.black_stone" : "common.white_stone"),
    }) : t(game.takeover ? "play.chip_takeover" : "menu.resume_pvp");
    playButton.querySelector("strong")!.textContent = t(game.takeover ? "menu.resume_trial" : "menu.resume");
    playButton.querySelector(".resume-time")!.textContent = gameClocks(game);
    playButton.querySelector("small")!.textContent = [
      t("board.lines", { n: game.size }), mode, t("menu.move_n", { n: game.moves.length + 1 }), t("menu.vs", game.names),
    ].join(" · ");
  }
  const trials = session?.trials ?? [];
  const trialButtons = ["card-current-trial", "card-previous-trial"].map((id, i) => {
    const button = document.getElementById(id) as HTMLButtonElement;
    const trial = trials[i];
    // 已终局的试下没有“回到对局”入口，摘要仍应使用当前内存中的结果。
    const current = game && game.id === trial?.id ? game : undefined;
    const usePlayButton = !!current && !playButton.hidden;
    button.hidden = !trial || usePlayButton;
    button.onclick = null;
    if (trial) {
      const info = trialInfo(trial, current);
      const card = usePlayButton ? playButton : button;
      card.querySelector("small")!.textContent = info;
      card.title = trial.file + " · " + info;
      if (!usePlayButton) button.onclick = () => void restoreTrial(trial, button);
    }
    return button;
  });
  if (!game?.takeover) playButton.removeAttribute("title");
  const source = review ?? game?.review_source;
  reviewButton.hidden = !source || !hasReviewSource(source.file);
  const names = review ?? game?.names;
  if (source && names) {
    const progress = review ? `${review.moves} / ${review.total}` : t("menu.move_n", { n: source.moves });
    const size = review ? review.size : game?.size;
    reviewButton.querySelector("small")!.textContent = [
      size && t("board.lines", { n: size }), progress, t("menu.vs", { black: names.black, white: names.white }),
    ].filter(Boolean).join(" · ");
  }
  const playing = game && !game.takeover && !playButton.hidden ? game : null;
  const libraryClock = document.getElementById("library-clock")!;
  libraryClock.hidden = !playing || playing.status !== "playing" || playing.clocks["1"].unlimited;
  if (playing && !libraryClock.hidden) {
    libraryClock.textContent = gameClocks(playing) + "　" + t("menu.resume");
  }
  const start = document.querySelector<HTMLElement>(".home-start")!;
  const welcome = document.getElementById("welcome")!;
  welcome.hidden = !!paused || !!playing;
  if (welcome.hidden && start.parentElement === welcome) document.querySelector(".desk-top")!.after(start);
  if (!welcome.hidden && start.parentElement !== welcome) welcome.append(start);
  document.getElementById("research")!.hidden = reviewButton.hidden && trialButtons.every(b => b.hidden)
    && (!game?.takeover || playButton.hidden);
  paintBowl(document.getElementById("home-bowl") as HTMLCanvasElement, kit, paused?.to_play ?? playing?.to_play ?? 1);
  const lastFile = game?.saved_file;
  const latest = document.getElementById("home-recent")!;
  if (!latest.dataset.indexed && latest.dataset.file !== (lastFile ?? "-")) {
    latest.dataset.file = lastFile ?? "-";
    latest.textContent = "";
    if (lastFile && game) {
      const open = document.createElement("button");
      open.textContent = t("menu.vs", game.names) + " · " + t("practice.review");
      open.onclick = () => { window.dispatchEvent(new CustomEvent("open-review", { detail: lastFile })); showScreen("review"); };
      latest.append(open);
    } else latest.textContent = t("menu.blank");
  }
}

window.addEventListener("playgo-kit", refreshResume);

function showLibraryView(library: boolean) {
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
    if (request !== menuRequest || !document.getElementById("screen-menu")?.classList.contains("active")) return;
    // 等待 HTTP 期间若已收到新 WS 快照，不能把新局面退回旧手数。
    if (currentGame() === previous && session === previousSession && order.http(st)) {
      // clocks 消息更新对象内的钟面，不会替换整个对局。保留等待时收到的新余时。
      if (previous && st.game && previous.clocks !== previousClocks
        && st.game.id === previous.id && st.session?.revision === previousSession?.revision) {
        st.game.clocks = previous.clocks;
      }
      syncMenuGame(st.game, st.session);
    }
    refreshResume();
    if (panelMode === "records") return showRecords();
    if (st.session) void listLibrary(request, true);
    const panel = document.getElementById("menu-panel")!;
    // 状态行显示实际运行的版本、后端和权重；回落时同时提示用户选择。
    const es = st.engine;
    const eng = es.engine;
    const engLine = eng
      ? t("menu.engine_ready", {
          version: eng.version ? ` ${escapeHtml(eng.version)}` : "",
          backend: t(`engine.${eng.backend}`),
          model: modelLabel(eng.model).replace(/^KataGo /, ""),
        })
      : es.starting
        ? t("menu.engine_starting", { pkg: t(`pkg.${es.selected}_title`) })
        : `<span class="engine-warning">${t("menu.engine_not_ready")}</span>`;
    // 选中包 ≠ 实际运行包 → 选中包启动失败已回落
    const activePkg = es?.packages.find((p) => p.active);
    const fallback =
      es && activePkg && activePkg.id !== es.selected
        ? `<span class="engine-warning">${t("menu.engine_fallback", {
            sel: t(`pkg.${es.selected}_title`),
            cur: t(`pkg.${activePkg.id}_title`),
          })}</span>`
        : "";
    const pkgs = es?.packages ?? [];
    const busy = st.downloading || !!es.starting || switching !== null;
    const expanded = engineExpanded ?? (!!fallback || (!es.available && !es.starting) || st.downloading);
    panel.innerHTML = `
      <div class="sec">
        <div class="eng-line">
          <span style="font-size:12.5px">${engLine}</span>
          ${fallback}
          <div style="flex:1"></div>
          <button class="btn" id="btn-recheck" style="padding:7px 16px;font-size:12px">${t("menu.refresh")}</button>
          <button class="btn" id="engine-toggle" aria-expanded="${expanded}">${t("menu.manage")}${icon("more")}</button>
        </div>
        <div id="engine-options" ${expanded ? "" : "hidden"}>
        <button class="btn" id="btn-diagnostics">${t("diag.title")}</button>
        <div class="pkg-cards">${pkgs.map((p) => renderPkgCard(p, busy)).join("")}</div>
        <div class="pkg-card human-card">
          <div class="pkg-head"><b>${t("diff.human_title")}</b>
          ${es?.human_sl.installed ? `<span class="chip">${t("diff.installed")}</span>`
            : `<button class="btn primary" id="btn-human-download" ${busy ? "disabled" : ""}>${t("pkg.download", { n: es?.human_sl.size_mb ?? 95 })}</button>`}</div>
          <p class="pkg-desc">${t("diff.human_intro")}</p>
          ${es?.human_sl.installed ? "" : `<div class="dl-row" data-id="human-model"><div class="label"><span>Human SL · b18c384nbt</span><span class="pct-label"></span></div><div class="progress"><i></i></div></div>`}
        </div>
        </div>
      </div>`;
    panel.querySelector("#btn-diagnostics")!.addEventListener("click",()=>{
      const host=document.body.appendChild(document.createElement("div"));
      const dlg=createApp(Diagnostics,{onClose:()=>{dlg.unmount();host.remove()}});
      dlg.mount(host);
    });
    const toggle = panel.querySelector<HTMLButtonElement>("#engine-toggle")!;
    toggle.onclick = () => {
      const options = panel.querySelector<HTMLElement>("#engine-options")!;
      engineExpanded = options.hidden;
      options.hidden = !engineExpanded;
      toggle.setAttribute("aria-expanded", String(engineExpanded));
    };
    panel.querySelector("#btn-human-download")?.addEventListener("click", () => void downloadHuman());
    panel.querySelectorAll<HTMLButtonElement>("[data-switch]").forEach((b) =>
      b.addEventListener("click", async () => {
        const id = b.dataset.switch!;
        switching = id;
        panel.querySelectorAll<HTMLButtonElement>(".pkg-card button").forEach((btn) => { btn.disabled = true; });
        b.textContent = t("pkg.switching");
        try {
          await command("/api/engines/select", { id });
          // engine_restarted 广播触发 refreshMenu；finally 兜底再刷一次
        } catch (e) {
          toast(errText(e), true);
        } finally {
          switching = null;
          void refreshMenu();
        }
      }),
    );
    panel.querySelectorAll<HTMLButtonElement>("[data-dl]").forEach((b) =>
      b.addEventListener("click", async () => {
        const pkg = pkgs.find((x) => x.id === b.dataset.dl);
        if (!pkg) return;
        try {
          await command("/api/engines/download", { ids: pkg.missing.map((m) => m.id) });
          toast(t("dl.started"));
          void refreshMenu();
        } catch (e) {
          toast(errText(e), true);
        }
      }),
    );
    document.getElementById("btn-recheck")!.addEventListener("click", () => {
      void api<EngineStatus>("/api/engines/status").then((s) => {
        setEngineStatus(s);
        void refreshMenu();
      });
    });
  } catch {
    /* 后端未就绪 */
  }
  if (request === menuRequest && panelMode === "records") await showRecords();
}

// ── 新对局 ──
async function downloadHuman(): Promise<void> {
  try {
    await command("/api/engines/download", { ids: ["human-model"] });
    closeDialog();
    showScreen("menu", "engine");
    toast(t("dl.started"));
  } catch (e) {
    toast(errText(e), true);
  }
}

async function showNewGame(mode: "ai" | "pvp"): Promise<void> {
  let setup: MenuState;
  try {
    setup = await api<MenuState>("/api/state");
  } catch (e) {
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
  const d = showDialog(`
    <div class="setup-options"><h2>${t(mode === "ai" ? "ng.ai_title" : "ng.pvp_title")}</h2>
    <div class="start-presets">
      <button class="btn" id="preset-small" ${sizes.includes(9) ? "" : "disabled"}>${t("ng.preset")}</button>
      <button class="btn" id="preset-last" ${previous && sizes.includes(previous.size) ? "" : "disabled"}>${t("ng.repeat")}</button>
    </div>
    <div class="body">
      <div class="form-grid">
        <div class="form-item${mode === "pvp" ? " form-wide" : ""}">
          <label id="size-label">${t("board.size")}</label>
          <div class="seg" id="seg-size" role="group" aria-labelledby="size-label">${sizes.map(
            (n) => `<button data-v="${n}" class="${sel.size === n ? "on" : ""}">${t("board.lines", { n })}</button>`,
          ).join("")}</div>
          ${setup.board_sizes ? "" : `<p class="strength-note">${t("ng.size_restart")}</p>`}
          ${setup.board_sizes && es.engine?.model.startsWith("lionffen_") ? `<p class="strength-note">${t("pkg.cpu_upgrade")}</p>` : ""}
        </div>
        ${mode === "ai" ? `
        <div class="form-item"><label>${t("ng.your_color")}</label>
          <div class="seg" id="seg-color">
            <button data-v="1" class="${sel.color === 1 ? "on" : ""}">${t("ng.black_first")}</button>
            <button data-v="2" class="${sel.color === 2 ? "on" : ""}">${t("ng.white_second")}</button>
          </div>
        </div>
        <div class="form-item form-wide"><label for="in-difficulty">${t("ng.difficulty")}</label>
          <div class="seg" id="seg-style">
            <button data-v="human" class="${style === "human" ? "on" : ""}">${es.human_sl.installed ? t("diff.human") : t("ng.human_missing", { n: es.human_sl.size_mb })}</button>
            <button data-v="rank" class="${style === "rank" ? "on" : ""}">${t("diff.quick")}</button>
          </div>
          <select id="in-difficulty" class="strength-select">${es.difficulties.map(
            (x) => `<option value="${x.id}" ${x.id === sel.diff ? "selected" : ""}>${difficultyLabel(x.id, style)}</option>`,
          ).join("")}</select>
          <details class="model-details"><summary>${t("ng.details")}</summary>
            <p class="strength-note" id="difficulty-note"></p>
            <p class="strength-note" id="difficulty-details"></p>
          </details>
          <p class="strength-note" id="difficulty-high"></p>
          <div id="human-required" class="strength-note" ${es.human_sl.installed ? "hidden" : ""}>
            ${t("diff.download_required")}
            <button class="btn" id="dlg-human-download" ${es.downloading ? "disabled" : ""}>${t("pkg.download", { n: es.human_sl.size_mb })}</button>
          </div>
        </div>` : `
        <div class="form-item"><label>${t("ng.black_name")}</label><input class="btn" id="in-black" value="${t("play.default_black")}" style="text-align:left"></div>
        <div class="form-item"><label>${t("ng.white_name")}</label><input class="btn" id="in-white" value="${t("play.default_white")}" style="text-align:left"></div>`}
        <div class="form-item"><label>${t("ng.time")}</label>
          <div class="seg" id="seg-time">${TIMES.map(
            (x) =>
              `<button data-v="${x.id}" class="${x.id === sel.time ? "on" : ""}">${x.label || t("time.free_label")}<span class="note">${t(x.noteKey)}</span></button>`,
          ).join("")}</div>
        </div>
        <div class="form-item"><label>${t("ng.komi")}</label>
          <div class="seg" id="seg-komi">
            <button data-v="7.5" class="on">${t("ng.komi_points", { n: 7.5 })}<span class="note">${t("ng.komi_std")}</span></button>
            <button data-v="6.5">${t("ng.komi_points", { n: 6.5 })}</button>
            <button data-v="0.5">${t("ng.komi_points", { n: 0.5 })}<span class="note">${t("ng.komi_handi")}</span></button>
          </div>
        </div>
      </div>
    </div>
    <div class="actions">
      <button class="btn" id="dlg-cancel">${t("ng.cancel")}</button>
      <button class="btn primary" id="dlg-start">${t("ng.start")}</button>
    </div></div>
    <div class="setup-preview"><canvas id="setup-board" width="720" height="720"></canvas></div>`);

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
    paintFace(preview.getContext("2d")!, preview.width, sel.size, preview.width / (sel.size + 1), kit.surface);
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
        option.textContent = difficultyLabel(option.value, available ? style : "human") + (available ? "" : ` · ${t("diff.human_only")}`);
      });
      const unsupported = style === "rank" && !es.difficulties.find((x) => x.id === sel.diff)!.quick;
      d.querySelector("#difficulty-details")!.textContent = unsupported ? t("diff.quick_range") : difficultyDetails(sel.diff, es, style);
      d.querySelector("#difficulty-high")!.textContent = /^[5-9]d$/.test(sel.diff) ? t("diff.high_dan_note") : "";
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
    d.querySelector("#dlg-human-download")?.addEventListener("click", () => void downloadHuman());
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
      if (es.difficulties.some(option => option.id === previous.diff)) {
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
    try {
      const ib = d.querySelector("#in-black") as HTMLInputElement | null;
      const iw = d.querySelector("#in-white") as HTMLInputElement | null;
      if (!setup.session?.revision) throw new Error(t("save.legacy"));
      const decision = await protect("new");
      if (!decision || !start.isConnected) return;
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
      const preset = { ...sel, komi, style, black: game.names.black, white: game.names.white };
      previousSettings.set(mode, preset);
      try { localStorage.setItem("playgo.start." + mode, JSON.stringify(preset)); } catch { /* 仅内存 */ }
      closeDialog();
      showScreen("play");
    } catch (e) {
      toast(errText(e), true);
    } finally {
      start.disabled = false;
      // 原生保护窗关闭时，临时禁用的开始按钮无法接收焦点。
      if (start.isConnected && d.closest(".overlay.show") && !d.contains(document.activeElement)
        && !document.querySelector("dialog[open]")) {
        d.querySelector<HTMLButtonElement>("#dlg-cancel")?.focus();
      }
    }
  });
}

// ── 棋谱库 ──
const PAGE = 30;
let libraryPage = 0;
let listTimer: ReturnType<typeof setTimeout> | undefined;

function stateText(row: RecordItem): string {
  const label = row.analysis_status;
  return t(label === "done" ? "library.done" : label === "running" ? "library.running"
    : label === "queued" ? "library.queued" : label === "paused" ? "queue.paused"
    : label === "error" ? "library.failed" : "library.none");
}

type CatalogView = Omit<Catalog,"revision"|"scanned"|"found"> & Partial<Pick<Catalog,"scanned"|"found">>;
function catalogView(result: Catalog, refresh: boolean): CatalogView {
  // 例行检查刚启动时仍带上轮的完成计数。只按可见内容更新列表，避免闪出 37/37 并丢失焦点。
  const { items, total, invalid, error, scanned = 0, found = 0 } = result;
  const pending = result.scanning && scanned < found;
  const scanning = pending || (result.scanning && (result.revision === 0 || refresh));
  return { items, total, invalid, error, scanning, ...(pending ? { scanned, found } : {}) };
}

function indexInfo(result: CatalogView): string {
  const status = !result.scanning ? t("library.count", { n: result.total })
    : result.found ? t("library.build", { n: result.scanned ?? 0, total: result.found }) : t("rec.loading");
  return [status,
    result.invalid ? t("library.bad", { n: result.invalid }) : "", result.error ? t("library.error") : "",
  ].filter(Boolean).join(" · ");
}

function openRow(r: RecordItem): void {
  window.dispatchEvent(new CustomEvent("open-review", {
    detail: { file: r.file, moves: r.cursor ?? 0, version: r.record_version },
  }));
  showScreen("review");
}

function resultLabel(value: string): string {
  return !value || value === "?" ? t("menu.unknown") : value;
}

function fillRecent(target: HTMLElement, result: CatalogView): void {
  target.dataset.indexed = "1";
  target.replaceChildren();
  for (const row of result.items.slice(0, 3)) {
    const btn = document.createElement("button");
    btn.className = "recent-game";
    btn.innerHTML = `<span class="stone-ico b"></span><span class="recent-names"></span>
      <small></small><span class="recent-result"></span><span>${icon("next")}</span>`;
    btn.querySelector(".recent-names")!.textContent = t("menu.vs", { black: row.black, white: row.white });
    btn.querySelector("small")!.textContent = [row.size && t("board.lines", { n: row.size }),
      t("rec.moves_n", {n:row.moves}), stateText(row),
      row.cursor != null && t("library.at", { n: row.cursor })].filter(Boolean).join(" · ");
    btn.querySelector(".recent-result")!.textContent = resultLabel(row.result);
    btn.onclick = () => openRow(row);
    target.append(btn);
  }
  if (result.scanning || result.invalid || result.error || !result.items.length) {
    const note = document.createElement("p");
    note.textContent = result.scanning || result.invalid || result.error ? indexInfo(result) : t("menu.blank");
    target.append(note);
  }
}

function fillLibrary(panel: HTMLElement, result: CatalogView): void {
  const pages = Math.max(1, Math.ceil(result.total / PAGE));
  const rows = result.items.map((r, i) => `<tr>
      <td>${escapeHtml(r.date)}</td><td>${escapeHtml(r.black)}</td><td>${escapeHtml(r.white)}</td>
      <td>${r.size ? t("board.lines", { n: r.size }) : "—"}</td>
      <td class="result-tag">${escapeHtml(resultLabel(r.result))}</td><td>${t("rec.moves_n", { n: r.moves })}</td>
      <td>${stateText(r)}${r.cursor == null ? "" : `<small>${t("library.at", { n:r.cursor })}</small>`}</td>
      <td><button class="btn primary" data-row="${i}" data-f="${escapeHtml(r.file)}">${t("rec.review")}</button></td>
    </tr>`).join("");
  panel.innerHTML = `<div class="sec"><div class="records-header"><h3>${t("rec.title")}</h3>
      <button class="btn" id="lib-home">${t("menu.home")}</button>
      <button class="btn" id="lib-rescan" ${result.scanning ? "disabled" : ""}>${t("library.rescan")}</button>
      <button class="btn" id="rec-import" data-record-import title="${t("rec.import_tip")}">${t("rec.import")}</button>
      <input id="rec-import-file" type="file" hidden></div>
      <p class="index-status" role="status">${indexInfo(result)}</p>
      ${rows ? `<table class="records">
        <thead><tr><th>${t("rec.date")}</th><th>${t("rec.black")}</th><th>${t("rec.white")}</th><th>${t("board.size")}</th>
          <th>${t("rec.result")}</th><th>${t("rec.moves")}</th><th>${t("library.status")}</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table>` : `<p>${t(result.scanning ? "rec.loading" : "rec.empty")}</p>`}
      <div class="lib-pages">
        <button class="btn" id="lib-prev" ${!libraryPage ? "disabled" : ""}>${t("library.prev")}</button>
        <span>${libraryPage + 1} / ${pages}</span>
        <button class="btn" id="lib-next" ${libraryPage + 1 >= pages ? "disabled" : ""}>${t("library.next")}</button>
      </div></div>`;
  bindRecordImport(panel.querySelector("#rec-import")!, panel.querySelector("#rec-import-file")!);
  panel.querySelectorAll<HTMLButtonElement>("[data-row]").forEach(b => {
    b.onclick = () => openRow(result.items[Number(b.dataset.row)]);
  });
  panel.querySelector<HTMLElement>("#lib-home")!.onclick = () => showScreen("menu", "engine");
  panel.querySelector<HTMLElement>("#lib-rescan")!.onclick = () => void showRecords(0, true);
  panel.querySelector<HTMLElement>("#lib-prev")!.onclick = () => void showRecords(libraryPage - 1);
  panel.querySelector<HTMLElement>("#lib-next")!.onclick = () => void showRecords(libraryPage + 1);
}

async function listLibrary(request: number, recent: boolean, refresh = false): Promise<void> {
  clearTimeout(listTimer);
  const target = document.getElementById(recent ? "home-recent" : "menu-panel")!;
  const current = () => request === menuRequest && target.isConnected
    && document.getElementById("screen-menu")!.classList.contains("active");
  const offset = recent ? 0 : libraryPage * PAGE;
  try {
    const data = await api<Catalog | RecordItem[]>(`/api/records?meta=true&offset=${offset}&limit=${recent ? 3 : PAGE}&refresh=${refresh}`);
    if (!current()) return;
    const catalog = Array.isArray(data) ? { total: data.length, scanning: false, invalid: 0, error: false, scanned: data.length, found: data.length, revision: 0, items: data.slice(offset, offset + PAGE) } : data;
    if (!recent && offset && offset >= catalog.total && !catalog.scanning) return showRecords(0);
    const result = catalogView(catalog, refresh);
    const fingerprint = JSON.stringify([recent, offset, result]);
    if (target.dataset.result !== fingerprint) {
      const focused = target.contains(document.activeElement) ? document.activeElement as HTMLElement : null;
      const focusId = focused?.id, focusFile = focused?.dataset.f;
      if (recent) fillRecent(target, result);
      else fillLibrary(target, result);
      target.dataset.result = fingerprint;
      if (focusId) document.getElementById(focusId)?.focus({preventScroll:true});
      else if (focusFile) target.querySelector<HTMLElement>(`[data-f="${CSS.escape(focusFile)}"]`)?.focus({preventScroll:true});
    }
    if (!Array.isArray(data)) listTimer = setTimeout(() => {
      if (current()) void listLibrary(request, recent);
    }, catalog.scanning ? 160 : 4500);
  } catch (e) {
    if (current() && !recent) target.textContent = errText(e);
  }
}

async function showRecords(page = libraryPage, refresh = false): Promise<void> {
  const request = ++menuRequest;
  libraryPage = Math.max(0, page);
  panelMode = "records";
  showLibraryView(true);
  const panel = document.getElementById("menu-panel")!;
  delete panel.dataset.result;
  panel.innerHTML = `<div class="sec">${t("rec.loading")}</div>`;
  await listLibrary(request, false, refresh);
  if (request === menuRequest) document.querySelector<HTMLElement>("#screen-menu .menu-main")!.scrollTop = 0;
}

// 两个包可能共用一个下载项，所有对应行都要更新，错误只提示一次。
onWs((ev) => {
  if (ev.type !== "download") return;
  if (ev.phase === "error" && ev.error) toast(errPayloadText(ev.error), true);
  document.querySelectorAll(`.dl-row[data-id="${ev.id}"]`).forEach((row) => {
    const pctLabel = row.querySelector(".pct-label")!;
    const bar = row.querySelector<HTMLElement>(".progress > i")!;
    if (ev.phase === "downloading") {
      bar.style.width = `${ev.pct ?? 0}%`;
      const mbps = (((ev.speed_kbps as number) ?? 0) / 1024).toFixed(1);
      pctLabel.textContent = t("dl.progress", { pct: ev.pct ?? 0, mbps });
    } else if (ev.phase === "extracting" || ev.phase === "done") {
      bar.style.width = "100%";
      pctLabel.textContent = t(ev.phase === "done" ? "dl.done" : "dl.extracting");
    } else if (ev.phase === "error") {
      pctLabel.textContent = t("dl.failed");
    }
  });
});
