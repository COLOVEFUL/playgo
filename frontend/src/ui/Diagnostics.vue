<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from "vue";
import { t } from "../i18n";
import { useDiagnostics } from "./useDiagnostics";
const emit = defineEmits<{ close: [] }>();
const panel = ref<HTMLDialogElement>();
const { language, data, error, busy, text, refresh, download } = useDiagnostics();
onMounted(() => panel.value?.showModal());
onBeforeUnmount(() => panel.value?.close());
</script>
<template>
  <dialog
    id="diagnostics"
    ref="panel"
    :lang="language"
    class="dialog"
    aria-labelledby="diag-title"
    @close="emit('close')"
  >
    <h2 id="diag-title">{{ t("diag.title") }}</h2>
    <p class="body">{{ t("diag.note") }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="data">
      <strong role="status">{{
        data.remaining ? t("diag.active", { n: data.remaining }) : t("diag.off")
      }}</strong>
      <pre tabindex="0">{{ text }}</pre>
    </template>
    <div class="actions">
      <button
        id="diag-switch"
        class="btn primary"
        :disabled="busy || !data"
        @click="refresh(data?.remaining ? 0 : 600)"
      >
        {{ data?.remaining ? t("diag.stop") : t("diag.start") }}
      </button>
      <button class="btn" id="diag-update" :disabled="busy" @click="refresh()">
        {{ t("menu.refresh") }}
      </button>
      <button id="diag-export" class="btn" :disabled="!data" @click="download">{{ t("diag.export") }}</button>
      <button class="btn" id="diag-close" @click="panel?.close()">{{ t("diag.close") }}</button>
    </div>
  </dialog>
</template>
<style scoped>
#diagnostics {
  width: min(680px, 94vw);
  max-height: 90dvh;
  overflow: auto;
  margin: auto;
  border: 0;
  color: inherit;
}
#diagnostics::backdrop {
  background: #17252e80;
}
strong {
  display: block;
  margin: 12px 0;
}
pre {
  background: #162a31;
  color: #e9f3ed;
  padding: 12px;
  border-radius: 8px;
  max-height: 40dvh;
  overflow: auto;
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
