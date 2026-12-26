<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { isScreen } from "../../app/ports";
import RecordImport from "../../ui/RecordImport.vue";
import HintList from "../../ui/HintList.vue";
import VariationBar from "../../ui/VariationBar.vue";
import Emphasis from "../../ui/Emphasis.vue";
import type { HintLabels } from "../../hint-panel";
import { useReviewNavigation } from "./useReviewNavigation";
import { computed } from "vue";
import Icon from "../../ui/Icon.vue";
import { t } from "../../i18n";
import { useViewActions } from "../../ui/useViewActions";
import type { ReviewModel, ReviewActions } from "../../screens/review";
const props = defineProps<{ labels: HintLabels; model: ReviewModel; actions: ReviewActions }>();
const actions = useViewActions(props.actions, () => isScreen("review"));
const { position, total, go, jump, label } = useReviewNavigation(
  () => props.model.position,
  props.model.navigate,
);
const move = computed(() => props.model.move);
</script>

<template>
  <main class="play-main">
    <aside class="panel review-pane review-live">
      <div class="review-players">
        <span class="stone-ico b"></span
        ><span class="p-name" id="rv-black" :title="model.black">{{ model.black }}</span>
        <span class="stone-ico w"></span
        ><span class="p-name" id="rv-white" :title="model.white">{{ model.white }}</span>
      </div>
      <div class="review-context">
        <strong id="rv-turn">{{ model.turn }}</strong>
        <RecordImport screen="review" button-id="rv-import" file-id="rv-import-file" icon />
      </div>
      <div id="rv-quick-notice" role="status" :hidden="!model.stale">{{ t("hint.previous_stale") }}</div>
      <div class="review-quiet">
        <canvas class="bowl" id="rv-bowl" width="420" height="420" aria-hidden="true"></canvas>
        <UiButton id="rv-open" @click="actions.hints" :disabled="model.disabled">
          <Icon name="hint" />{{ t("review.open") }}
        </UiButton>
      </div>
      <HintList :labels="labels" review />
      <div class="rules-note" id="rv-meta">
        {{ model.meta }}<b>{{ model.marks }}</b>
      </div>
    </aside>
    <section class="board-wrap">
      <div class="board-frame"><canvas id="rv-canvas" :inert="model.disabled"></canvas></div>
    </section>
    <aside class="panel review-pane review-side">
      <section class="sec review-move-sec">
        <div id="rv-moveinfo" :data-grade="move?.grade ?? ''">
          <template v-if="!move">—</template>
          <template v-else-if="move.kind === 'move'">
            <div class="rv-hand">
              <h3>
                {{ t("rv.analysis_title") }}<small>{{ move.origin }}</small>
              </h3>
              <span
                ><Emphasis :text="move.caption" /> <b>{{ move.point }}</b>
                <b class="hint-grade">{{ move.gradeLabel }}</b></span
              >
            </div>
            <div class="rv-estimate">
              <span><Emphasis :text="move.rate" /></span><span><Emphasis :text="move.lead" /></span>
            </div>
            <div class="rv-change">{{ move.change }}</div>
            <div v-if="move.loss" class="rv-loss">{{ move.loss }}</div>
            <div v-if="move.best" class="rv-best">
              {{ t("rv.suggest") }}<b>{{ move.best }}</b
              >{{ move.bestRate }}
            </div>
          </template>
          <template v-else>
            <h3>
              {{ t("rv.analysis_title") }}<small>{{ move.origin }}</small>
            </h3>
            <template v-if="move.kind === 'start'"
              ><Emphasis :text="move.text" /><br />{{ t("rv.ai_best") }}<b>{{ move.best }}</b></template
            >
            <span v-else style="color: var(--ink-dim)"><Emphasis :text="move.text" /></span>
          </template>
        </div>
      </section>
      <div class="analysis-tools" id="rv-task"></div>
      <section class="sec review-curve-sec">
        <div class="curve-heading">
          <h3>{{ t("rv.curve_title") }}</h3>
          <span id="rv-curve-hint">{{ t("rv.curve_tip") }}</span>
        </div>
        <div class="own-canvas-wrap">
          <canvas id="rv-curve" ref="curve" @click="jump" width="536" height="300"></canvas>
        </div>
        <div class="curve-axis">
          <span>0</span><span id="rv-curve-position">{{ label }}</span
          ><span id="rv-curve-total">{{ total }}</span>
        </div>
      </section>
      <section class="sec key-picks" id="rv-keys" :hidden="!model.hasRecord"></section>
    </aside>
  </main>
  <footer class="review-bar">
    <UiButton variant="nav" id="rv-home" :disabled="position.locked" @click="go(0)" :title="t('rv.first')">
      <Icon name="first" />
    </UiButton>
    <UiButton
      variant="nav"
      id="rv-prev"
      :disabled="position.locked"
      @click="go(position.index - 1)"
      :title="t('rv.prev') + ' · ' + t('rv.undo_tip')"
    >
      <Icon name="back" />
    </UiButton>
    <div class="move-label" id="rv-label">{{ label }}</div>
    <UiButton
      variant="nav"
      id="rv-next"
      :disabled="position.locked"
      @click="go(position.index + 1)"
      :title="t('rv.next')"
    >
      <Icon name="next" />
    </UiButton>
    <UiButton variant="nav" id="rv-end" :disabled="position.locked" @click="go(total)" :title="t('rv.last')">
      <Icon name="last" />
    </UiButton>
    <UiButton variant="primary" id="rv-quick" hidden :disabled="model.disabled"></UiButton>
    <input
      type="range"
      class="move-slider"
      id="rv-slider"
      :aria-label="t('play.moves')"
      min="0"
      :max="total"
      :value="position.index"
      :disabled="position.locked"
      :aria-valuetext="label"
      @input="go(($event.currentTarget as HTMLInputElement).valueAsNumber)"
    />
    <div class="divider"></div>
    <UiButton
      variant="toggle"
      id="rv-terr"
      @click="actions.territory"
      :pressed="model.territory"
      :disabled="model.disabled"
    >
      <Icon name="territory" />{{ t("rv.terr") }}
    </UiButton>
    <UiButton
      variant="toggle"
      id="rv-hint"
      @click="actions.hints"
      :pressed="model.hints"
      :disabled="model.disabled"
    >
      <Icon name="hint" />{{ t("play.hint_toggle") }}
    </UiButton>
    <div class="divider"></div>
    <UiButton id="rv-takeover" @click="actions.takeover" :disabled="!model.canTakeover">
      {{ t("rv.takeover") }}
    </UiButton>
    <UiButton id="rv-back" @click="actions.back">{{ t("rv.menu") }}</UiButton>
  </footer>
  <nav class="rv-tabs" :aria-label="t('review.actions')">
    <button data-tab="live" :aria-pressed="model.tab === 'live'" @click="actions.tab('live')">
      {{ t("review.moves") }}
    </button>
    <button data-tab="keys" :aria-pressed="model.tab === 'keys'" @click="actions.tab('keys')">
      {{ t("review.keys") }}
    </button>
    <button data-tab="chart" :aria-pressed="model.tab === 'chart'" @click="actions.tab('chart')">
      {{ t("review.graph") }}
    </button>
  </nav>
  <VariationBar />
</template>
