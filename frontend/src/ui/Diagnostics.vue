<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, shallowRef } from "vue";
import { api, command } from "../api";
import { t, errText, onLangChange, lang } from "../i18n";
import type { components } from "../generated/api";

const emit = defineEmits<{close:[]}>();
const panel = ref<HTMLDialogElement>();
const language = ref(lang());
const off = onLangChange(()=>language.value=lang());
const data = shallowRef<components["schemas"]["DiagnosticView"]>();
const error = ref("");
const busy = ref(false);
const text = computed(()=>[
  JSON.stringify({counts:data.value?.counts,recent:data.value?.recent}),
  ...(data.value?.samples??[]).map(v=>JSON.stringify(v))
].join("\n")+"\n");

async function refresh(seconds?:number) {
  if (busy.value) return;
  busy.value=true;
  error.value="";
  try{
    data.value=seconds==null ? await api("/api/diagnostics") : await command("/api/diagnostics",{seconds});
  } catch(e) {error.value=errText(e)}
  finally {busy.value=false}
}

function download(){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([text.value],{type:"application/x-ndjson"}));
  link.download="playgo-diagnostics.jsonl";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
let timer:number;
onMounted(()=>{
  panel.value?.showModal();
  void refresh();
  timer=window.setInterval(()=>{ if(data.value?.remaining)void refresh(); },3000);
});
onBeforeUnmount(()=>{off();window.clearInterval(timer);panel.value?.close()});
</script>
<template>
  <dialog id="diagnostics" ref="panel" :lang="language" class="dialog" aria-labelledby="diag-title" @close="emit('close')">
    <h2 id="diag-title">{{t("diag.title")}}</h2>
    <p class="body">{{t("diag.note")}}</p>
    <p v-if="error" role="alert">{{error}}</p>
    <template v-if="data">
      <strong role="status">{{data.remaining?t("diag.active",{n:data.remaining}):t("diag.off")}}</strong>
      <pre tabindex="0">{{text}}</pre>
    </template>
    <div class="actions">
      <button id="diag-switch" class="btn primary" :disabled="busy || !data" @click="refresh(data?.remaining ? 0 : 600)">{{data?.remaining?t("diag.stop"):t("diag.start")}}</button>
      <button class="btn" id="diag-update" :disabled="busy" @click="refresh()">{{t("menu.refresh")}}</button>
      <button id="diag-export" class="btn" :disabled="!data" @click="download">{{t("diag.export")}}</button>
      <button class="btn" id="diag-close" @click="panel?.close()">{{t("diag.close")}}</button>
    </div>
  </dialog>
</template>
<style scoped>
#diagnostics {width:min(680px,94vw);max-height:90dvh;overflow:auto;margin:auto;border:0;color:inherit}
#diagnostics::backdrop {background:#17252e80}
strong {display:block;margin:12px 0}
pre {background:#162a31;color:#e9f3ed;padding:12px;border-radius:8px;max-height:40dvh;overflow:auto;font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere}
</style>
