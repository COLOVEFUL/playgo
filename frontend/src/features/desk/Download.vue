<script setup lang="ts">
import { computed } from "vue";
import { t, type MsgKey } from "../../i18n";
import type { DownloadItem, WsEvent } from "../../types";
const ITEM_LABEL: Record<string, MsgKey> = {
  "eigen-exe": "dl.eigen",
  "lite-model": "dl.lite_model",
  "opencl-exe": "dl.opencl",
  "strong-model": "dl.strong_model",
  "transformer-model": "dl.transformer",
  "tensorrt-exe": "dl.tensorrt",
  "tensorrt-libs": "dl.trt_libs",
  "cuda-runtime": "dl.cuda",
};
const props = defineProps<{ item: DownloadItem; progress?: Extract<WsEvent, { type: "download" }> }>();
const text = computed(() => {
  const row = props.progress;
  if (!row) return "";
  if (row.phase === "downloading")
    return t("dl.progress", { pct: row.pct ?? 0, mbps: ((row.speed_kbps ?? 0) / 1024).toFixed(1) });
  return t(row.phase === "done" ? "dl.done" : row.phase === "error" ? "dl.failed" : "dl.extracting");
});
</script>
<template>
  <div class="dl-row" :data-id="item.id">
    <div class="label">
      <span>{{
        item.id === "human-model"
          ? "Human SL · b18c384nbt"
          : t(ITEM_LABEL[item.id]) + " (" + item.size_mb + " MB)"
      }}</span
      ><span class="pct-label">{{ text }}</span>
    </div>
    <div class="progress"><i :style="{ width: (progress?.pct ?? 0) + '%' }"></i></div>
  </div>
</template>
