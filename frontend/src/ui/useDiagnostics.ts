import { computed, onMounted, onBeforeUnmount, ref, shallowRef } from "vue";
import { api, command } from "../api";
import { errText, onLangChange, lang } from "../i18n";
import type { components } from "../generated/api";

export function useDiagnostics() {
  const language = ref(lang());
  const off = onLangChange(() => (language.value = lang()));
  let live = true;
  let pending: AbortController | undefined;
  const data = shallowRef<components["schemas"]["DiagnosticView"]>();
  const error = ref("");
  const busy = ref(false);
  const text = computed(
    () =>
      [
        JSON.stringify({ counts: data.value?.counts, recent: data.value?.recent }),
        ...(data.value?.samples ?? []).map((v) => JSON.stringify(v)),
      ].join("\n") + "\n",
  );

  async function refresh(seconds?: number) {
    if (!live || busy.value) return;
    const request = (pending = new AbortController());
    const { signal } = request;
    busy.value = true;
    error.value = "";
    try {
      const next =
        seconds == null
          ? await api<components["schemas"]["DiagnosticView"]>("/api/diagnostics", undefined, signal)
          : await command("/api/diagnostics", { seconds }, signal);
      if (!signal.aborted) data.value = next;
    } catch (e) {
      if (!signal.aborted) error.value = errText(e);
    } finally {
      if (!signal.aborted) busy.value = false;
    }
  }

  function download() {
    if (!live) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([text.value], { type: "application/x-ndjson" }));
    link.download = "playgo-diagnostics.jsonl";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  let timer: number;
  onMounted(() => {
    void refresh();
    timer = window.setInterval(() => {
      if (data.value?.remaining) void refresh();
    }, 3000);
  });
  onBeforeUnmount(() => {
    live = false;
    off();
    window.clearInterval(timer);
    pending?.abort();
  });

  return { language, data, error, busy, text, refresh, download };
}
