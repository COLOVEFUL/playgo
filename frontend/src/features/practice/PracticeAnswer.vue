<script setup lang="ts">
import { t } from "../../i18n";

defineProps<{
  before: string;
  details: string;
  source: string;
  rows: { name: string; point: string; delta: string | null; loss?: string }[];
}>();
</script>

<template>
  <h3>{{ t("practice.answer") }}</h3>
  <div class="compare-list">
    <p class="compare-before">{{ t("practice.before", { rate: before }) }}</p>
    <div v-for="row in rows" :key="row.name">
      <span>{{ row.name }}</span
      ><b>{{ row.point }}</b>
      <span
        v-if="row.delta"
        class="key-delta"
        :data-sign="row.delta.startsWith('+') ? 'gain' : row.delta.startsWith('−') ? 'loss' : 'flat'"
        >{{ t("practice.delta", { delta: row.delta }) }}</span
      >
      <em v-if="row.loss">{{ row.loss }}</em>
    </div>
  </div>
  <details>
    <summary>{{ t("practice.details") }}</summary>
    {{ details }}<br />{{ source }}
  </details>
  <div class="practice-actions">
    <button class="btn" data-line="played">{{ t("practice.played_line") }}</button>
    <button class="btn" data-line="top">{{ t("practice.best_line") }}</button>
  </div>
  <div id="practice-steps" hidden></div>
  <button class="btn" id="practice-plain">{{ t("practice.solo") }}</button>
  <button class="btn" id="practice-pair">{{ t("practice.dual") }}</button>
  <div class="practice-actions">
    <button class="btn" id="practice-reset">{{ t("practice.reset") }}</button>
    <button class="btn primary" id="practice-next">{{ t("practice.next") }}</button>
  </div>
</template>
