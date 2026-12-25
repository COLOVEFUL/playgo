<script setup lang="ts">
import { t, type MsgKey } from "../../i18n";
import { difficultyLabel } from "../../difficulty";
import type { EngineStatus } from "../../types";
defineProps<{
  mode: "ai" | "pvp";
  sizes: number[];
  previous?: { size: number };
  es: EngineStatus;
  style: "human" | "rank";
  known: boolean;
  sel: { time: string; diff: string; size: number; color: number };
  times: { id: string; label: string; noteKey: MsgKey }[];
}>();
</script>

<template>
  <div class="setup-options">
    <h2>{{ t(mode === "ai" ? "ng.ai_title" : "ng.pvp_title") }}</h2>
    <div class="start-presets">
      <button class="btn" id="preset-small" :disabled="!sizes.includes(9)">{{ t("ng.preset") }}</button>
      <button class="btn" id="preset-last" :disabled="!previous || !sizes.includes(previous.size)">
        {{ t("ng.repeat") }}
      </button>
    </div>
    <div class="body">
      <div class="form-grid">
        <div class="form-item" :class="{ 'form-wide': mode === 'pvp' }">
          <label id="size-label">{{ t("board.size") }}</label>
          <div class="seg" id="seg-size" role="group" aria-labelledby="size-label">
            <button v-for="n in sizes" :key="n" :data-v="n" :class="{ on: sel.size === n }">
              {{ t("board.lines", { n }) }}
            </button>
          </div>
          <p v-if="!known" class="strength-note">{{ t("ng.size_restart") }}</p>
          <p v-if="known && es.engine?.model.startsWith('lionffen_')" class="strength-note">
            {{ t("pkg.cpu_upgrade") }}
          </p>
        </div>
        <template v-if="mode === 'ai'">
          <div class="form-item">
            <label>{{ t("ng.your_color") }}</label>
            <div class="seg" id="seg-color">
              <button data-v="1" :class="{ on: sel.color === 1 }">{{ t("ng.black_first") }}</button>
              <button data-v="2" :class="{ on: sel.color === 2 }">{{ t("ng.white_second") }}</button>
            </div>
          </div>
          <div class="form-item form-wide">
            <label for="in-difficulty">{{ t("ng.difficulty") }}</label>
            <div class="seg" id="seg-style">
              <button data-v="human" :class="{ on: style === 'human' }">
                {{
                  es.human_sl.installed ? t("diff.human") : t("ng.human_missing", { n: es.human_sl.size_mb })
                }}
              </button>
              <button data-v="rank" :class="{ on: style === 'rank' }">{{ t("diff.quick") }}</button>
            </div>
            <select id="in-difficulty" class="strength-select">
              <option v-for="x in es.difficulties" :key="x.id" :value="x.id" :selected="x.id === sel.diff">
                {{ difficultyLabel(x.id, style) }}
              </option>
            </select>
            <details class="model-details">
              <summary>{{ t("ng.details") }}</summary>
              <p class="strength-note" id="difficulty-note"></p>
              <p class="strength-note" id="difficulty-details"></p>
            </details>
            <p class="strength-note" id="difficulty-high"></p>
            <div id="human-required" class="strength-note" :hidden="es.human_sl.installed">
              {{ t("diff.download_required") }}
              <button class="btn" id="dlg-human-download" :disabled="es.downloading">
                {{ t("pkg.download", { n: es.human_sl.size_mb }) }}
              </button>
            </div>
          </div></template
        ><template v-else>
          <div class="form-item">
            <label>{{ t("ng.black_name") }}</label
            ><input class="btn" id="in-black" :value="t('play.default_black')" style="text-align: left" />
          </div>
          <div class="form-item">
            <label>{{ t("ng.white_name") }}</label
            ><input
              class="btn"
              id="in-white"
              :value="t('play.default_white')"
              style="text-align: left"
            /></div
        ></template>
        <div class="form-item">
          <label>{{ t("ng.time") }}</label>
          <div class="seg" id="seg-time">
            <button v-for="x in times" :key="x.id" :data-v="x.id" :class="{ on: x.id === sel.time }">
              {{ x.label || t("time.free_label") }}<span class="note">{{ t(x.noteKey) }}</span>
            </button>
          </div>
        </div>
        <div class="form-item">
          <label>{{ t("ng.komi") }}</label>
          <div class="seg" id="seg-komi">
            <button data-v="7.5" class="on">
              {{ t("ng.komi_points", { n: 7.5 }) }}<span class="note">{{ t("ng.komi_std") }}</span>
            </button>
            <button data-v="6.5">{{ t("ng.komi_points", { n: 6.5 }) }}</button>
            <button data-v="0.5">
              {{ t("ng.komi_points", { n: 0.5 }) }}<span class="note">{{ t("ng.komi_handi") }}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
    <div class="actions">
      <button class="btn" id="dlg-cancel">{{ t("ng.cancel") }}</button>
      <button class="btn primary" id="dlg-start">{{ t("ng.start") }}</button>
    </div>
  </div>
  <div class="setup-preview"><canvas id="setup-board" width="720" height="720"></canvas></div>
</template>
