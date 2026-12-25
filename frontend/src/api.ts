import { versionHeaders } from "./build";
/** REST + WebSocket 客户端；WS 事件通过 bus 广播。 */

import type { ErrPayload, HintData, WsEvent } from "./types";
import { t } from "./i18n";

export const bus = new EventTarget();

/** 后端结构化错误（{code, args}，文案由 i18n.errText 本地化）。 */
export class ApiError extends Error {
  code: string;
  args: Record<string, unknown>;

  constructor(code: string, args: Record<string, unknown>) {
    super(code);
    this.code = code;
    this.args = args;
  }
}

export function onWs(listener: (ev: WsEvent) => void): () => void {
  const h = (e: Event) => listener((e as CustomEvent).detail);
  bus.addEventListener("ws", h);
  return () => bus.removeEventListener("ws", h);
}

let ws: WebSocket | null = null;
let analysisEngine: string | undefined;
let opened = false;
let wsTimer: ReturnType<typeof setInterval> | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | undefined;

/** 只有服务明确确认退出后才停止重连。 */
export function disconnectWs(): void {
  clearTimeout(reconnectTimer);
  if (wsTimer) clearInterval(wsTimer);
  if (ws) {
    ws.onmessage = ws.onopen = ws.onclose = null;
    ws.close();
    ws = null;
  }
}

export function connectWs(): void {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (e) => {
    try {
      let data = JSON.parse(e.data) as WsEvent;
      if (data.type === "engine" || data.type === "engine_restarted") {
        // 断线期间可能换过引擎，重连只会补发普通 engine 事件。
        const engine = data.engine.engine;
        if (engine) {
          const id = JSON.stringify([engine.engine_id, engine.backend, engine.model, engine.version, engine.exe]);
          if (analysisEngine && analysisEngine !== id) data = { ...data, type: "engine_restarted" };
          analysisEngine = id;
        }
      }
      bus.dispatchEvent(new CustomEvent("ws", { detail: data }));
    } catch {
      /* 忽略非 JSON */
    }
  };
  ws.onclose = () => {
    reconnectTimer = setTimeout(connectWs, 1500); // 断线重连
  };
  ws.onopen = () => {
    if (opened) window.dispatchEvent(new Event("playgo-reconnected"));
    opened = true;
    if (wsTimer) clearInterval(wsTimer);
    wsTimer = setInterval(() => {
      if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "ping" }));
    }, 25000);
  };
}

export async function api<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, {
    signal,
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { ...versionHeaders, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail: string | ErrPayload | string[] = `${res.status}`;
    try {
      const j = (await res.json()) as { detail?: string | ErrPayload | string[] };
      if (j.detail) detail = j.detail;
    } catch {
      /* ignore */
    }
    // 旧服务不认识保护入口。切勿退回会静默替换原局的旧 POST。
    if (path === "/api/app/exit" && [404, 405].includes(res.status)) {
      throw new ApiError("app.exit_unavailable", {});
    }
    if (path.startsWith("/api/session/") && [404, 405].includes(res.status) && typeof detail === "string") {
      throw new Error(t("save.legacy"));
    }
    // 结构化错误（{code,args}）→ ApiError；422 校验错误是数组，其余为字符串
    if (typeof detail === "object" && !Array.isArray(detail)) {
      throw new ApiError(detail.code, detail.args ?? {});
    }
    throw new Error(typeof detail === "string" ? detail : `${res.status}`);
  }
  return (await res.json()) as T;
}

/** 推荐和只读变化图共用逐行解析，取消信号交给 fetch 关闭连接。 */
export async function* readAnalysis<T>(path: string, init: RequestInit): AsyncGenerator<T> {
  const headers = new Headers(init.headers);
  headers.set("X-PlayGo-Build", versionHeaders["X-PlayGo-Build"]);
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    const body = await res.json() as { detail: ErrPayload };
    throw new ApiError(body.detail.code, body.detail.args ?? {});
  }
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const lines = buffer.split("\n");
    buffer = done ? "" : lines.pop()!;
    for (const line of lines) {
      if (!line.trim()) continue;
      const data = JSON.parse(line) as Awaited<T> & { error?: ErrPayload };
      if (data.error) throw new ApiError(data.error.code, data.error.args ?? {});
      yield data;
    }
    if (done) return;
  }
}

/** 按行接收推荐；取消 fetch 会关闭响应流，由后端终止对应引擎查询。 */
export async function streamHint(
  path: string, signal: AbortSignal, update: (hint: HintData) => void,
  isStale?: (signal: AbortSignal) => Promise<boolean>,
  validate?: (hint: HintData & { record_version?: string | null }) => void,
): Promise<void> {
  const controller = new AbortController();
  // 首批限时；之后只在 visits 增长时续期，正常长搜索没有固定总时限。
  let waitSeconds = 32;
  let deadline = setTimeout(() => controller.abort(), waitSeconds * 1000);
  const abort = () => controller.abort();
  signal.addEventListener("abort", abort, { once: true });
  if (signal.aborted) controller.abort();
  let latest: HintData | null = null;
  try {
    for await (const data of readAnalysis<Exclude<import("./types").HintLine, { error: unknown }>>(path, { signal: controller.signal })) {
      validate?.(data);
      if (data.visits > (latest?.visits ?? 0)) {
        clearTimeout(deadline);
        waitSeconds = 17;
        deadline = setTimeout(() => controller.abort(), waitSeconds * 1000);
      }
      latest = data;
      update(data);
    }
    if (!latest) {
      // 悔棋等操作会先结束旧推荐流，再广播棋盘。首报前的空流可能只是局面已过期。
      if (signal.aborted || await isStale?.(controller.signal)) return;
      throw new ApiError("engine.not_ready", {});
    }
    if (latest.thinking) update({ ...latest, thinking: false, stop_reason: "error" });
  } catch (e) {
    if (signal.aborted) return;
    if (e instanceof ApiError && ["record.stale","review.invalid_result","engine.exited"].includes(e.code)) throw e;
    if (latest) update({ ...latest, thinking: false,
      stop_reason: controller.signal.aborted ? "idle" : "error" });
    else if (controller.signal.aborted) throw new ApiError("engine.analyze_timeout", { timeout: waitSeconds });
    else throw e;
  } finally {
    clearTimeout(deadline);
    signal.removeEventListener("abort", abort);
    controller.abort();
  }
}

export function hintProgress(h: HintData): string {
  if (h.retained) return t("hint.retained", { visits: h.visits });
  const key = h.thinking ? "hint.searching"
    : h.stop_reason === "error" ? "hint.interrupted"
    : h.stop_reason === "idle" ? "hint.stalled"
    : h.visits > h.ai_visits ? "hint.complete" : "hint.limited";
  return t(key, { visits: h.visits, budget: h.budget_visits });
}
