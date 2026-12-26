<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { t } from "../../i18n";
import { useViewActions } from "../../ui/useViewActions";
const props = defineProps<{ actions: { cancel: () => void; confirm: () => void }; takeover: boolean }>();
const actions = useViewActions(props.actions);
</script>

<template>
  <h2>{{ t("play.resign_title") }}</h2>
  <div class="body">{{ t(takeover ? "play.resign_body_takeover" : "play.resign_body") }}</div>
  <div class="actions">
    <UiButton id="dlg-cancel" @click="actions.cancel">{{ t("play.resign_cancel") }}</UiButton>
    <UiButton variant="danger" id="dlg-yes" @click="actions.confirm">{{ t("play.resign_ok") }}</UiButton>
  </div>
</template>
