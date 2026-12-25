import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import { createServer as createVite, loadConfigFromFile } from "vite";

test("开发代理保留退出请求的同源地址", async (t) => {
  // 用临时回显服务代替实际后端，退出请求绝不发往用户实例。
  async function listen(handler) {
    const server = createServer(handler);
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    t.after(() => server.close());
    return `http://127.0.0.1:${server.address().port}`;
  }
  const target = await listen((req, res) => {
    res.end(JSON.stringify({ host: req.headers.host, origin: req.headers.origin }));
  });
  const { config } = await loadConfigFromFile({ command: "serve", mode: "development" });
  const api = config.server.proxy["/api"];
  const vite = await createVite({
    configFile: false,
    server: {
      middlewareMode: true, hmr: false, ws: false, watch: null,
      proxy: { "/api": typeof api === "string" ? target : { ...api, target } },
    },
    optimizeDeps: { noDiscovery: true },
  });
  t.after(() => vite.close());
  const origin = await listen(vite.middlewares);
  const response = await fetch(origin + "/api/app/exit", {
    method: "POST", headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ revision: "test" }),
  });
  assert.deepEqual(await response.json(), { host: new URL(origin).host, origin });
});
