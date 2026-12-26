<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { useViewActions } from "../../ui/useViewActions";
import { nextTick, onBeforeUnmount, ref, watchPostEffect } from "vue";
import { t } from "../../i18n";
import { paintFace } from "../../board-art";
import { kit } from "../../kit";
import { useNewGame, times, type NewGameOptions } from "./useNewGame";

const props = defineProps<NewGameOptions>();
const actions = useViewActions({ cancel: props.cancel, download: props.download });
const { sel, busy, ranks, missing, details, blocked, small, repeat, chooseStyle, submit, dispose } =
  useNewGame(props);
onBeforeUnmount(dispose);
const preview = ref<HTMLCanvasElement>();
const cancelButton = ref<InstanceType<typeof UiButton>>();
watchPostEffect(() => {
  const canvas = preview.value;
  if (canvas)
    paintFace(canvas.getContext("2d")!, canvas.width, sel.size, canvas.width / (sel.size + 1), kit.surface);
});
async function startGame() {
  await submit();
  await nextTick();
  // 嵌套保护窗关闭时，开始按钮可能仍处于禁用状态。
  const button = cancelButton.value?.element;
  if (
    button?.isConnected &&
    !button.closest(".dialog")?.contains(document.activeElement) &&
    !document.querySelector("dialog[open]")
  )
    button.focus();
}
</script>

<template>
  <div class="setup-options">
    <h2>{{ t(mode === "ai" ? "ng.ai_title" : "ng.pvp_title") }}</h2>
    <div class="start-presets" :inert="busy">
      <UiButton id="preset-small" @click="small" :disabled="!sizes.includes(9)">
        {{ t("ng.preset") }}
      </UiButton>
      <UiButton id="preset-last" @click="repeat" :disabled="!previous || !sizes.includes(previous.size)">
        {{ t("ng.repeat") }}
      </UiButton>
    </div>
    <div class="body" :inert="busy">
      <div class="form-grid">
        <div class="form-item" :class="{ 'form-wide': mode === 'pvp' }">
          <label id="size-label">{{ t("board.size") }}</label>
          <div class="seg" id="seg-size" role="group" aria-labelledby="size-label">
            <UiButton
              variant="choice"
              v-for="n in sizes"
              :key="n"
              :data-v="n"
              :pressed="sel.size === n"
              @click="sel.size = n"
            >
              {{ t("board.lines", { n }) }}
            </UiButton>
          </div>
          <p v-if="!known" class="strength-note">{{ t("ng.size_restart") }}</p>
          <p v-if="known && es.engine?.model.startsWith('lionffen_')" class="strength-note">
            {{ t("pkg.cpu_upgrade") }}
          </p>
        </div>
        <template v-if="mode === 'ai'">
          <div class="form-item">
            <label>{{ t("ng.your_color") }}</label>
            <div class="seg" id="seg-color" role="group" :aria-label="t('ng.your_color')">
              <UiButton variant="choice" data-v="1" :pressed="sel.color === 1" @click="sel.color = 1">
                {{ t("ng.black_first") }}
              </UiButton>
              <UiButton variant="choice" data-v="2" :pressed="sel.color === 2" @click="sel.color = 2">
                {{ t("ng.white_second") }}
              </UiButton>
            </div>
          </div>
          <div class="form-item form-wide">
            <label for="in-difficulty">{{ t("ng.difficulty") }}</label>
            <div class="seg" id="seg-style" role="group" :aria-label="t('ng.difficulty')">
              <UiButton
                variant="choice"
                data-v="human"
                :pressed="sel.style === 'human'"
                @click="chooseStyle('human')"
              >
                {{
                  es.human_sl.installed ? t("diff.human") : t("ng.human_missing", { n: es.human_sl.size_mb })
                }}
              </UiButton>
              <UiButton
                variant="choice"
                data-v="rank"
                :pressed="sel.style === 'rank'"
                @click="chooseStyle('rank')"
              >
                {{ t("diff.quick") }}
              </UiButton>
            </div>
            <select id="in-difficulty" class="strength-select" v-model="sel.diff">
              <option v-for="x in ranks" :key="x.id" :value="x.id" :disabled="x.disabled">
                {{ x.label }}
              </option>
            </select>
            <details class="model-details">
              <summary>{{ t("ng.details") }}</summary>
              <p class="strength-note" id="difficulty-note">
                {{ t(sel.size === 19 ? "diff.rank_note" : "ng.small_rank_note") }}
              </p>
              <p class="strength-note" id="difficulty-details">{{ details }}</p>
            </details>
            <p class="strength-note" id="difficulty-high">
              {{ /^[5-9]d$/.test(sel.diff) ? t("diff.high_dan_note") : "" }}
            </p>
            <div id="human-required" class="strength-note" :hidden="!missing">
              {{ t("diff.download_required") }}
              <UiButton
                id="dlg-human-download"
                @click="actions.download($event.currentTarget as HTMLButtonElement)"
                :disabled="es.downloading"
              >
                {{ t("pkg.download", { n: es.human_sl.size_mb }) }}
              </UiButton>
            </div>
          </div></template
        ><template v-else>
          <div class="form-item">
            <label for="in-black">{{ t("ng.black_name") }}</label
            ><input class="field" id="in-black" v-model="sel.black" />
          </div>
          <div class="form-item">
            <label for="in-white">{{ t("ng.white_name") }}</label
            ><input class="field" id="in-white" v-model="sel.white" /></div
        ></template>
        <div class="form-item">
          <label>{{ t("ng.time") }}</label>
          <div class="seg" id="seg-time" role="group" :aria-label="t('ng.time')">
            <UiButton
              variant="choice"
              v-for="x in times"
              :key="x.id"
              :data-v="x.id"
              :pressed="x.id === sel.time"
              @click="sel.time = x.id"
            >
              {{ x.label || t("time.free_label") }}<span class="note">{{ t(x.noteKey) }}</span>
            </UiButton>
          </div>
        </div>
        <div class="form-item">
          <label>{{ t("ng.komi") }}</label>
          <div class="seg" id="seg-komi" role="group" :aria-label="t('ng.komi')">
            <UiButton variant="choice" data-v="7.5" :pressed="sel.komi === 7.5" @click="sel.komi = 7.5">
              {{ t("ng.komi_points", { n: 7.5 }) }}<span class="note">{{ t("ng.komi_std") }}</span>
            </UiButton>
            <UiButton variant="choice" data-v="6.5" :pressed="sel.komi === 6.5" @click="sel.komi = 6.5">
              {{ t("ng.komi_points", { n: 6.5 }) }}
            </UiButton>
            <UiButton variant="choice" data-v="0.5" :pressed="sel.komi === 0.5" @click="sel.komi = 0.5">
              {{ t("ng.komi_points", { n: 0.5 }) }}<span class="note">{{ t("ng.komi_handi") }}</span>
            </UiButton>
          </div>
        </div>
      </div>
    </div>
    <div class="actions">
      <UiButton ref="cancelButton" id="dlg-cancel" @click="actions.cancel">
        {{ t("ng.cancel") }}
      </UiButton>
      <UiButton variant="primary" id="dlg-start" @click="startGame" :disabled="blocked">
        {{ t("ng.start") }}
      </UiButton>
    </div>
  </div>
  <div class="setup-preview">
    <canvas
      ref="preview"
      id="setup-board"
      :data-size="sel.size"
      :aria-label="t('board.lines', { n: sel.size })"
      width="720"
      height="720"
    ></canvas>
  </div>
</template>
