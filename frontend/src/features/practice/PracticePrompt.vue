<script setup lang="ts">
import { t } from "../../i18n";
</script>

<template>
  <p class="practice-prompt">{{ t("practice.prompt") }}</p>
  <p class="practice-help">{{ t("practice.left") }}</p>
  <div class="practice-actions">
    <button class="btn" id="practice-pass">{{ t("play.pass") }}</button>
    <button class="btn primary" id="practice-reveal">{{ t("practice.show") }}</button>
  </div>
</template>
