/** 以自适应为基准记住相对档位。像素边长由每个棋盘的实际空间决定。 */
import { ref } from "vue";

const key = "playgo.boardScale";
export const min = -8,
  max = 2;

export function parseScale(value: string | null): number {
  const n = Number(value);
  return Number.isInteger(n) && n >= min && n <= max ? n : 0;
}

function savedScale(): number {
  try {
    return parseScale(localStorage.getItem(key));
  } catch {
    return 0;
  }
}

export const level = ref(savedScale());
export const opened = ref<symbol | null>(null);
export function collapseScale() {
  opened.value = null;
}

export function layout() {
  const style = document.documentElement.style;
  style.setProperty("--board-shrink", String(Math.max(0, level.value / min)));
  style.setProperty("--board-grow", String(Math.max(0, level.value / max)));
}

export function adjust(n: number) {
  if (!Number.isInteger(n)) return;
  const next = Math.max(min, Math.min(max, n));
  if (next === level.value) return;
  level.value = next;
  layout();
  try {
    if (next === 0) localStorage.removeItem(key);
    else localStorage.setItem(key, String(next));
  } catch {
    /* 存储受限时仍保留当前页面的选择 */
  }
}
