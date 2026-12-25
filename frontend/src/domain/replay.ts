import type { RecordDetail } from "../types";

/** 用完整规则重放到第 n 手（结果写入 grid；SGF 为合法对局）。 */
export function replay(grid: Int8Array, d: RecordDetail, n: number): void {
  for (const { point, color } of d.initial_stones ?? []) grid[point] = color;
  // 提子逻辑：用简化组气计算
  const N = d.size;
  const neighbors = (p: number) => {
    const x = p % N;
    const out: number[] = [];
    if (x > 0) out.push(p - 1);
    if (x < N - 1) out.push(p + 1);
    if (p >= N) out.push(p - N);
    if (p < N * (N - 1)) out.push(p + N);
    return out;
  };
  const tryRemove = (p: number) => {
    const color = grid[p];
    if (!color) return;
    const stack = [p];
    const group = new Set<number>();
    let libs = 0;
    while (stack.length) {
      const q = stack.pop()!;
      if (group.has(q)) continue;
      group.add(q);
      for (const nb of neighbors(q)) {
        if (grid[nb] === 0) libs++;
        else if (grid[nb] === color && !group.has(nb)) stack.push(nb);
      }
    }
    if (libs === 0) for (const s of group) grid[s] = 0;
  };
  for (let i = 0; i < n; i++) {
    const { color, point } = d.moves[i];
    if (point == null) continue;
    grid[point] = color;
    for (const nb of neighbors(point)) if (grid[nb] && grid[nb] !== color) tryRemove(nb);
  }
}

/** 只缓存一个确定的棋谱前缀。换谱、换手或重新挂载时创建新投影。 */
export class ReplayProjection {
  private previous?: { record: RecordDetail; n: number; grid: Int8Array };

  at(record: RecordDetail, n: number): Int8Array {
    if (this.previous?.record === record && this.previous.n === n) return this.previous.grid;
    const grid = new Int8Array(record.size ** 2);
    replay(grid, record, n);
    this.previous = { record, n, grid };
    return grid;
  }
}
