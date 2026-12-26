import { computed, ref, useTemplateRef, watchPostEffect } from "vue";
import { curvePoints, type TrendPoint } from "../../analysis-view";
import { t } from "../../i18n";

export interface TrendSnapshot {
  points: TrendPoint[];
  total: number;
  busy: boolean;
}

export function trendReading({ points, total, busy }: TrendSnapshot) {
  const latest = points[points.length - 1];
  if (!latest || latest.n !== total) {
    return {
      valid: false,
      black: "—",
      white: "—",
      width: "0%",
      lead: t(busy ? "trend.busy" : "trend.empty"),
      source: latest ? t("trend.last", { n: latest.n }) : "",
    };
  }
  const source =
    t(latest.source === "hint" ? "trend.hint" : "trend.territory", { n: latest.n }) +
    (latest.visits ? ` · ${latest.visits} visits` : "");
  const { lead } = latest;
  const pct = latest.wr * 100;
  const black = `${pct.toFixed(1)}%`;
  const white = `${(100 - pct).toFixed(1)}%`;
  const width = `${pct}%`;
  const message =
    Math.abs(lead) < 1
      ? t("play.balanced")
      : lead > 0
        ? t("play.black_lead", { x: lead.toFixed(1) })
        : t("play.white_lead", { x: (-lead).toFixed(1) });
  return { valid: true, source, black, white, width, lead: message };
}

export function usePlayTrend(snapshot: () => TrendSnapshot) {
  const canvas = useTemplateRef<HTMLCanvasElement>("trendCanvas");
  const tooltip = ref("");
  const reading = computed(() => trendReading(snapshot()));
  function hover(event: PointerEvent) {
    const cv = canvas.value;
    if (!cv) return;
    const { points, total } = snapshot();
    const x = ((event.offsetX / cv.getBoundingClientRect().width) * cv.width - 20) / (cv.width - 40);
    const n = Math.round(x * total);
    const point = points.find((p) => p.n === n);
    tooltip.value = point ? t("trend.at", { n, rate: (point.wr * 100).toFixed(1) }) : "";
  }
  watchPostEffect(() => {
    const data = snapshot();
    tooltip.value = "";
    if (canvas.value && data.points.length) drawWinrateCurve(canvas.value, data);
  });
  return { tooltip, reading, hover };
}

function drawWinrateCurve(cv: HTMLCanvasElement, { points: winrateHist, total }: TrendSnapshot) {
  const g = cv.getContext("2d")!;
  const W = cv.width,
    H = cv.height,
    mid = (H - 22) / 2;
  g.clearRect(0, 0, W, H);
  g.fillStyle = "#c7dfe4";
  g.fillRect(0, 0, W, mid);
  g.fillStyle = "#eff5f6";
  g.fillRect(0, mid, W, mid);
  g.strokeStyle = "#527381";
  g.setLineDash([4, 5]);
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(0, mid);
  g.lineTo(W, mid);
  g.stroke();
  g.setLineDash([]);
  const points = curvePoints(winrateHist, total);
  const px = (x: number) => 20 + x * (W - 40);
  const py = (v: number) => H - 34 - v * (H - 46);
  g.strokeStyle = "#006c7a";
  g.lineWidth = 2.4;
  g.lineJoin = "round";
  g.beginPath();
  for (const p of points) {
    if (p.join) g.lineTo(px(p.x), py(p.wr));
    else g.moveTo(px(p.x), py(p.wr));
  }
  g.stroke();
  g.font = "600 22px Consolas,monospace";
  g.textAlign = "center";
  let label = -100;
  for (const p of points) {
    const x = px(p.x);
    g.fillStyle = "#006c7a";
    g.beginPath();
    g.arc(x, py(p.wr), p.n === total ? 5 : 3, 0, Math.PI * 2);
    g.fill();
    if (p.n !== total && x > label + 58 && x < W - 75) {
      g.fillText(String(p.n), Math.max(26, x), H - 6);
      label = x;
    } else if (p.n !== total && x >= W - 75 && label < W - 75) {
      g.fillText(String(p.n), W - 76, py(p.wr) > mid ? 27 : H - 42);
      label = W;
    }
  }
  g.fillStyle = "#405762";
  g.fillText(String(total), total ? W - 26 : 24, H - 6);
}
