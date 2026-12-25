import type { Sidebar, Action } from "./sidebar-view";
import { paths } from "../../icons";

// M7 对照专用。与生产组件共用状态投影，文本只经 DOM 节点写入。
function el(tag: string, attrs: Record<string, unknown> = {}, ...children: (Node | string)[]) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  node.append(...children);
  return node;
}

export function mountSidebar(root: HTMLElement, keys: HTMLElement, action: (id: Action) => void): Sidebar {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"),
    path = document.createElementNS(ns, "path");
  path.setAttribute("d", paths.refresh);
  svg.setAttribute("class", "line-icon");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.7");
  svg.setAttribute("aria-hidden", "true");
  svg.append(path);
  root.replaceChildren(
    el("div", { id: "rv-analysis-status", role: "status", "aria-live": "polite" }),
    el("button", { id: "rv-analyze", class: "btn" }, svg, el("span")),
    el("div", { id: "rv-analysis-source" }),
    el(
      "div",
      { id: "rv-job-buttons", class: "job-buttons", hidden: "" },
      el("button", { id: "rv-pause", class: "btn" }),
      el("button", { id: "rv-only", class: "btn" }),
    ),
  );
  const inputs = new AbortController();
  const button = (id: Action) => {
    const el = root.querySelector<HTMLButtonElement>("#" + id)!;
    el.addEventListener("click", () => action(id), { signal: inputs.signal });
    return el;
  };
  const redo = button("rv-analyze"),
    pause = button("rv-pause"),
    only = button("rv-only");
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
      const fingerprint = JSON.stringify({ ...data, current: undefined });
      if (fingerprint !== previous) {
        const active = keys.contains(document.activeElement) ? (document.activeElement as HTMLElement) : null;
        const focus = active?.dataset.n
          ? `[data-n="${active.dataset.n}"]`
          : active?.dataset.side
            ? `[data-side="${active.dataset.side}"]`
            : "#key-all";
        previous = fingerprint;
        const heading = el(
          "div",
          { class: "key-heading" },
          el("h3", {}, data.title),
          el("span", { class: "key-status" }, data.status),
          el("button", { id: "key-all", class: "text-action" }, data.toggle),
        );
        const sides = el(
          "div",
          { class: "pick-sides", role: "group", "aria-label": data.select },
          ...data.sides.map((s) =>
            el("button", { "data-side": s.value, "aria-pressed": s.value === data.side }, s.text),
          ),
        );
        const list = el("div", { class: "key-list" });
        for (const row of data.rows) {
          const button = el(
            "button",
            { "data-n": row.n, title: row.title, "aria-label": row.label },
            el("span", {}, row.text),
          );
          if (row.delta) button.append(el("span", { class: "key-delta", "data-sign": row.sign }, row.delta));
          button.append(el("b", {}, row.loss), el("span", { class: "try-label" }, data.retry));
          list.append(button);
        }
        keys.replaceChildren(heading, sides);
        if (data.rows.length)
          keys.append(
            el(
              "div",
              { class: "key-columns", title: data.basis },
              ...data.columns.map((c) => el("span", {}, c)),
            ),
          );
        else list.append(el("p", {}, data.empty));
        keys.append(list);
        if (active) keys.querySelector<HTMLElement>(focus)?.focus({ preventScroll: true });
      }
      keys
        .querySelectorAll<HTMLButtonElement>("[data-n]")
        .forEach((b) => b.classList.toggle("next-move", Number(b.dataset.n) === data.current));
    },
    dispose() {
      inputs.abort();
      root.replaceChildren();
      keys.replaceChildren();
    },
  };
}
