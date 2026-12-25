<script setup lang="ts">
import { t } from "../../i18n";
</script>

<template>
  <button class="btn" disabled id="practice-prev" :aria-label="t('rv.prev')">‹</button>
  <span id="practice-step"></span
  ><button class="btn" disabled id="practice-forward" :aria-label="t('rv.next')">›</button>
</template>
