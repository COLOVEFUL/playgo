import { isScreen } from "../../app/ports";
import { computed, onMounted, onBeforeUnmount, useTemplateRef, watchPostEffect } from "vue";
import { curvePoints } from "../../analysis-view";
import { beforeLastStone } from "../../domain/format";
import { t } from "../../i18n";
import type { RecordDetail, ReviewAnalysis } from "../../types";

export interface ReviewPosition {
  index: number;
  moves: RecordDetail["moves"];
  analysis: ReviewAnalysis | null;
  locked: boolean;
}

export function curveIndex(x: number, width: number, total: number) {
  if (width <= 16) return 0;
  return Math.max(0, Math.min(total, Math.round(((x - 8) / (width - 16)) * total)));
}

/** 只负责视图定位，切谱校验、游标持久化和推荐订阅由控制器串行处理。 */
export function useReviewNavigation(source: () => ReviewPosition, navigate: (n: number) => void) {
  const curve = useTemplateRef<HTMLCanvasElement>("curve");
  const position = computed(source);
  const total = computed(() => position.value.moves.length);
  const label = computed(() => position.value.index + " / " + total.value);
  let live = false;
  function go(n: number) {
    if (live && isScreen("review") && !source().locked && Number.isInteger(n))
      navigate(Math.min(total.value, Math.max(0, n)));
  }
  function jump(event: MouseEvent) {
    const box = curve.value?.getBoundingClientRect();
    if (box) go(curveIndex(event.clientX - box.left, box.width, total.value));
  }
  function keydown(e: KeyboardEvent) {
    if (!isScreen("review") || document.querySelector("dialog[open], #session-guard")) return;
    const { moves, index, locked } = source();
    if (locked || e.defaultPrevented) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (index > 0) go(beforeLastStone(moves, index));
      return;
    }
    // 原生滑杆已自行步进并触发 input，不能重复移动。
    if (e.target instanceof HTMLInputElement && e.target.type === "range") return;
    if (e.key === "ArrowLeft") go(index - 1);
    if (e.key === "ArrowRight") go(index + 1);
  }
  function repaint() {
    if (curve.value) drawCurve(curve.value, source());
  }
  let observer: ResizeObserver;
  onMounted(() => {
    live = true;
    document.addEventListener("keydown", keydown);
    observer = new ResizeObserver(repaint);
    observer.observe(curve.value!);
  });
  onBeforeUnmount(() => {
    live = false;
    document.removeEventListener("keydown", keydown);
    observer?.disconnect();
  });
  watchPostEffect(repaint);
  return { position, total, go, jump, label };
}

// ── 胜率曲线（可点击跳转；黑上白下两极 + 50% 基线） ──
function drawCurve(cv: HTMLCanvasElement, { analysis, index: curIdx, moves }: ReviewPosition) {
  const g = cv.getContext("2d")!;
  const { width: W, height: H } = cv.getBoundingClientRect();
  if (!W || !H) return;
  const dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr);
    cv.height = Math.round(H * dpr);
  }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  // 上半黑优，下半白优，与棋盘形势标记同向。
  g.fillStyle = "#cfE3E8";
  g.fillRect(0, 0, W, H / 2);
  g.fillStyle = "#f6fafb";
  g.fillRect(0, H / 2, W, H / 2);
  g.strokeStyle = "#9FB8BE";
  g.setLineDash([4, 5]);
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(0, H / 2);
  g.lineTo(W, H / 2);
  g.stroke();
  g.setLineDash([]);
  g.font = "600 12px Consolas,monospace";
  g.fillStyle = "#355564";
  g.fillText(t("stone.black"), 10, 16);
  g.fillText(t("stone.white"), 10, H - 12);

  if (!analysis || analysis.positions.length < 1) return;
  const total = Math.max(1, moves.length);
  const px = (n: number) => 8 + (n / total) * (W - 16);
  const py = (v: number) => 8 + (1 - v) * (H - 16);

  // 曲线保持黑方视角，不对缺失段插值。
  g.strokeStyle = "#006c7a";
  g.lineWidth = 2;
  g.lineJoin = "round";
  g.beginPath();
  for (const p of curvePoints(
    analysis.positions.filter(Boolean).map((a) => ({ n: a.n, wr: a.winrate_black })),
    total,
  )) {
    if (p.join) g.lineTo(px(p.n), py(p.wr));
    else g.moveTo(px(p.n), py(p.wr));
  }
  g.stroke();

  // 当前手：竖线 + 圆点
  const cx = px(Math.min(curIdx, total));
  g.strokeStyle = "#163541";
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(cx, 4);
  g.lineTo(cx, H - 4);
  g.stroke();
  const pos = analysis.positions[curIdx];
  if (pos) {
    g.fillStyle = "#163541";
    g.beginPath();
    g.arc(cx, py(pos.winrate_black), 5, 0, 7);
    g.fill();
    g.strokeStyle = "#fff";
    g.lineWidth = 1;
    g.stroke();
  }
}
