<script setup lang="ts">
import { t } from "../../i18n";
defineProps<{
  who: string;
  line: string;
  takeover: boolean;
  error: boolean;
  returnSource: boolean;
  review: boolean;
}>();
</script>

<template>
  <h2>{{ t("play.result_title") }}</h2>
  <div class="body" style="text-align: center">
    <div style="font-family: var(--kai); font-size: 44px; color: var(--gold); margin: 8px 0">{{ who }}</div>
    <div>{{ line }}</div>
    <div style="color: var(--ink-dim); font-size: 12px; margin-top: 10px">
      {{ t(takeover ? "play.unsaved_note" : error ? "save.failed_end" : "play.saved_note") }}
    </div>
  </div>
  <div class="actions">
    <button class="btn" id="dlg-close">{{ t("play.stay") }}</button>
    <button class="btn" id="dlg-menu2">{{ t(returnSource ? "rv.return" : "play.back_menu") }}</button>
    <button v-if="review" class="btn primary" id="dlg-review">{{ t("practice.review") }}</button>
  </div>
</template>
