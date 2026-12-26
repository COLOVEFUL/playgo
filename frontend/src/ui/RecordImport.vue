<script setup lang="ts">
import UiButton from "./UiButton.vue";
import { onScopeDispose, useTemplateRef } from "vue";
import { importRecord, importing, leaveImportView } from "../record-import";
import { isScreen } from "../app/ports";
import { t } from "../i18n";
import Icon from "./Icon.vue";

const props = defineProps<{ screen: "menu" | "review"; buttonId: string; fileId: string; icon?: boolean }>();
const input = useTemplateRef<HTMLInputElement>("picker");
let mounted = true;
onScopeDispose(() => {
  mounted = false;
  leaveImportView(current);
});
function current() {
  return mounted && !!input.value?.isConnected && isScreen(props.screen);
}
function pick() {
  if (!importing.value && current()) input.value?.click();
}
function select(event: Event) {
  const picker = event.currentTarget as HTMLInputElement;
  const file = picker.files?.[0];
  picker.value = "";
  if (file) void importRecord(file, current);
}
</script>

<template>
  <UiButton
    :id="buttonId"
    data-record-import
    :disabled="importing"
    :aria-busy="importing"
    :title="t('rec.import_tip')"
    @click="pick"
  >
    <Icon v-if="icon" name="import" /><span>{{ t(importing ? "rec.importing" : "rec.import") }}</span>
  </UiButton>
  <input
    ref="picker"
    type="file"
    :id="fileId"
    accept=".sgf,.gib,.ngf,.ugf,.ugi,application/x-go-sgf"
    hidden
    @change="select"
  />
</template>
