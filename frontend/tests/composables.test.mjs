import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";
const vite = await createServer({
  configFile: false,
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
const { useNewGame } = await vite.ssrLoadModule("/src/features/desk/useNewGame.ts");
const { trendReading } = await vite.ssrLoadModule("/src/features/play/usePlayTrend.ts");
const { curveIndex } = await vite.ssrLoadModule("/src/features/review/useReviewNavigation.ts");
after(() => vite.close());

function setup(overrides = {}) {
  return useNewGame({
    mode: "ai",
    sizes: [9, 13, 19],
    initial: { size: 19, time: "standard", diff: "10k", color: 1, style: "rank" },
    es: {
      human_sl: { installed: false },
      difficulties: [
        { id: "10k", quick: true },
        { id: "7d", quick: false },
        { id: "max", quick: true },
      ],
    },
    remember() {},
    ...overrides,
  });
}

test("小棋盘保留贴目，切换棋风实时检查缺少模型与级别限制", () => {
  const game = setup();
  game.sel.komi = 0.5;
  game.small();
  assert.deepEqual([game.sel.size, game.sel.time, game.sel.komi], [9, "free", 0.5]);
  assert.equal(game.blocked.value, false);
  game.chooseStyle("human");
  assert.equal(game.missing.value, true);
  game.sel.diff = "7d";
  game.chooseStyle("rank");
  assert.equal(game.missing.value, false);
  assert.equal(game.blocked.value, true);
  assert.equal(game.ranks.value[1].disabled, true);
  game.sel.diff = "max";
  game.chooseStyle("human");
  assert.equal(game.blocked.value, false);
});

test("上次成功配置独立于开局草稿，提交时冻结，重复提交与窗口卸载有保护", async () => {
  let finish;
  const seen = [];
  const previous = {
    size: 13,
    time: "blitz",
    komi: 6.5,
    black: "甲",
    white: "乙",
    color: 1,
    style: "rank",
    diff: "10k",
  };
  const game = setup({
    mode: "pvp",
    previous,
    start: (draft, current) => {
      seen.push({ draft, current });
      return new Promise((done) => {
        finish = done;
      });
    },
  });
  game.repeat();
  assert.deepEqual({ ...game.sel }, previous);
  const request = game.submit();
  game.sel.black = "丙";
  await game.submit();
  assert.equal(seen.length, 1);
  assert.deepEqual(seen[0].draft, previous);
  assert.equal(previous.black, "甲");
  assert.equal(seen[0].current(), true);
  game.dispose();
  assert.equal(seen[0].current(), false);
  finish();
  await request;
  await game.submit();
  assert.equal(seen.length, 1);
});

test("实战估计区分真实零值和未分析，保留历史手数", () => {
  const points = [{ n: 3, wr: 0, lead: -2, source: "hint", visits: 123 }];
  const valid = trendReading({ points, total: 3, busy: false });
  assert.deepEqual([valid.black, valid.white, valid.valid], ["0.0%", "100.0%", true]);
  assert.match(valid.source, /123 visits/);
  const missing = trendReading({ points, total: 4, busy: false });
  assert.deepEqual([missing.valid, missing.black, missing.white], [false, "—", "—"]);
  assert.match(missing.source, /3/);
  assert.notEqual(missing.lead, trendReading({ points, total: 4, busy: true }).lead);
});

test("曲线点击扣除两端留白后按真实手数定位，并对越界位置截断", () => {
  assert.deepEqual(
    [-5, 8, 150, 292, 301].map((x) => curveIndex(x, 300, 60)),
    [0, 0, 30, 60, 60],
  );
  assert.equal(curveIndex(8, 16, 60), 0);
});
