/** 棋具样式预览。固定示意图只用于比色，不向引擎发送请求。 */
import { paintFace, paintMarker, paintStone } from "./board-art";
import { t } from "./i18n";
import { applyKit, boards, kit, pieces, presets, signals, type BoardKit } from "./kit";
import { icon } from "./icons";
import { toast } from "./main";

function paintSample(canvas: HTMLCanvasElement, draft: BoardKit, size: number, compact = false) {
  const ctx = canvas.getContext("2d")!;
  ctx.save();
  if (!compact) ctx.scale(2, 2);
  const cell = compact ? canvas.width / 7.7 : canvas.width / 2 / (size + 1);
  if (compact) ctx.translate(-1.15 * cell, -2.28 * cell);
  paintFace(ctx, cell * (size + 1), size, cell, draft.surface);
  const stones = [[3, 2], [3, 3], [4, 3], [5, 3], [6, 3], [3, 4], [4, 4], [6, 4], [3, 6], [4, 6]];
  for (const [x,y] of stones) {
    const black = y === 6 || (y === 3 && (x === 4 || x === 5)) || (y === 4 && x === 6);
    paintStone(ctx, draft, x * cell, y * cell, cell, black ? 1 : 2, x + y * size);
  }
  [[5, 4], [7, 3], [7, 4], [5, 5], [6, 6], [3, 5]].forEach(([x, y], i) => {
    paintMarker(ctx, draft.signal, cell * x, cell * y, cell, {
      label: i === 5 ? t("played.mark") : "ABCDE"[i],
      kind: i === 0 ? "first" : i === 5 ? "played" : "hint", amount: i / 5,
    });
  });
  ctx.restore();
}

function choices(key: keyof BoardKit, list: readonly BoardKit[keyof BoardKit][]) {
  return `<section><h3>${t(`kit.${key}`)}</h3>
    <div class="kit-options ${key}">${list.map(v=>`<button data-${key}="${v}">
      <canvas width="${key === "signal" ? 270 : 144}" height="${key === "signal" ? 48 : 84}" aria-hidden="true"></canvas>
      ${t(`kit.${v}`)}</button>`).join("")}</div></section>`;
}

export function openKit(): void {
  if (document.querySelector("dialog[open]")) return;
  let draft = kit, size = 9, compare = false;
  const modal = document.createElement("dialog");
  modal.className = "kit-picker";
  modal.setAttribute("aria-labelledby", "kit-title");
  modal.innerHTML = `<div class="kit-head"><h2 id="kit-title">${t("kit.settings")}</h2>
    <button data-cancel class="icon-btn" aria-label="${t("kit.cancel")}">${icon("close")}</button></div>
    <div class="kit-body">
      <div class="kit-preview">
        <canvas id="kit-sample" width="840" height="840" aria-label="${t("kit.preview")}"></canvas>
        <div class="kit-size">${[9,13,19].map(n=>`<button data-size="${n}">${t("board.lines",{n})}</button>`).join("")}
          <label><input type="checkbox" id="kit-gray"> ${t("kit.gray")}</label></div>
        <p>${t("kit.tip")}</p>
      </div>
      <div class="kit-fields" data-layer="preset">
        <div class="kit-tabs seg">${(["preset","surface","piece","signal"] as const).map(key =>
          `<button data-layer-choice="${key}" aria-pressed="${key === "preset"}">${t(`kit.${key}`)}</button>`).join("")}</div>
        <section><h3>${t("kit.preset")}</h3><div class="kit-options preset">${presets.map((p,i)=>
          `<button data-preset="${i}"><canvas width="268" height="122" aria-hidden="true"></canvas>${t(`kit.${p.surface}`)}</button>`).join("")}</div></section>
        ${choices("surface", boards)}${choices("piece", pieces)}${choices("signal", signals)}
      </div>
    </div>
    <div class="kit-actions"><button id="kit-reset" class="btn">${t("kit.reset")}</button>
      <button data-cancel class="btn">${t("kit.cancel")}</button>
      <button class="btn primary" id="kit-apply">${t("kit.apply")}</button></div>`;
  document.body.append(modal);
  const sample = modal.querySelector<HTMLCanvasElement>("#kit-sample")!;
  const update = () => {
    paintSample(sample, compare ? { ...draft, signal: "old" } : draft, size);
    modal.querySelectorAll<HTMLButtonElement>("button[data-size], .kit-options button").forEach(button=>{
      const { preset, size: boardSize } = button.dataset;
      const selected = preset !== undefined
        ? Object.entries(presets[Number(preset)]).every(([k,v])=>draft[k as keyof BoardKit] === v)
        : boardSize !== undefined ? size === Number(boardSize)
        : Object.entries(draft).some(([k,v])=>button.dataset[k] === v);
      button.setAttribute("aria-pressed",String(selected));
    });
  };
  modal.querySelectorAll<HTMLButtonElement>(".kit-options button").forEach(button=>{
    const canvas = button.querySelector("canvas")!;
    const ctx = canvas.getContext("2d")!;
    const { preset, surface, piece, signal } = button.dataset;
    if (preset !== undefined) paintSample(canvas,presets[Number(preset)],9,true);
    if (surface) {
      ctx.translate(-104,-144);
      paintFace(ctx,840,19,42,surface as BoardKit["surface"]);
    }
    if (piece) {
      const style = { ...draft, piece: piece as BoardKit["piece"] };
      paintStone(ctx,style,45,35,65,1);
      paintStone(ctx,style,98,47,65,2);
    }
    if (signal) {
      [..."ABCDE",t("played.mark")].forEach((label,i) => paintMarker(ctx,signal as BoardKit["signal"],
        i * 45 + 22,24,44,{label,kind:i===0?"first":i===5?"played":"hint",amount:Math.max(0,i-1)/3}));
    }
  });
  modal.onclick = e => {
    const button = (e.target as Element).closest("button");
    if (!button) return;
    if (button.dataset.layerChoice) {
      modal.querySelector<HTMLElement>(".kit-fields")!.dataset.layer = button.dataset.layerChoice;
      modal.querySelectorAll("[data-layer-choice]").forEach(el => el.setAttribute("aria-pressed", String(el === button)));
      return;
    }
    if (button.hasAttribute("data-cancel")) return modal.close();
    if (button.id === "kit-apply") {
      if (!applyKit(draft)) toast(t("kit.unsaved"), true);
      return modal.close();
    }
    const { preset, size: boardSize } = button.dataset;
    if (boardSize) size = Number(boardSize);
    if (button.id === "kit-reset") draft = presets[0];
    else if (preset !== undefined) draft = presets[Number(preset)];
    else for (const key of ["surface","piece","signal"] as const) {
      if (button.dataset[key]) draft = { ...draft, [key]: button.dataset[key] };
    }
    update();
  };
  modal.querySelector<HTMLInputElement>("#kit-gray")!.onchange = e => {
    modal.classList.toggle("grayscale", (e.target as HTMLInputElement).checked);
  };
  modal.onkeydown = e => {
    e.stopPropagation();
    if (e.code === "KeyG" && !e.repeat && !e.ctrlKey && !e.altKey && !e.metaKey) { compare = true; update(); }
  };
  const reset = () => { if (compare) { compare = false; update(); } };
  modal.onkeyup = e => { if (e.code === "KeyG") reset(); };
  window.addEventListener("blur", reset);
  modal.onclose = () => {
    window.removeEventListener("blur", reset);
    modal.remove();
  };
  update();
  modal.showModal();
}
