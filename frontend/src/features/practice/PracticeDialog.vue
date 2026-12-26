<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import ScaleControl from "../../ui/ScaleControl.vue";
import { t } from "../../i18n";

defineProps<{ size: number; title: string; n: number }>();
</script>

<template>
  <div class="practice-inner">
    <div class="practice-guide">
      <canvas class="bowl" id="practice-bowl" width="480" height="480" aria-hidden="true"></canvas>
      <small>{{ t("practice.title") }} · {{ t("board.lines", { n: size }) }}</small>
      <h2 id="practice-title">{{ title }}</h2>
      <div id="practice-outcome"></div>
    </div>
    <div class="practice-board board-frame"><canvas id="practice-canvas" :aria-label="title"></canvas></div>
    <div class="practice-content">
      <div id="practice-body"></div>
      <p id="practice-note" role="status"></p>
      <UiButton id="practice-back">{{ t("practice.back", { n }) }}</UiButton>
    </div>
    <ScaleControl />
  </div>
</template>
