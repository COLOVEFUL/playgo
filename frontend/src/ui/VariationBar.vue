<script setup lang="ts">
import { t } from "../i18n";
</script>

<template>
  <footer class="variation-bar" hidden>
    <strong class="variation-heading"></strong>
    <div class="move-choices" role="group" :aria-label="t('pv.length')" :title="t('pv.length')">
      <button v-for="n in [10, 20]" :key="n" :data-limit="n">{{ t("board.count", { n }) }}</button>
    </div>
    <div class="pv-nav">
      <button class="nav-btn" data-step="-1" :aria-label="t('rv.prev')">‹</button>
      <input type="range" min="0" max="0" value="0" :aria-label="t('pv.step')" />
      <button class="nav-btn" data-step="1" :aria-label="t('rv.next')">›</button>
    </div>
    <output></output>
    <button class="btn" data-close>{{ t("pv.close") }}<span class="kbd">Esc</span></button>
  </footer>
</template>
