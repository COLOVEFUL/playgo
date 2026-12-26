<script setup lang="ts">
import UiButton from "./UiButton.vue";
import { t } from "../i18n";
</script>

<template>
  <footer class="variation-bar" hidden>
    <strong class="variation-heading"></strong>
    <div class="move-choices" role="group" :aria-label="t('pv.length')" :title="t('pv.length')">
      <button v-for="n in [10, 20]" :key="n" :data-limit="n">{{ t("board.count", { n }) }}</button>
    </div>
    <div class="pv-nav">
      <UiButton variant="nav" data-step="-1" :aria-label="t('rv.prev')">‹</UiButton>
      <input type="range" min="0" max="0" value="0" :aria-label="t('pv.step')" />
      <UiButton variant="nav" data-step="1" :aria-label="t('rv.next')">›</UiButton>
    </div>
    <output></output>
    <UiButton data-close>{{ t("pv.close") }}<span class="kbd">Esc</span></UiButton>
  </footer>
</template>
