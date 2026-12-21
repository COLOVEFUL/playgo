/** 只存棋具标识。预览使用草稿，应用时一次性通知现有棋盘、推荐行和菜单。 */
export const boards = ["kaya", "maple", "slate", "paper"] as const;
export const pieces = ["shell", "jade", "glass", "print"] as const;
export const signals = ["blue", "pine", "iris", "ink"] as const;
export type BoardKit = Readonly<{
  surface: typeof boards[number];
  piece: typeof pieces[number];
  signal: typeof signals[number];
}>;
export const presets: BoardKit[] = boards.map((surface, i) => ({
  surface, piece: pieces[i], signal: signals[i],
}));

const key = "playgo.kit";
export function parseKit(raw: string | null, migrate?: (value: BoardKit) => void): BoardKit {
  try {
    const x = JSON.parse(raw || "{}");
    const signal = x?.signal === "old" ? "pine" : x?.signal;
    const value: BoardKit = {
      surface: boards.includes(x?.surface) ? x.surface : boards[0],
      piece: pieces.includes(x?.piece) ? x.piece : pieces[0],
      signal: signals.includes(signal) ? signal : signals[0],
    };
    if (x?.signal === "old") migrate?.(value);
    return value;
  } catch { return presets[0]; }
}

function saveKit(value: BoardKit): boolean {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; }
  catch { return false; }
}

function readKit() {
  // 仅原绿偏好需要写回。浏览器禁止写入时仍在本页保留松青和原有棋具。
  try { return parseKit(localStorage.getItem(key), saveKit); }
  catch { return presets[0]; }
}

export let kit = readKit();
export function applyKit(value: BoardKit): boolean {
  kit = value;
  const saved = saveKit(kit);
  window.dispatchEvent(new Event("playgo-kit"));
  return saved;
}

export const palette = {
  blue: { base: "#1647AD", light: "#92C3FF", stroke: "#244F91", text: "#102E60" },
  pine: { base: "#005C59", light: "#7BDFCF", stroke: "#137066", text: "#06463E" },
  iris: { base: "#5836A6", light: "#CBB4FF", stroke: "#6144A7", text: "#412478" },
  ink:  { base: "#21252B", light: "#FFFCF3", stroke: "#252833", text: "#141A21" },
};

export function mix(a: string, b: string, weight: number): string {
  return "rgb(" + [1, 3, 5].map(i => Math.round(
    parseInt(a.slice(i, i + 2), 16) * (1 - weight) + parseInt(b.slice(i, i + 2), 16) * weight
  )).join(",") + ")";
}

export function signalFill(signal: BoardKit["signal"], amount: number): string {
  return signal === "ink" ? palette.ink.light : mix(palette[signal].light, "#F0F1F2", amount);
}
