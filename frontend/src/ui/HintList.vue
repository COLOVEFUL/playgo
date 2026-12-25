<script setup lang="ts">
import { t } from "../i18n";
import { HINT_LETTERS } from "../hint-style";
import type { HintLabels } from "../hint-panel";
import HintGrade from "./HintGrade.vue";
import HintRate from "./HintRate.vue";
defineProps<{ review?: boolean; labels: HintLabels }>();
</script>

<template>
  <div class="recent-setting">
    <span>{{ t("board.recent") }}</span>
    <div class="move-choices" role="group" :aria-label="t('board.recent')" :title="t('board.recent')">
      <button v-for="n in [1, 2, 5]" :key="n" :data-recent="n">{{ t("board.count", { n }) }}</button>
    </div>
  </div>
  <section :id="review ? 'rv-hint-sec' : 'hint-sec'" class="hint-panel" hidden>
    <div class="hint-heading">
      <strong>{{ t("play.hint_title") }}</strong
      ><span>{{ t("hint.units") }}</span>
    </div>
    <div class="hint-item previous-row" :data-grade="labels.previous?.grade" hidden>
      <span class="previous-name"></span>
      <i class="stone-ico" aria-hidden="true"></i>
      <HintGrade :label="labels.previous" />
      <HintRate :label="labels.previous" />
    </div>
    <div class="hint-baseline" hidden></div>
    <div class="hint-basis"></div>
    <button
      v-if="review"
      class="hint-item hint-choice played-row"
      :data-grade="labels.played?.grade"
      hidden
      aria-pressed="false"
    >
      <canvas width="64" height="64" :aria-label="t('played.mark')"></canvas
      ><HintGrade :label="labels.played" />
      <span class="played-name"></span>
      <HintRate :label="labels.played" /><span aria-hidden="true">›</span>
    </button>
    <div class="hint-rows">
      <button
        v-for="(letter, index) in HINT_LETTERS"
        :key="letter"
        class="hint-item hint-choice hint-row"
        :data-grade="labels[index]?.grade"
        hidden
        aria-pressed="false"
      >
        <canvas width="64" height="64" :aria-label="letter"></canvas><HintGrade :label="labels[index]" />
        <HintRate :label="labels[index]" /><span aria-hidden="true">›</span>
      </button>
    </div>
    <div class="hint-status" :id="review ? 'rv-hint-text' : 'hint-text'" role="status"></div>
  </section>
</template>
