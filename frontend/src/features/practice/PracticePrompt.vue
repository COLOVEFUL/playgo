<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { t } from "../../i18n";
</script>

<template>
  <p class="practice-prompt">{{ t("practice.prompt") }}</p>
  <p class="practice-help">{{ t("practice.left") }}</p>
  <div class="practice-actions">
    <UiButton id="practice-pass">{{ t("play.pass") }}</UiButton>
    <UiButton variant="primary" id="practice-reveal">{{ t("practice.show") }}</UiButton>
  </div>
</template>
