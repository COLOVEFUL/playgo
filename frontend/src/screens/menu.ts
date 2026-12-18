/** 主菜单：新对局 / 继续对局 / 棋谱库 / 引擎管理。 */

import { api, onWs } from "../api";
import { errPayloadText, errText, t } from "../i18n";
import type { MsgKey } from "../i18n";
import { difficultyDetails, difficultyLabel } from "../difficulty";
import { bindRecordImport } from "../record-import";
import { currentGame, syncMenuGame } from "./play";
import { currentReview } from "./review";
import type { EnginePackageInfo, EngineStatus, GameState, RecordItem } from "../types";
import { closeDialog, escapeHtml, setEngineStatus, showDialog, showScreen, toast } from "../main";

// 选项表携带字面量键，渲染期再 t()（语言切换后可重渲染）
const TIMES: { id: string; label: string; noteKey: MsgKey }[] = [
  { id: "standard", label: "30:00", noteKey: "time.standard_note" },
  { id: "blitz", label: "5:00", noteKey: "time.blitz_note" },
  { id: "long", label: "60:00", noteKey: "time.long_note" },
  { id: "free", label: "", noteKey: "time.free_note" },
];

interface MenuState {
  game: GameState | null;
  engine: EngineStatus;
  downloading: boolean;
  board_sizes?: number[]; // 旧服务会静默忽略新对局的 size 字段
}

const sel = { size: 19, diff: "10k", style: "rank", color: 1, time: "standard" };
let panelMode: "engine" | "records" = "engine";
let menuRequest = 0;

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
    <div class="menu-hero">
      <div class="big">弈</div>
      <div class="slogan">${t("menu.slogan")}</div>
    </div>
    <div id="resume-slot" hidden>
      <button class="resume-link" id="card-resume" hidden>
        <span aria-hidden="true">▶</span><span><strong></strong><small></small></span>
      </button>
      <button class="resume-link" id="card-resume-review" hidden>
        <span aria-hidden="true">↺</span><span><strong>${t("menu.resume_review")}</strong><small></small></span>
      </button>
    </div>
    <div class="menu-cards">
      <div class="mcard" id="card-new">
        <div class="ico">⚫</div><h2>${t("menu.card_ai")}</h2>
        <p>${t("menu.card_ai_desc")}</p>
      </div>
      <div class="mcard" id="card-pvp">
        <div class="ico">⚪</div><h2>${t("menu.card_pvp")}</h2>
        <p>${t("menu.card_pvp_desc")}</p>
      </div>
      <div class="mcard" id="card-records">
        <div class="ico">📖</div><h2>${t("menu.card_review")}</h2>
        <p>${t("menu.card_review_desc")}</p>
      </div>
    </div>
    <div class="panel menu-panel" id="menu-panel"></div>
    <div style="height:12px"></div>
  </div>`;

  document.getElementById("card-resume")!.addEventListener("click", () => {
    const game = currentGame();
    if (game && game.status !== "ended") showScreen("play");
  });
  document.getElementById("card-resume-review")!.addEventListener("click", () => {
    // 同页往返保留复盘开关和进度。刷新页面后也可通过试下快照恢复原谱。
    const source = currentReview() ?? currentGame()?.review_source;
    if (!source) return;
    window.dispatchEvent(new CustomEvent("open-review", { detail: source }));
    showScreen("review");
  });
  document.getElementById("card-new")!.addEventListener("click", () => showNewGame("ai"));
  document.getElementById("card-pvp")!.addEventListener("click", () => showNewGame("pvp"));
  document.getElementById("card-records")!.addEventListener("click", () => showRecords());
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

/** 两个入口独立更新，后台落子时不重建引擎面板或棋谱列表。 */
export function refreshResume(): void {
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  const game = currentGame();
  const review = currentReview();
  const slot = document.getElementById("resume-slot")!;
  const playButton = document.getElementById("card-resume")!;
  const reviewButton = document.getElementById("card-resume-review")!;
  playButton.hidden = !game || game.status === "ended";
  if (game && !playButton.hidden) {
    const mode = game.mode === "ai" ? t("menu.resume_ai", {
      diff: difficultyLabel(game.difficulty, game.ai_style),
      color: t(game.human_color === 1 ? "common.black_stone" : "common.white_stone"),
    }) : t(game.takeover ? "play.chip_takeover" : "menu.resume_pvp");
    playButton.querySelector("strong")!.textContent = t(game.takeover ? "menu.resume_trial" : "menu.resume");
    playButton.querySelector("small")!.textContent = [
      t("board.lines", { n: game.size }), mode, t("menu.move_n", { n: game.moves.length + 1 }), t("menu.vs", game.names),
    ].join(" · ");
  }
  const source = review ?? game?.review_source;
  reviewButton.hidden = !source;
  const names = review ?? game?.names;
  if (source && names) {
    const progress = review ? `${review.moves} / ${review.total}` : t("menu.move_n", { n: source.moves });
    const size = review ? review.size : game?.size;
    reviewButton.querySelector("small")!.textContent = [
      size && t("board.lines", { n: size }), progress, t("menu.vs", { black: names.black, white: names.white }),
    ].filter(Boolean).join(" · ");
  }
  slot.hidden = playButton.hidden && reviewButton.hidden;
}

export async function refreshMenu(focus?: "engine" | "records"): Promise<void> {
  panelMode = focus ?? panelMode;
  if (!document.getElementById("screen-menu")?.classList.contains("active")) return;
  const request = ++menuRequest;
  const previous = currentGame();
  refreshResume();
  try {
    const st = await api<MenuState>("/api/state");
    if (request !== menuRequest || !document.getElementById("screen-menu")?.classList.contains("active")) return;
    // 等待 HTTP 期间若已收到新 WS 快照，不能把新局面退回旧手数。
    if (currentGame() === previous) syncMenuGame(st.game);
    refreshResume();
    if (panelMode === "records") return showRecords();
    const panel = document.getElementById("menu-panel")!;
    // 状态行显示实际运行的版本、后端和权重；回落时同时提示用户选择。
    const es = st.engine;
    const eng = es.engine;
    const engLine = eng
      ? t("menu.engine_ready", {
          version: eng.version ? ` ${escapeHtml(eng.version)}` : "",
          backend: t(`engine.${eng.backend}`),
          model: escapeHtml(eng.model),
        })
      : es.starting
        ? t("menu.engine_starting", { pkg: t(`pkg.${es.selected}_title`) })
        : `<span style="color:#e8a04c">${t("menu.engine_not_ready")}</span>`;
    // 选中包 ≠ 实际运行包 → 选中包启动失败已回落
    const activePkg = es?.packages.find((p) => p.active);
    const fallback =
      es && activePkg && activePkg.id !== es.selected
        ? `<span style="font-size:12px;color:#e8a04c">${t("menu.engine_fallback", {
            sel: t(`pkg.${es.selected}_title`),
            cur: t(`pkg.${activePkg.id}_title`),
          })}</span>`
        : "";
    const pkgs = es?.packages ?? [];
    const busy = st.downloading || !!es.starting || switching !== null;
    panel.innerHTML = `
      <div class="sec">
        <div class="eng-line">
          <span style="font-size:12.5px">${engLine}</span>
          ${fallback}
          <div style="flex:1"></div>
          <button class="btn" id="btn-recheck" style="padding:7px 16px;font-size:12px">${t("menu.refresh")}</button>
        </div>
        <div class="pkg-cards">${pkgs.map((p) => renderPkgCard(p, busy)).join("")}</div>
        <div class="pkg-card human-card">
          <div class="pkg-head"><b>${t("diff.human_title")}</b>
          ${es?.human_sl.installed ? `<span class="chip">${t("diff.installed")}</span>`
            : `<button class="btn primary" id="btn-human-download" ${busy ? "disabled" : ""}>${t("pkg.download", { n: es?.human_sl.size_mb ?? 95 })}</button>`}</div>
          <p class="pkg-desc">${t("diff.human_intro")}</p>
          ${es?.human_sl.installed ? "" : `<div class="dl-row" data-id="human-model"><div class="label"><span>Human SL · b18c384nbt</span><span class="pct-label"></span></div><div class="progress"><i></i></div></div>`}
        </div>
      </div>`;
    panel.querySelector("#btn-human-download")?.addEventListener("click", () => void downloadHuman());
    panel.querySelectorAll<HTMLButtonElement>("[data-switch]").forEach((b) =>
      b.addEventListener("click", async () => {
        const id = b.dataset.switch!;
        switching = id;
        panel.querySelectorAll<HTMLButtonElement>(".pkg-card button").forEach((btn) => { btn.disabled = true; });
        b.textContent = t("pkg.switching");
        try {
          await api("/api/engines/select", { id });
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
          await api("/api/engines/download", { ids: pkg.missing.map((m) => m.id) });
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
    await api("/api/engines/download", { ids: ["human-model"] });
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
  const sizes = setup.board_sizes ?? [19];
  if (!sizes.includes(sel.size)) sel.size = 19;
  const d = showDialog(`
    <h2>${t(mode === "ai" ? "ng.ai_title" : "ng.pvp_title")}</h2>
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
            <button data-v="rank" class="${sel.style === "rank" ? "on" : ""}">${t("diff.quick")}</button>
            <button data-v="human" class="${sel.style === "human" ? "on" : ""}">${t("diff.human")}</button>
          </div>
          <select id="in-difficulty" class="strength-select">${es.difficulties.map(
            (x) => `<option value="${x.id}" ${x.id === sel.diff ? "selected" : ""}>${difficultyLabel(x.id, sel.style)}</option>`,
          ).join("")}</select>
          <p class="strength-note" id="difficulty-note"></p>
          <p class="strength-note" id="difficulty-details"></p>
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
    </div>`);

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
        const available = sel.style === "human" || es.difficulties.find((x) => x.id === option.value)!.quick;
        option.disabled = !available;
        option.textContent = difficultyLabel(option.value, available ? sel.style : "human") + (available ? "" : ` · ${t("diff.human_only")}`);
      });
      const unsupported = sel.style === "rank" && !es.difficulties.find((x) => x.id === sel.diff)!.quick;
      d.querySelector("#difficulty-details")!.textContent = unsupported ? t("diff.quick_range") : difficultyDetails(sel.diff, es, sel.style);
      d.querySelector("#difficulty-high")!.textContent = /^[5-9]d$/.test(sel.diff) ? t("diff.high_dan_note") : "";
      const missing = sel.style === "human" && sel.diff !== "max" && !es.human_sl.installed;
      (d.querySelector("#human-required") as HTMLElement).hidden = !missing;
      (d.querySelector("#dlg-start") as HTMLButtonElement).disabled = missing || unsupported;
    };
    bindSeg("seg-style", (value) => {
      sel.style = value;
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

  d.querySelector("#dlg-cancel")!.addEventListener("click", closeDialog);
  d.querySelector("#dlg-start")!.addEventListener("click", async () => {
    try {
      const ib = d.querySelector("#in-black") as HTMLInputElement | null;
      const iw = d.querySelector("#in-white") as HTMLInputElement | null;
      const previous = currentGame();
      const game = await api<GameState>("/api/game/new", {
        mode,
        size: sel.size,
        difficulty: sel.diff,
        ai_style: sel.style,
        human_color: sel.color,
        time_preset: sel.time,
        komi,
        black_name: ib?.value || t("play.default_black"),
        white_name: iw?.value || t("play.default_white"),
      });
      // 首帧直接使用新尺寸，若 WS 已经收到 AI 的首手则保留更新的局面。
      if (currentGame() === previous) syncMenuGame(game);
      closeDialog();
      showScreen("play");
    } catch (e) {
      toast(errText(e), true);
    }
  });
}

// ── 棋谱库 ──
async function showRecords(): Promise<void> {
  const request = ++menuRequest;
  panelMode = "records";
  const panel = document.getElementById("menu-panel")!;
  panel.innerHTML = `<div class="sec"><h3>${t("rec.title")}</h3><div style="font-size:12px;color:var(--ink-dim)">${t("rec.loading")}</div></div>`;
  let items: RecordItem[] = [];
  try {
    items = await api<RecordItem[]>("/api/records");
  } catch (e) {
    toast(errText(e), true);
  }
  if (request !== menuRequest || !panel.isConnected) return;
  const rows = items
    .map(
      (r) => `<tr>
        <td>${escapeHtml(r.date)}</td><td>${escapeHtml(r.black)}</td><td>${escapeHtml(r.white)}</td>
        <td>${r.size ? t("board.lines", { n: r.size }) : "—"}</td>
        <td class="result-tag">${escapeHtml(r.result || "?")}</td><td>${t("rec.moves_n", { n: r.moves })}</td>
        <td><button class="btn primary" data-f="${escapeHtml(r.file)}">${t("rec.review")}</button></td>
      </tr>`,
    )
    .join("");
  panel.innerHTML = `
    <div class="sec"><div class="records-header"><h3>${t("rec.title")}</h3>
      <button class="btn" id="rec-import" data-record-import title="${t("rec.import_tip")}">${t("rec.import")}</button>
      <input id="rec-import-file" type="file" hidden></div>
      ${items.length ? `<table class="records">
        <tr><th>${t("rec.date")}</th><th>${t("rec.black")}</th><th>${t("rec.white")}</th><th>${t("board.size")}</th><th>${t("rec.result")}</th><th>${t("rec.moves")}</th><th></th></tr>
        ${rows}</table>` : `<div style="font-size:12.5px;color:var(--ink-dim);padding:8px 0">${t("rec.empty")}</div>`}
    </div>`;
  bindRecordImport(panel.querySelector("#rec-import")!, panel.querySelector("#rec-import-file")!);
  panel.querySelectorAll<HTMLButtonElement>("button[data-f]").forEach((b) =>
    b.addEventListener("click", () => {
      window.dispatchEvent(new CustomEvent("open-review", { detail: b.dataset.f }));
      showScreen("review");
    }),
  );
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
