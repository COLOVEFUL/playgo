<script setup lang="ts">
import { computed } from "vue";
import { t } from "../../i18n";
import { fmtClock } from "../../domain/format";
import type { GameState } from "../../types";
const props = defineProps<{ game: GameState | null; clocks: GameState["clocks"]; side: "b" | "w" }>();
const color = computed(() => (props.side === "b" ? 1 : 2));
const name = computed(() => (props.side === "b" ? "black" : "white"));
const clock = computed(() => props.clocks[color.value]);
const thinking = computed(() => props.game?.ai_thinking && props.game.ai_color === color.value);
const active = computed(() => props.game?.status === "playing" && props.game.to_play === color.value);
const tag = computed(() => {
  const g = props.game;
  if (!g) return "";
  const first = g.moves[0]?.color ?? g.to_play;
  return g.mode === "ai" && g.human_color === color.value
    ? t(first === color.value ? "play.you_first" : "play.you")
    : first === color.value
      ? t("play.first")
      : "";
});
</script>

<template>
  <div class="player-card" :id="'pc-' + side" :class="{ active }">
    <canvas width="420" height="420" :id="'bowl-' + side" class="bowl" aria-hidden="true"></canvas>
    <div class="row">
      <span class="stone-ico" :class="side"></span>
      <div>
        <div class="p-name" :id="'name-' + side">
          {{ game?.names[name] ?? t(side === "b" ? "play.default_black" : "play.default_white") }}
        </div>
        <div class="p-tag" :id="'tag-' + side">{{ tag }}</div>
      </div>
    </div>
    <div class="turn-label">
      {{
        active && game
          ? t("play.turn", {
              color: t(side === "b" ? "stone.black" : "stone.white"),
              n: game.moves.length + 1,
            })
          : game?.status === "scoring"
            ? t("save.scoring")
            : ""
      }}
    </div>
    <div class="meta">
      <span class="cap-num"
        >{{ t("play.captures") }} <b :id="'cap-' + side">{{ game?.captures[name] ?? 0 }}</b></span
      >
      <span
        class="byo-chip"
        :id="'byo-' + side"
        v-show="thinking || (clock?.in_byo && !clock.unlimited)"
        :class="{ think: thinking }"
        >{{ thinking ? t("play.thinking") : t("play.byo_n", { n: clock?.byo_periods ?? 0 }) }}</span
      >
    </div>
    <div class="clock" :id="'clock-' + side" :class="{ warn: clock?.in_byo && clock.display <= 15 }">
      {{ !clock ? "30:00" : clock.unlimited ? "∞" : fmtClock(clock.display, clock.in_byo) }}
    </div>
  </div>
</template>
