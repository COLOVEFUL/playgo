/** 棋盘、列表及棋具预览共用的画笔。棋子和标记在单格 32 单位的局部坐标中绘制。 */
import { mix, palette, signalFill, type BoardKit } from "./kit";

type Brush = CanvasRenderingContext2D;
type Fill = string | CanvasGradient;

function randomFrom(seed: number) {
  return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
}

function ramp(g: CanvasGradient, stops: [number, string][]) {
  for (const [at, color] of stops) g.addColorStop(at, color);
  return g;
}

function disc(ctx: Brush, x: number, y: number, r: number, fill: Fill) {
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, 2 * Math.PI);
  ctx.fill();
}

function outline(ctx: Brush, r: number, color: string, width: number) {
  ctx.lineWidth = width;
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, 2 * Math.PI);
  ctx.stroke();
}

const faces = {
  kaya: ["#F1C88D", "#E8B975", "#EEC083", "#DFA966", "#56381D", "#5D3D21"],
  maple: ["#EAD0AD", "#F6E3C8", "#EDD7B9", "#F0DCC2", "#664D36", "#624B34"],
  slate: ["#445B69", "#394F60", "#344756", "#283B49", "#91A7B2", "#DAE1E4"],
  paper: ["#F5F2E9", "#F5F2E9", "#F5F2E9", "#F5F2E9", "#3D4040", "#56544E"],
};

export function paintFace(ctx: Brush, side: number, n: number, margin: number, surface: BoardKit["surface"]) {
  const random = randomFrom(722);
  const [a, b, c, d, grid, label] = faces[surface];
  ctx.save();
  ctx.fillStyle = ramp(ctx.createLinearGradient(0, 0, side, side / 4),
    [[0, a], [.34, b], [.62, c], [1, d]]);
  ctx.fillRect(0, 0, side, side);
  if (surface === "kaya" || surface === "maple") {
    const maple = surface === "maple";
    for (let i = 0; i < 350; i++) {
      const x = random() * side;
      const dx = side * Math.sin(37 * x / side) * (maple ? .026 : .005);
      ctx.lineWidth = (.32 + random() * 1.1) * side / 640;
      ctx.strokeStyle = i % 3 ? "#693305" : "#FFFFD8";
      ctx.globalAlpha = (.015 + random() * .055) * (maple ? .68 : 1);
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.bezierCurveTo(x + dx, side * .28, x - dx, side * .72, x + dx * .4, side);
      ctx.stroke();
    }
  } else {
    ctx.globalAlpha = .085;
    for (let i = 0; i < 2400; i++) {
      ctx.fillStyle = i % 2 ? "#DFE6ED" : grid;
      ctx.fillRect(random() * side, random() * side, .7, random() * 1.6);
    }
  }
  ctx.globalAlpha = 1;
  const cell = (side - 2 * margin) / (n - 1);
  const end = side - margin;
  const pos = (i: number) => margin + (i - 1) * cell;
  ctx.strokeStyle = grid;
  ctx.fillStyle = label;
  ctx.lineWidth = Math.max(.9, Math.min(1.45, cell * .034));
  const fs = Math.max(9, Math.min(17, cell * .39, margin * .49));
  // 外沿与最外一排棋子之间居中，避免两位数坐标挨住边角棋子。
  const inset = (margin - cell * .49) / 2;
  ctx.font = `500 ${fs}px "Segoe UI", sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.beginPath();
  for (let i = 1; i <= n; i++) {
    const s = pos(i);
    ctx.moveTo(s, margin); ctx.lineTo(s, end);
    ctx.moveTo(margin, s); ctx.lineTo(end, s);
    for (const at of [inset, side - inset]) {
      ctx.fillText("ABCDEFGHJKLMNOPQRST"[i - 1], s, at);
      ctx.fillText(String(n + 1 - i), at, s, inset * 1.82);
    }
  }
  ctx.stroke();
  ctx.lineWidth *= 1.48;
  ctx.strokeRect(margin, margin, end - margin, end - margin);
  if ([9, 13, 19].includes(n)) {
    const low = n === 9 ? 3 : 4, mid = (n + 1) / 2;
    const stars = n === 19 ? [low, mid, n + 1 - low] : [low, n + 1 - low];
    const r = Math.min(6, Math.max(2.15, cell * .1));
    for (const x of stars) for (const y of stars) disc(ctx, pos(x), pos(y), r, grid);
    if (n !== 19) disc(ctx, pos(mid), pos(mid), r, grid);
  }
  ctx.restore();
}

const tones = {
  shell: [["#54585D", "#32363B", "#181A1E", "#090A0D", "#1B1D21"],
    ["#FFFFFF", "#FFFDF8", "#FAF8F1", "#EBE6DC", "#C6C0B6"]],
  jade: [["#394645", "#1A2826", "#101B1A", "#101917", "#32443D"],
    ["#FFFFFF", "#F9FCF8", "#F4F8F2", "#DBE7E0", "#B4C4BB"]],
  glass: [["#465366", "#232C3E", "#0F1528", "#050916", "#465469"],
    ["#FFFFFF", "#F1F7FF", "#DEEAF7", "#BDCADE", "#FBFDFF"]],
};

export function paintStone(ctx: Brush, kit: BoardKit, x: number, y: number, cell: number,
  color: number, alpha = 1, seed = 0) {
  const { piece } = kit, black = color === 1;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(cell / 32, cell / 32);
  ctx.globalAlpha *= alpha;
  if (piece === "print") {
    disc(ctx, 0, 0, black ? 15.15 : 14.6, black ? "#181B1C" : "#fff");
    if (!black) outline(ctx, 14.6, "#141615", 1.65);
  } else {
    const shadow = ramp(ctx.createRadialGradient(1, 2.5, 10, 1, 2.5, 19),
      [[0, "#120A0699"], [.55, "#190B084D"], [1, "#210F0800"]]);
    disc(ctx, 1, 2.5, 19, shadow);
    const [a, b, c, d, e] = tones[piece][black ? 0 : 1];
    disc(ctx, 0, 0, 15.25, ramp(ctx.createRadialGradient(-5, -6, 1, 0, 0, 15.5),
      [[0, a], [.28, b], [.58, c], [.86, d], [1, e]]));
    if (piece === "glass") {
      ctx.fillStyle = ramp(ctx.createLinearGradient(-2, -14, 0, -3), [[0, "#ffffffa0"], [1, "#ffffff0d"]]);
      ctx.fill(new Path2D("M-12 -3 C-10 -15 5 -17 11 -7 Q5 -11 -1 -7 Q-10 -1 -12 -3"));
      ctx.strokeStyle = "#EDFAFF86";
      ctx.lineWidth = .85;
      ctx.stroke(new Path2D("M-6 12 Q5 15 12 3"));
    } else if (piece === "shell" && !black) {
      ctx.beginPath();
      ctx.arc(0, 0, 14, 0, 2 * Math.PI);
      ctx.clip();
      ctx.rotate(((seed * 73) % 90 - 45) * Math.PI / 180);
      ctx.strokeStyle = "#93866F1C";
      ctx.lineWidth = .75;
      ctx.beginPath();
      for (let i = -18; i < 17; i += 3.5) {
        ctx.moveTo(i, 17); ctx.quadraticCurveTo(i + 6, 4, i + 3, -17);
      }
      ctx.stroke();
    } else if (piece === "shell") {
      ctx.fillStyle = "#FFFFFF16";
      ctx.rotate(-.56);
      ctx.beginPath();
      ctx.ellipse(0, -9, 6.1, 2.5, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  if (black && kit.surface === "slate") outline(ctx, 15.1, "#BED3E4CD", .9);
  ctx.restore();
}

export type Marker = { label: string; kind: "first" | "hint" | "played" | "mine"; amount?: number; shared?: boolean };

export function paintMarker(ctx: Brush, signal: BoardKit["signal"], x: number, y: number, cell: number,
  { label, kind, amount = 0, shared = false }: Marker) {
  const style = palette[signal];
  const first = kind === "first", played = kind === "played";
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(cell / 32, cell / 32);
  let ink = "#fff", size = 16.5;
  if (kind === "mine") {
    disc(ctx, 0, 0, 13.5, "#FFF4D7"); outline(ctx, 13, "#48260E", 2);
    ink = "#3D271C";
  } else if (signal === "old") {
    disc(ctx, 0, 0, 14.65, played ? "rgba(20,85,63,.55)" : signalFill(signal, amount));
    outline(ctx, 14.65, first ? "#EFD48B" : "#B9D7C5", first ? 2 : 1.2);
    if (first) outline(ctx, 12, "#EFD48B", .9);
    size = played ? 14.5 : 16;
  } else if (played) {
    ctx.beginPath();
    ctx.roundRect(-13.2, -13.2, 26.4, 26.4, 4);
    ctx.fillStyle = "#A63526"; ctx.fill();
    ctx.strokeStyle = "#FFF3DC"; ctx.lineWidth = 1.5; ctx.stroke();
    size = 15.3;
  } else if (first) {
    disc(ctx, 0, 0, 15.3, style.base);
    outline(ctx, 14.3, "#FFE082", 1.75); outline(ctx, 11.7, "#FFEBB0", 1.05);
    if (!/^[A-E]$/.test(label)) size = 14;
  } else {
    const fill = signalFill(signal, amount), edge = mix(style.stroke, "#647184", amount);
    ink = style.text;
    if (signal === "ink") {
      disc(ctx, 0, 0, 11.7, fill);
      ink = mix(ink, "#414E5A", amount); size = 18;
    } else if (signal === "iris") {
      ctx.save();
      ctx.rotate(Math.PI / 4);
      ctx.beginPath();
      ctx.roundRect(-11.45, -11.45, 22.9, 22.9, 5);
      ctx.fillStyle = fill; ctx.fill();
      ctx.strokeStyle = edge; ctx.lineWidth = 1.5; ctx.stroke();
      ctx.restore();
      size = 15.4;
    } else {
      disc(ctx, 0, 0, 13, fill);
      outline(ctx, 12.55, edge, 1.45);
    }
  }
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = `700 ${shared ? size * .91 : size}px Arial,"Microsoft YaHei",sans-serif`;
  const top = shared ? -1 : .7;
  if (signal === "old" && kind !== "mine") {
    ctx.strokeStyle = "#14553F"; ctx.lineWidth = 1.8;
    ctx.strokeText(label, 0, top);
  }
  ctx.fillStyle = ink;
  ctx.fillText(label, 0, top);
  if (shared) disc(ctx, 0, 7.4, 1.8, ink);
  ctx.restore();
}

export function paintFocus(ctx: Brush, x: number, y: number, cell: number) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(cell / 32, cell / 32);
  const corners = new Path2D("M-14-8v-6h6M8-14h6v6M14 8v6H8M-8 14h-6V8");
  ctx.lineCap = "round";
  ctx.strokeStyle = "#132636"; ctx.lineWidth = 3.5; ctx.stroke(corners);
  ctx.strokeStyle = "#FFFAE0"; ctx.lineWidth = 1.7; ctx.stroke(corners);
  ctx.restore();
}

export function badge(canvas: HTMLCanvasElement, kit: BoardKit, mark: Marker) {
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  paintMarker(ctx, kit.signal, canvas.width / 2, canvas.height / 2, canvas.width, mark);
}

// 棋罐只提示执子方。按口径和棋子材质缓存，时钟更新无需重绘。
export function paintBowl(canvas: HTMLCanvasElement, kit: BoardKit, color: number) {
  const id = `${kit.piece}-${color}`;
  if (canvas.dataset.bowl === id) return;
  canvas.dataset.bowl = id;
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save();
  ctx.scale(canvas.width / 244, canvas.height / 244);
  ctx.translate(122, 122);
  disc(ctx, 0, 2, 117, "#482218");
  disc(ctx, 0, 0, 116, ramp(ctx.createLinearGradient(-70, -106, 40, 110),
    [[0,"#D69254"],[.24,"#67331A"],[.51,"#AB6232"],[.76,"#632D15"],[1,"#311910"]]));
  const random = randomFrom(381 + color);
  for (let i = 0; i < 34; i++) {
    outline(ctx, 100 + random() * 15, i % 2 ? "#ffbe8128" : "#37150835", .5);
  }
  outline(ctx, 105, "#e3a571", .8);
  disc(ctx, 0, 0, 101, "#30170f");
  ctx.clip();
  const bowlKit = { ...kit, surface: "kaya" as const };
  for (let layer = 0; layer < 2; layer++) {
    const placed: [number, number][] = [];
    for (let j = 0; j < 560; j++) {
      const angle = random() * Math.PI * 2, radius = Math.sqrt(random()) * (layer ? 88 : 102);
      const x = radius * Math.cos(angle), y = radius * Math.sin(angle);
      if (placed.some(([px,py]) => (px-x)**2 + (py-y)**2 < (layer ? 614 : 442))) continue;
      placed.push([x,y]);
      ctx.save();
      ctx.translate(x,y);
      ctx.rotate(random() * .6 - .3);
      ctx.scale(1, .69 + random() * .3);
      paintStone(ctx,bowlKit,0,0,30,color,1,j);
      ctx.restore();
    }
  }
  disc(ctx, 0, 0, 101, ramp(ctx.createRadialGradient(0, 0, 74, 0, 0, 101),
    [[0,"#23100600"],[1,"#23100688"]]));
  ctx.restore();
}
