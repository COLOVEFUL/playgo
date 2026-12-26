import { computed, reactive, ref } from "vue";
import { difficultyDetails, difficultyLabel } from "../../difficulty";
import { t, type MsgKey } from "../../i18n";
import type { EngineStatus, GameState } from "../../types";

// 选项表携带字面量键，渲染期再 t()（语言切换后可重渲染）
export const times: { id: string; label: string; noteKey: MsgKey }[] = [
  { id: "standard", label: "30:00", noteKey: "time.standard_note" },
  { id: "blitz", label: "5:00", noteKey: "time.blitz_note" },
  { id: "long", label: "60:00", noteKey: "time.long_note" },
  { id: "free", label: "", noteKey: "time.free_note" },
];

export interface Preset {
  size: number;
  diff: string;
  time: string;
  color: number;
  komi: number;
  style: GameState["ai_style"];
  black: string;
  white: string;
}

export interface NewGameOptions {
  mode: "ai" | "pvp";
  es: EngineStatus;
  sizes: number[];
  known: boolean;
  initial: Omit<Preset, "black" | "white" | "komi">;
  previous?: Preset;
  cancel: () => void;
  download: (button: HTMLButtonElement) => void;
  remember: (draft: Preset, explicitStyle: boolean) => void;
  start: (draft: Readonly<Preset>, mounted: () => boolean) => Promise<void>;
}

/** 草稿随窗口创建。保护窗打开前冻结参数，成功的预设由控制器单独保存。 */
export function useNewGame(options: NewGameOptions) {
  const { sizes, es, mode, previous, initial } = options;
  const sel = reactive<Preset>({
    ...initial,
    size: sizes.includes(initial.size) ? initial.size : (sizes[0] ?? 19),
    komi: 7.5,
    black: t("play.default_black"),
    white: t("play.default_white"),
  });
  const busy = ref(false);
  let explicitStyle = false;
  const missing = computed(
    () => mode === "ai" && sel.style === "human" && sel.diff !== "max" && !es.human_sl.installed,
  );
  const ranks = computed(() =>
    es.difficulties.map((item) => {
      const disabled = sel.style === "rank" && !item.quick;
      const label = difficultyLabel(item.id, disabled ? "human" : sel.style);
      return { id: item.id, disabled, label: disabled ? label + " · " + t("diff.human_only") : label };
    }),
  );
  const unsupported = computed(
    () => mode === "ai" && !ranks.value.some((x) => x.id === sel.diff && !x.disabled),
  );
  const details = computed(() =>
    unsupported.value ? t("diff.quick_range") : difficultyDetails(sel.diff, es, sel.style),
  );
  const blocked = computed(
    () => busy.value || missing.value || unsupported.value || !sizes.includes(sel.size),
  );
  function chooseStyle(style: Preset["style"]) {
    explicitStyle = true;
    sel.style = style;
  }
  function small() {
    if (sizes.includes(9)) Object.assign(sel, { size: 9, time: "free" });
  }
  function repeat() {
    if (!previous || !sizes.includes(previous.size)) return;
    const { size, time, komi, black, white, color, style, diff } = previous;
    Object.assign(sel, { size, time, komi });
    if (mode === "pvp") Object.assign(sel, { black, white });
    else {
      chooseStyle(style);
      sel.color = color;
      if (es.difficulties.some((x) => x.id === diff)) sel.diff = diff;
    }
  }
  let live = true;
  async function submit() {
    if (!live || blocked.value) return;
    busy.value = true;
    try {
      await options.start(Object.freeze({ ...sel }), () => live);
    } finally {
      busy.value = false;
    }
  }
  function dispose() {
    live = false;
    options.remember({ ...sel }, explicitStyle);
  }
  return { sel, busy, missing, ranks, details, blocked, small, repeat, chooseStyle, submit, dispose };
}
