export function fmtClock(sec: number, inByo: boolean): string {
  if (sec < 0) return "∞";
  const s = Math.max(0, Math.ceil(sec));
  if (inByo || s < 60) return `${s}`;
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export const LET = "ABCDEFGHJKLMNOPQRST";
export function coordName(point: number, size: number): string {
  const x = point % size;
  const y = Math.floor(point / size);
  return `${LET[x]}${size - y}`;
}

/** 从第 end 手往前，越过末尾停着，返回最近一次落子之前的手数。 */
export function beforeLastStone(moves: { point: number | null }[], end = moves.length): number {
  while (end > 0 && moves[end - 1].point === null) end--;
  return Math.max(0, end - 1);
}
