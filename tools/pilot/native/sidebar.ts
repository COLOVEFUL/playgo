import type { Sidebar, Action } from "./sidebar-view";
import { icon } from "../../icons";

export function mountSidebar(root: HTMLElement, keys: HTMLElement, action: (id: Action) => void): Sidebar {
  root.innerHTML = `<div id="rv-analysis-status" role="status" aria-live="polite"></div>
    <button class="btn" id="rv-analyze">${icon("refresh")}<span></span></button>
    <div id="rv-analysis-source"></div>
    <div id="rv-job-buttons" class="job-buttons" hidden>
      <button class="btn" id="rv-pause"></button>
      <button class="btn" id="rv-only"></button>
    </div>`;
  const inputs = new AbortController();
  const button = (id: Action) => {
    const el = root.querySelector<HTMLButtonElement>("#" + id)!;
    el.addEventListener("click", () => action(id), {signal: inputs.signal});
    return el;
  };
  const redo = button("rv-analyze"), pause = button("rv-pause"), only = button("rv-only");
  const status = root.querySelector<HTMLElement>("#rv-analysis-status")!;
  let previous = "";
  return {
    task(data) {
      root.querySelector<HTMLElement>("#rv-job-buttons")!.hidden = !data.running;
      pause.disabled = only.disabled = data.disabled;
      pause.textContent = data.pause;
      only.textContent = data.only;
      redo.hidden = data.busy;
      redo.disabled = data.disabled || data.busy;
      redo.title = data.title;
      redo.setAttribute("aria-label", data.title);
      redo.querySelector("span")!.textContent = data.redo;
      status.setAttribute("aria-busy", String(data.busy));
      status.dataset.state = data.state;
      root.querySelector<HTMLElement>("#rv-analysis-source")!.textContent = data.source;
      if (status.textContent !== data.text) status.textContent = data.text;
    },
    keys(data) {
      // 仅输出词典及数值派生的标签。重建时保留同一按钮的焦点。
      const html = `<div class="key-heading"><h3>${data.title}</h3><span class="key-status">${data.status}</span>
        <button class="text-action" id="key-all">${data.toggle}</button></div>
        <div class="pick-sides" role="group" aria-label="${data.select}">
          ${data.sides.map(s => `<button data-side="${s.value}" aria-pressed="${s.value === data.side}">${s.text}</button>`).join("")}
        </div>
        ${data.rows.length ? `<div class="key-columns" title="${data.basis}">${data.columns.map(c => `<span>${c}</span>`).join("")}</div>` : ""}
        <div class="key-list">${data.rows.map(r => `<button data-n="${r.n}" title="${r.title}" aria-label="${r.label}">
          <span>${r.text}</span>${r.delta ? `<span class="key-delta" data-sign="${r.sign}">${r.delta}</span>` : ""}
          <b>${r.loss}</b><span class="try-label">${data.retry}</span></button>`).join("") || `<p>${data.empty}</p>`}</div>`;
      if (html !== previous) {
        const active = keys.contains(document.activeElement) ? document.activeElement as HTMLElement : null;
        const focus = active?.dataset.n ? `[data-n="${active.dataset.n}"]` :
          active?.dataset.side ? `[data-side="${active.dataset.side}"]` : "#key-all";
        keys.innerHTML = previous = html;
        if (active) keys.querySelector<HTMLElement>(focus)?.focus({preventScroll:true});
      }
      keys.querySelectorAll<HTMLButtonElement>("[data-n]").forEach(b =>
        b.classList.toggle("next-move", Number(b.dataset.n) === data.current));
    },
    dispose() { inputs.abort(); root.replaceChildren(); keys.replaceChildren(); },
  };
}
