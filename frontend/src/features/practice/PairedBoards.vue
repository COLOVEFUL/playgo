<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import ScaleControl from "../../ui/ScaleControl.vue";
import { t } from "../../i18n";
import Icon from "../../ui/Icon.vue";
import type { KeyMove } from "../../key-moves";
import type { Line } from "../../practice-lines";
defineProps<{ item: KeyMove; sides: Line[]; labels: Record<Line, string>; rates: Record<Line, string> }>();
</script>

<template>
  <div class="pair-title">
    <h2 id="pair-title">
      {{ t("practice.question", { n: item.n, color: t(item.color === 1 ? "stone.black" : "stone.white") }) }}
    </h2>
    <strong>{{ t("practice.loss", { x: item.result.pointLoss.toFixed(1) }) }}</strong>
    <UiButton id="pair-close"><Icon name="back" />{{ t("practice.close_pair") }}</UiButton>
    <ScaleControl />
  </div>
  <div class="pair-toggle seg">
    <button v-for="(line, i) in sides" :key="line" :data-switch-line="line" :aria-pressed="!i">
      {{ labels[line] }}
    </button>
  </div>
  <div class="pair-panels">
    <div class="pair-panel" v-for="line in sides" :key="line" :data-route="line">
      <div class="pair-heading">
        <h3>{{ labels[line] }}</h3>
        <span>{{ t("hint.units") }} {{ rates[line] }}</span>
      </div>
      <div class="board-frame"><canvas :id="'pair-' + line" :aria-label="labels[line]"></canvas></div>
    </div>
  </div>
  <div class="pair-controls" :aria-label="t('practice.common')">
    <UiButton variant="nav" data-jump="first" :aria-label="t('practice.first')"
      ><Icon name="first"
    /></UiButton>
    <UiButton variant="nav" data-jump="prev" :aria-label="t('rv.prev')"><Icon name="back" /></UiButton>
    <output></output>
    <UiButton variant="nav" data-jump="next" :aria-label="t('rv.next')"><Icon name="next" /></UiButton>
    <UiButton variant="nav" data-jump="last" :aria-label="t('practice.last')"><Icon name="last" /></UiButton>
  </div>
  <p>{{ t("practice.ai_path") }}</p>
  <p role="status" id="pair-status"></p>
</template>
