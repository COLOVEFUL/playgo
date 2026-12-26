<script setup lang="ts">
import UiButton from "./UiButton.vue";
import { ref, nextTick } from "vue";
import { t } from "../i18n";
import type { GameState, PausedGame } from "../types";

const props = defineProps<{
  title: string;
  clock: { text: string };
  savedInfo: (s: PausedGame) => string;
  active?: GameState | null;
  paused?: PausedGame | null;
  kind: string;
  saveTrial: boolean;
  onlyTrial: boolean;
  finish: (v: string) => void;
}>();
const confirm = ref(false),
  cancel = ref<InstanceType<typeof UiButton>>();
const description = props.saveTrial
  ? t("save.trial_body")
  : [
      props.active?.takeover && t("save.trial_exit"),
      props.kind === "new" && !props.onlyTrial && t("save.one_slot"),
      props.kind === "trial" && props.paused && t("save.trial_saved_safe"),
    ]
      .filter(Boolean)
      .join(" ");
function next() {
  if (props.saveTrial) return props.finish("suspend");
  confirm.value = true;
  void nextTick(() => cancel.value?.focus());
}
</script>

<template>
  <h2 id="guard-title">{{ confirm ? t("save.confirm") : title }}</h2>
  <div class="guard-games">
    <div v-if="active">
      <strong>{{ t("menu.vs", active.names) }}</strong>
      <span
        >{{ t("board.lines", { n: active.size }) }} ·
        {{ t("save.move_count", { n: active.moves.length }) }}</span
      >
      <b id="guard-clock">{{ clock.text }}</b>
    </div>
    <div v-if="paused">
      <strong>{{ t("menu.vs", paused.names) }}</strong
      ><span>{{ savedInfo(paused) }}</span
      ><b>{{ t("save.paused") }}</b>
    </div>
  </div>
  <p class="guard-copy">{{ confirm ? t("save.confirm_body") : description }}</p>
  <div class="actions">
    <UiButton id="guard-cancel" ref="cancel" @click="finish('')">
      {{ t(confirm ? "save.keep" : kind === "trial" ? "save.stay" : "ng.cancel") }}
    </UiButton>
    <UiButton v-if="!confirm" :variant="saveTrial ? 'normal' : 'danger'" id="guard-secondary" @click="next">
      {{ t(saveTrial ? "save.trial_action" : onlyTrial ? "save.leave_trial" : "save.discard") }}
    </UiButton>
    <UiButton
      variant="danger"
      v-else
      id="guard-confirm"
      @click="
        (e) => {
          if (e.detail <= 1) finish('discard');
        }
      "
    >
      {{
        t(
          kind === "new"
            ? "save.replace_new"
            : kind === "trial"
              ? "save.replace_trial"
              : "save.replace_restore",
        )
      }}
    </UiButton>
    <UiButton variant="primary" v-if="!confirm" id="guard-return" autofocus @click="finish('return')">
      {{
        t(
          active?.takeover
            ? "menu.resume_trial"
            : active
              ? "menu.resume"
              : paused?.status === "scoring"
                ? "save.score"
                : "save.play",
        )
      }}
    </UiButton>
  </div>
</template>
