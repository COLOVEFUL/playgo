<script setup lang="ts">
import UiButton from "./UiButton.vue";
import { t } from "../i18n";
import { useTemplateRef, watch } from "vue";
const props = defineProps<{
  state: { busy: boolean; error: string; retry: boolean };
  cancel: () => void;
  confirm: () => void;
}>();
const safe = useTemplateRef<InstanceType<typeof UiButton>>("safe");
watch(
  () => props.state.busy,
  (value) => {
    if (!value) safe.value?.focus();
  },
  { flush: "post" },
);
</script>

<template>
  <h2 id="exit-title">{{ t("exit.title") }}</h2>
  <p class="body" id="exit-detail">{{ t("exit.detail") }}</p>
  <p role="alert">{{ state.error }}</p>
  <div class="actions">
    <UiButton ref="safe" id="exit-cancel" :disabled="state.busy" @click="cancel" autofocus>
      {{ t("ng.cancel") }}
    </UiButton>
    <UiButton id="exit-confirm" @click="confirm" :disabled="state.busy" :hidden="!state.retry">
      {{ t(state.busy ? "exit.busy" : "nav.exit") }}
    </UiButton>
  </div>
</template>
