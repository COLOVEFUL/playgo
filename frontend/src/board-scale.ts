/** 以自适应为基准记住相对档位。像素边长由每个棋盘的实际空间决定。 */
import { t } from "./i18n";
import { icon } from "./icons";

const key = "playgo.boardScale";
const min = -8, max = 2;

export function parseScale(value: string | null): number {
  const n = Number(value);
  return Number.isInteger(n) && n >= min && n <= max ? n : 0;
}

function savedScale(): number {
  try { return parseScale(localStorage.getItem(key)); }
  catch { return 0; }
}

let level = savedScale();

function sync(control: HTMLElement) {
  const slider = control.querySelector("input")!;
  slider.value = String(level);
  const label = level === 0 ? t("scale.auto")
    : t(level < 0 ? "scale.smaller" : "scale.larger", { n: Math.abs(level) });
  slider.setAttribute("aria-valuetext", label);
  slider.title = t("scale.title") + " · " + label;
  control.querySelector<HTMLButtonElement>("[data-scale=less]")!.disabled = level === min;
  control.querySelector<HTMLButtonElement>("[data-scale=more]")!.disabled = level === max;
  control.querySelector<HTMLButtonElement>("[data-scale=reset]")!.disabled = level === 0;
  control.classList.toggle("adjusted", level !== 0);
}

function layout() {
  const style = document.documentElement.style;
  style.setProperty("--board-shrink", String(Math.max(0, level / min)));
  style.setProperty("--board-grow", String(Math.max(0, level / max)));
}

function adjust(n: number) {
  const next = Math.max(min, Math.min(max, n));
  if (next === level) return;
  level = next;
  layout();
  document.querySelectorAll<HTMLElement>(".board-scale").forEach(sync);
  try {
    if (level === 0) localStorage.removeItem(key);
    else localStorage.setItem(key, String(level));
  } catch { /* 存储受限时仍保留当前页面的选择 */ }
}

function expand(control: HTMLElement, open: boolean) {
  const toggle = control.querySelector<HTMLButtonElement>("[data-scale=toggle]")!;
  toggle.setAttribute("aria-expanded", String(open));
  toggle.innerHTML = icon(open ? "close" : "resize");
  toggle.title = t(open ? "scale.close" : "scale.title");
  toggle.setAttribute("aria-label", toggle.title);
  control.classList.toggle("expanded", open);
}

export function collapseScale() {
  document.querySelectorAll<HTMLElement>(".board-scale.expanded").forEach(el => expand(el, false));
}

/** 主屏、重下和双盘各自挂载。仅在用户调整时同步其他仍在页面中的控件。 */
export function boardScaleControl(): HTMLElement {
  const control = document.createElement("div");
  control.className = "board-scale";
  control.setAttribute("role", "group");
  control.setAttribute("aria-label", t("scale.title"));
  const button = (action: "less" | "more" | "reset", glyph: "minus" | "plus" | "reset") => {
    const title = t(`scale.${action}`);
    return `<button type="button" data-scale="${action}" title="${title}" aria-label="${title}">${icon(glyph)}</button>`;
  };
  control.innerHTML = `
    <div class="scale-tools">
      <span>${t("scale.title")}</span>
      ${button("less", "minus")}
      <input type="range" min="${min}" max="${max}" step="1" aria-label="${t("scale.title")}">
      ${button("more", "plus")}
      ${button("reset", "reset")}
    </div>
    <button type="button" data-scale="toggle"></button>`;
  const slider = control.querySelector("input")!;
  slider.oninput = () => adjust(slider.valueAsNumber);
  control.onclick = event => {
    const action = (event.target as Element).closest("button")?.dataset.scale;
    if (action === "toggle") {
      const open = !control.classList.contains("expanded");
      expand(control, open);
      if (open) slider.focus({ preventScroll: true });
    } else if (action) {
      adjust(action === "reset" ? 0 : level + (action === "more" ? 1 : -1));
      if (control.classList.contains("expanded")) slider.focus({ preventScroll: true });
    }
  };
  control.onkeydown = event => {
    if (event.key === "Escape" && control.classList.contains("expanded")) {
      event.preventDefault();
      event.stopPropagation();
      expand(control, false);
      control.querySelector<HTMLButtonElement>("[data-scale=toggle]")!.focus({ preventScroll: true });
    } else if (event.target === slider && event.key.startsWith("Arrow")) {
      event.stopPropagation();
    }
  };
  expand(control, false);
  sync(control);
  layout();
  return control;
}
