import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

// 用项目已有的 Vite 加载 TypeScript；不启动 HTTP 服务或真实棋局。
const vite = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
after(() => vite.close());
const { winrateChange, hintBackground } = await vite.ssrLoadModule("/src/hint-style.ts");
const { assessMove, topPick } = await vite.ssrLoadModule("/src/move-grade.ts");
const { carryReviewHints, streamPositionHints } = await vite.ssrLoadModule("/src/hint-history.ts");
const { difficultyDetails, difficultySummary } = await vite.ssrLoadModule("/src/difficulty.ts");

test("TensorRT 与 OpenCL 的 TF3 采用 GPU 预算，开局显示完整权重，侧栏保留网络名", () => {
  const model = "kata1-tf3-b11c768-s12802M-d6703M.bin.gz";
  for (const backend of ["tensorrt", "opencl"]) {
    const status = {
      engine: { backend, model, gpu: true },
      difficulties: [{ id: "max", visits: 800, cpu_visits: 160 }],
    };
    const full = difficultyDetails("max", status);
    const short = difficultySummary("max", status);
    assert.ok(full.includes(model));
    assert.ok(short.includes("tf3-b11c768"));
    assert.ok(!short.includes(".bin.gz"));
    for (const text of [full, short]) {
      assert.ok(text.includes(backend));
      assert.ok(text.includes("800"));
    }
  }
});

function report(n, color, root, point = 0) {
  return {
    move_count: n, to_play: color, winrate_black: root, visits: 80, thinking: false,
    score_lead_black: 2, recommend_pass: false,
    moves: [{ order: 0, point, winrate_black: root + 0.01, score_lead_black: 2.5 }],
  };
}

test("先按落子方做差再取整，显示正负百分点并消除负零", () => {
  assert.equal(winrateChange(0.52, 0.551, 1), "+3.1");
  assert.equal(winrateChange(0.52, 0.551, 2), "−3.1");
  assert.equal(winrateChange(0.52, 0.5135, 2), "+0.7");
  assert.equal(winrateChange(0.52, 0.5196, 1), "0.0");
  assert.equal(winrateChange(0, 1, 2), "−100.0");
});

function estimate(winrate_black, score_lead_black) {
  return { winrate_black, score_lead_black };
}

test("推荐和整谱共用一选作基准，两项损失取较差一档且边界归入下一档", () => {
  for (const color of [1, 2]) {
    const hint = report(7, color, 0.49);
    const pick = hint.moves[0];
    const review = { n: 7, best: pick, ...estimate(0.49, 2) };
    const sign = color === 1 ? 1 : -1;
    for (const [win, points, grade] of [
      [0.99, 0.49, "good"], [1, 0, "normal"], [0, 0.5, "normal"],
      [3, 0, "slow"], [0, 1, "slow"], [8, 0.5, "doubtful"], [1, 2, "doubtful"],
      [15, 0, "bad"], [0, 5, "bad"], [-2, 7, "bad"], [16, -2, "bad"],
    ]) {
      const after = estimate(0.5 - sign * win / 100, 2.5 - sign * points);
      const result = assessMove(hint, after, 8, color);
      assert.deepEqual(result, assessMove(review, after, 8, color));
      assert.equal(result.grade, grade);
      assert.equal(result.winLoss, Math.max(0, win));
      assert.equal(result.pointLoss, Math.max(0, points));
    }
  }
});

test("黑白双方接近必胜或必败时，不能因胜率几乎不变而忽略大幅损目", () => {
  for (const color of [1, 2]) {
    const sign = color === 1 ? 1 : -1;
    for (const [win, lead] of [[0, -22], [0.0001, -18], [0.9999, 18], [1, 22]]) {
      const before = report(1, color, win);
      Object.assign(before.moves[0], estimate(win, lead));
      const after = estimate(win, lead - 6 * sign);
      const result = assessMove(before, after, 8, color);
      assert.equal(result.grade, "bad");
      assert.equal(result.byPoints, true);
      assert.equal(result.winLoss, 0);
      assert.equal(result.pointLoss, 6);
      assert.notEqual(hintBackground(result), hintBackground(assessMove(before, after, 0, color)));
    }
  }
});

test("一选按引擎排序，包含 0 点和停一手，不拼接不同候选的胜率与目差", () => {
  const before = report(7, 2, 0.49);
  before.moves.unshift({ order: 1, point: 8, ...estimate(0.45, 4.5) });
  assert.equal(topPick(before).point, 0);
  assert.equal(assessMove(before, before.moves[0], 8, 2).grade, "doubtful");
  assert.equal(assessMove(before, estimate(0.61, 10), 0, 2).grade, "preferred");
  before.recommend_pass = true;
  before.pass_winrate_black = 0.45;
  before.pass_score_lead_black = -0.5;
  const best = topPick(before);
  assert.equal(best.point, null);
  for (const position of [before, { best, ...estimate(0.49, 2) }]) {
    assert.equal(assessMove(position, best, null, 2).grade, "preferred");
    assert.equal(assessMove(position, estimate(0.45, 4.5), 0, 2).grade, "bad");
  }
});

test("旧缓存缺少一选目差时改用落子前局面，缺失估计或棋色不符时不猜评级", () => {
  const before = { ...estimate(0.5, 4), best: { point: 9, winrate_black: 0.8 } };
  const after = estimate(0.49, 2.5);
  const result = assessMove(before, after, 0, 1);
  assert.equal(result.grade, "slow");
  assert.equal(result.againstPick, false);
  assert.equal(result.winLoss, 1);
  assert.equal(assessMove(before, estimate(0.5, null), 0, 1), null);
  assert.equal(assessMove(before, estimate(NaN, 0), 0, 1), null);
  assert.equal(assessMove(report(7, 2, 0.49), after, 0, 1), null);
});

function response(data) {
  return new Response(JSON.stringify(data) + "\n");
}

function mockFetch(t, handler) {
  const original = globalThis.fetch;
  globalThis.fetch = handler;
  t.after(() => { globalThis.fetch = original; });
}

test("复用同一前缀的最新推荐，改走后补算一次，旧服务返回当前局面时不误判", async (t) => {
  const game = { id: "test", size: 9, komi: 6.5, moves: [] };
  const requests = [];
  let current = report(0, 1, 0.52);
  let previous;
  mockFetch(t, async path => {
    requests.push(path);
    return response(path.endsWith("/stream") ? current : previous);
  });
  async function hints() {
    const updates = [];
    await streamPositionHints(game, game.moves.length, new AbortController().signal, h => updates.push(h));
    return updates.at(-1);
  }
  assert.equal((await hints()).previous, undefined);
  game.moves.push({ color: 1, point: 0 });
  current = report(1, 2, 0.55);
  assert.equal((await hints()).previous.before.winrate_black, 0.52);
  assert.deepEqual(requests, ["/api/game/hint/stream", "/api/game/hint/stream"]);
  game.moves = [{ color: 1, point: 3 }, { color: 2, point: null }];
  current = report(2, 1, 0.6);
  previous = report(1, 2, 0.49);
  const last = (await hints()).previous;
  assert.equal(last.point, null);
  assert.equal(last.before.winrate_black, 0.49);
  assert.equal(requests.at(-1), "/api/game/hint?previous=true");
  game.id = "new";
  previous = current;
  assert.equal((await hints()).previous.before, "legacy");
});

test("复盘仅请求落子前的前缀，导航后丢弃迟到的补算结果", async (t) => {
  const record = { file: "demo.sgf", size: 9, komi: 0.5,
    moves: [{ color: 2, point: 0 }, { color: 1, point: 4 }] };
  const controller = new AbortController();
  const updates = [];
  const paths = [];
  mockFetch(t, async path => {
    paths.push(path);
    if (path.includes("/stream")) return response(report(1, 1, 0.6));
    controller.abort();
    return response(report(0, 2, 0.55));
  });
  await streamPositionHints(record, 1, controller.signal, h => updates.push(h));
  assert.deepEqual(paths, [
    "/api/review/hint/stream?file=demo.sgf&moves=1", "/api/review/hint?file=demo.sgf&moves=0",
  ]);
  assert.equal(updates.length, 1);
  assert.deepEqual(updates[0].previous, { color: 2, point: 0, before: "pending" });
});

test("从白先复盘点击一选试下，上一手沿用点击前的推荐", async (t) => {
  const record = { file: "trial.sgf", size: 9, komi: 0.5, initial_player: 2, moves: [] };
  const trial = { id: "trial", size: 9, komi: 0.5, review_source: { file: record.file, moves: 0 },
    moves: [{ color: 2, point: 0 }] };
  const paths = [];
  mockFetch(t, async path => {
    paths.push(path);
    return response(path.includes("review") ? report(0, 2, 0.52) : report(1, 1, 0.48));
  });
  const { signal } = new AbortController();
  await streamPositionHints(record, 0, signal, () => {});
  carryReviewHints(record, trial);
  const updates = [];
  await streamPositionHints(trial, 1, signal, h => updates.push(h));
  const { point, before } = updates[0].previous;
  assert.equal(assessMove(before, updates[0], point, 2).grade, "preferred");
  assert.equal(before.winrate_black, 0.52);
  assert.equal(paths.length, 2);
});

test("整谱已有完整一选时直接复用，不额外发起低预算快搜", async (t) => {
  const before = { n: 0, ...estimate(0.9999, 22), best: { point: null, ...estimate(0.9999, 25) } };
  const record = { file: "cached.sgf", size: 9, komi: 0.5, moves: [{ color: 1, point: 0 }],
    analysis: { positions: [before] } };
  const paths = [];
  mockFetch(t, async path => {
    paths.push(path);
    return response({ ...report(1, 2, 0.9999), score_lead_black: 19 });
  });
  const updates = [];
  await streamPositionHints(record, 1, new AbortController().signal, h => updates.push(h));
  assert.deepEqual(paths, ["/api/review/hint/stream?file=cached.sgf&moves=1"]);
  const current = updates[0];
  assert.equal(current.previous.before, before);
  assert.equal(assessMove(before, current, 0, 1).grade, "bad");
});
