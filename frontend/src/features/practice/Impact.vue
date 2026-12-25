<script setup lang="ts">
import { t } from "../../i18n";

defineProps<{ points: string; source: string }>();
</script>

<template>
  <div class="practice-impact">
    {{ t("practice.check") }}<strong>{{ t("hint.points_lost", { points }) }}</strong>
  </div>
  <p>{{ source }}</p>
</template>
