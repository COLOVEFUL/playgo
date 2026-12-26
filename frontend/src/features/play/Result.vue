<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { t } from "../../i18n";
import { useViewActions } from "../../ui/useViewActions";
const props = defineProps<{
  actions: { close: () => void; back: () => void; open: () => void };
  who: string;
  line: string;
  takeover: boolean;
  error: boolean;
  returnSource: boolean;
  review: boolean;
}>();
const actions = useViewActions(props.actions);
</script>

<template>
  <h2>{{ t("play.result_title") }}</h2>
  <div class="body result-body">
    <div class="result-winner">{{ who }}</div>
    <div>{{ line }}</div>
    <div class="result-note">
      {{ t(takeover ? "play.unsaved_note" : error ? "save.failed_end" : "play.saved_note") }}
    </div>
  </div>
  <div class="actions">
    <UiButton id="dlg-close" @click="actions.close">{{ t("play.stay") }}</UiButton>
    <UiButton id="dlg-menu2" @click="actions.back">
      {{ t(returnSource ? "rv.return" : "play.back_menu") }}
    </UiButton>
    <UiButton variant="primary" v-if="review" id="dlg-review" @click="actions.open">
      {{ t("practice.review") }}
    </UiButton>
  </div>
</template>
