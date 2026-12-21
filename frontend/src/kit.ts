/** 只存棋具标识。预览使用草稿，应用时一次性通知现有棋盘、推荐行和菜单。 */
export const boards = ["kaya", "maple", "slate", "paper"] as const;
export const pieces = ["shell", "jade", "glass", "print"] as const;
export const signals = ["blue", "pine", "iris", "ink", "old"] as const;
export type BoardKit = Readonly<{
  surface: typeof boards[number];
  piece: typeof pieces[number];
  signal: typeof signals[number];
}>;
export const presets: BoardKit[] = boards.map((surface, i) => ({
  surface, piece: pieces[i], signal: signals[i],
}));

const key = "playgo.kit";
export function parseKit(raw: string | null): BoardKit {
  try {
    const x = JSON.parse(raw || "{}");
    return {
      surface: boards.includes(x?.surface) ? x.surface : boards[0],
      piece: pieces.includes(x?.piece) ? x.piece : pieces[0],
      signal: signals.includes(x?.signal) ? x.signal : signals[0],
    };
  } catch { return presets[0]; }
}

function readKit() {
  try { return parseKit(localStorage.getItem(key)); }
  catch { return presets[0]; }
}

export let kit = readKit();
export function applyKit(value: BoardKit): boolean {
  kit = value;
  let saved = true;
  try { localStorage.setItem(key, JSON.stringify(kit)); } catch { saved = false; }
  window.dispatchEvent(new Event("playgo-kit"));
  return saved;
}

export const palette = {
  blue: { base: "#1647AD", light: "#92C3FF", stroke: "#244F91", text: "#102E60" },
  pine: { base: "#005C59", light: "#7BDFCF", stroke: "#137066", text: "#06463E" },
  iris: { base: "#5836A6", light: "#CBB4FF", stroke: "#6144A7", text: "#412478" },
  ink:  { base: "#21252B", light: "#FFFCF3", stroke: "#252833", text: "#141A21" },
  old:  { base: "#14553F", light: "#14553F", stroke: "#B9D7C5", text: "#F3FFF7" },
};

export function mix(a: string, b: string, weight: number): string {
  return "rgb(" + [1, 3, 5].map(i => Math.round(
    parseInt(a.slice(i, i + 2), 16) * (1 - weight) + parseInt(b.slice(i, i + 2), 16) * weight
  )).join(",") + ")";
}

export function signalFill(signal: BoardKit["signal"], amount: number): string {
  if (signal === "old") return `rgba(20,85,63,${(1 - 0.75 * amount).toFixed(3)})`;
  return signal === "ink" ? palette.ink.light : mix(palette[signal].light, "#F0F1F2", amount);
}
