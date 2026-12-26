<script setup lang="ts">
import UiButton from "./UiButton.vue";
import { t, type MsgKey } from "../i18n";
import { boards, pieces, presets, signals } from "../kit";
import Icon from "./Icon.vue";
const groups = { surface: boards, piece: pieces, signal: signals };
const text = (key: string) => t(("kit." + key) as MsgKey);
</script>

<template>
  <div class="kit-head">
    <h2 id="kit-title">{{ t("kit.settings") }}</h2>
    <UiButton variant="icon" data-cancel :aria-label="t('kit.cancel')"><Icon name="close" /></UiButton>
  </div>
  <div class="kit-body">
    <div class="kit-preview">
      <canvas id="kit-sample" width="840" height="840" :aria-label="t('kit.preview')"></canvas>
      <div class="kit-size">
        <button v-for="n in [9, 13, 19]" :key="n" :data-size="n">{{ t("board.lines", { n }) }}</button>
        <label><input type="checkbox" id="kit-gray" /> {{ t("kit.gray") }}</label>
      </div>
      <p>{{ t("kit.tip") }}</p>
    </div>
    <div class="kit-fields" data-layer="preset">
      <div class="kit-tabs seg">
        <button
          v-for="key in ['preset', 'surface', 'piece', 'signal']"
          :key="key"
          :data-layer-choice="key"
          :aria-pressed="key === 'preset'"
        >
          {{ text(key) }}
        </button>
      </div>
      <section>
        <h3>{{ t("kit.preset") }}</h3>
        <div class="kit-options preset">
          <button v-for="(p, i) in presets" :key="i" :data-preset="i">
            <canvas width="268" height="122" aria-hidden="true"></canvas>{{ text(p.surface) }}
          </button>
        </div>
      </section>
      <section v-for="(list, kind) in groups" :key="kind">
        <h3>{{ text(kind) }}</h3>
        <div class="kit-options" :class="kind">
          <button v-for="v in list" :key="v" v-bind="{ ['data-' + kind]: v }">
            <canvas
              :width="kind === 'signal' ? 270 : 144"
              :height="kind === 'signal' ? 48 : 84"
              aria-hidden="true"
            ></canvas>
            {{ text(v) }}
          </button>
        </div>
      </section>
    </div>
  </div>
  <div class="kit-actions">
    <UiButton id="kit-reset">{{ t("kit.reset") }}</UiButton>
    <UiButton data-cancel>{{ t("kit.cancel") }}</UiButton>
    <UiButton variant="primary" id="kit-apply">{{ t("kit.apply") }}</UiButton>
  </div>
</template>
