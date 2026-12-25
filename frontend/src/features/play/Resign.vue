<script setup lang="ts">
import { t } from "../../i18n";
defineProps<{ takeover: boolean }>();
</script>

<template>
  <h2>{{ t("play.resign_title") }}</h2>
  <div class="body">{{ t(takeover ? "play.resign_body_takeover" : "play.resign_body") }}</div>
  <div class="actions">
    <button class="btn" id="dlg-cancel">{{ t("play.resign_cancel") }}</button>
    <button class="btn primary" id="dlg-yes">{{ t("play.resign_ok") }}</button>
  </div>
</template>
