<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { t } from "../../i18n";
</script>

<template>
  <UiButton disabled id="practice-prev" :aria-label="t('rv.prev')">‹</UiButton>
  <span id="practice-step"></span
  ><UiButton disabled id="practice-forward" :aria-label="t('rv.next')">›</UiButton>
</template>
