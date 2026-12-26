<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import RecordImport from "../../ui/RecordImport.vue";
import { useViewActions } from "../../ui/useViewActions";
import { computed, onBeforeUpdate, onUpdated } from "vue";
import { t } from "../../i18n";
import Icon from "../../ui/Icon.vue";
import type { CatalogView, DeskActions } from "../../screens/menu";
import type { RecordItem } from "../../types";

const props = defineProps<{ recent?: boolean; result: CatalogView; page: number; actions: DeskActions }>();
const actions = useViewActions(props.actions);
const pages = computed(() => Math.max(1, Math.ceil(props.result.total / props.actions.pageSize)));
// 浏览器在排序时可能对移动的原节点触发失焦。仅在同一按钮还在且焦点退回 body 时恢复。
let focus: HTMLButtonElement | null = null;
onBeforeUpdate(() => {
  const node = document.activeElement;
  focus =
    node instanceof HTMLButtonElement && node.matches(props.recent ? ".recent-game" : "[data-f]")
      ? node
      : null;
});
onUpdated(() => {
  if (focus?.isConnected && document.activeElement === document.body) focus.focus({ preventScroll: true });
  focus = null;
});
function stateText(row: RecordItem): string {
  const label = row.analysis_status;
  return t(
    label === "done"
      ? "library.done"
      : label === "running"
        ? "library.running"
        : label === "queued"
          ? "library.queued"
          : label === "paused"
            ? "queue.paused"
            : label === "error"
              ? "library.failed"
              : "library.none",
  );
}

function indexInfo(result: CatalogView): string {
  const status = !result.scanning
    ? t("library.count", { n: result.total })
    : result.found
      ? t("library.build", { n: result.scanned ?? 0, total: result.found })
      : t("rec.loading");
  return [
    status,
    result.invalid ? t("library.bad", { n: result.invalid }) : "",
    result.error ? t("library.error") : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

function resultLabel(value: string): string {
  return !value || value === "?" ? t("menu.unknown") : value;
}
function info(row: RecordItem) {
  return [
    row.size && t("board.lines", { n: row.size }),
    t("rec.moves_n", { n: row.moves }),
    stateText(row),
    row.cursor != null && t("library.at", { n: row.cursor }),
  ]
    .filter(Boolean)
    .join(" · ");
}
</script>
<template>
  <template v-if="recent">
    <button v-for="r in result.items.slice(0, 3)" :key="r.file" class="recent-game" @click="actions.open(r)">
      <span class="stone-ico b"></span
      ><span class="recent-names">{{ t("menu.vs", { black: r.black, white: r.white }) }}</span>
      <small>{{ info(r) }}</small
      ><span class="recent-result">{{ resultLabel(r.result) }}</span
      ><span><Icon name="next" /></span>
    </button>
    <p v-if="result.scanning || result.invalid || result.error || !result.items.length">
      {{ result.scanning || result.invalid || result.error ? indexInfo(result) : t("menu.blank") }}
    </p>
  </template>
  <div v-else class="sec">
    <div class="records-header">
      <h3>{{ t("rec.title") }}</h3>
      <UiButton id="lib-home" @click="actions.home">{{ t("menu.home") }}</UiButton>
      <UiButton id="lib-rescan" :disabled="result.scanning" @click="actions.page(0, true)">
        {{ t("library.rescan") }}
      </UiButton>
      <RecordImport screen="menu" button-id="rec-import" file-id="rec-import-file" />
    </div>
    <p class="index-status" role="status">{{ indexInfo(result) }}</p>
    <table v-if="result.items.length" class="records">
      <thead>
        <tr>
          <th>{{ t("rec.date") }}</th>
          <th>{{ t("rec.black") }}</th>
          <th>{{ t("rec.white") }}</th>
          <th>{{ t("board.size") }}</th>
          <th>{{ t("rec.result") }}</th>
          <th>{{ t("rec.moves") }}</th>
          <th>{{ t("library.status") }}</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in result.items" :key="r.file">
          <td>{{ r.date }}</td>
          <td>{{ r.black }}</td>
          <td>{{ r.white }}</td>
          <td>{{ r.size ? t("board.lines", { n: r.size }) : "—" }}</td>
          <td class="result-tag">{{ resultLabel(r.result) }}</td>
          <td>{{ t("rec.moves_n", { n: r.moves }) }}</td>
          <td>
            {{ stateText(r) }}<small v-if="r.cursor != null">{{ t("library.at", { n: r.cursor }) }}</small>
          </td>
          <td>
            <UiButton variant="primary" :data-row="i" :data-f="r.file" @click="actions.open(r)">
              {{ t("rec.review") }}
            </UiButton>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else>{{ t(result.scanning ? "rec.loading" : "rec.empty") }}</p>
    <div class="lib-pages">
      <UiButton id="lib-prev" :disabled="!page" @click="actions.page(page - 1)">
        {{ t("library.prev") }}
      </UiButton>
      <span>{{ page + 1 }} / {{ pages }}</span>
      <UiButton id="lib-next" :disabled="page + 1 >= pages" @click="actions.page(page + 1)">
        {{ t("library.next") }}
      </UiButton>
    </div>
  </div>
</template>
