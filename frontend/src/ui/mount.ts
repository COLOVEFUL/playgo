import { render, type VNode } from "vue";

// 原生对话框和画布测量需要同步就绪。外层卸载前，先释放嵌套的独立渲染内容。
const hosts = new Map<HTMLElement, AbortController>();

/** 临时内容开始下一次绘制或卸载前，同时解除附加在子节点上的原生监听。 */
export function viewEvents(host: HTMLElement) {
  const events = hosts.get(host);
  if (!events) throw new Error("临时视图未挂载");
  return { signal: events.signal };
}

export function renderView(node: VNode | null, host: HTMLElement) {
  if (!node) {
    for (const child of [...hosts.keys()].reverse()) {
      if (host.contains(child)) {
        hosts.get(child)?.abort();
        hosts.delete(child);
        render(null, child);
      }
    }
    return;
  }
  hosts.get(host)?.abort();
  hosts.set(host, new AbortController());
  render(node, host);
}

export function releaseViews() {
  for (const host of [...hosts.keys()].reverse()) renderView(null, host);
}
