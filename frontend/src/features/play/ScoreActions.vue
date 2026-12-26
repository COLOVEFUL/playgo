<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { t } from "../../i18n";
import { useViewActions } from "../../ui/useViewActions";
import type { PlayActions } from "../../screens/play";

// 保护决定属于这一轮点目。版本或阶段变化时整个实例及其操作一起失效。
const props = defineProps<{
  revision: string;
  ready: boolean;
  actions: Pick<PlayActions, "resume" | "confirm">;
}>();
const actions = useViewActions(props.actions);
const revision = props.revision;
</script>

<template>
  <div class="actions">
    <UiButton variant="primary" v-if="ready" id="dlg-confirm" @click="actions.confirm(revision)">
      {{ t("play.score_confirm") }}
    </UiButton>
    <UiButton id="dlg-continue" @click="actions.resume(revision)">
      {{ t("play.score_resume") }}
    </UiButton>
  </div>
</template>
