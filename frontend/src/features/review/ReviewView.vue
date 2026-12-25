<script setup lang="ts">
import HintList from "../../ui/HintList.vue";
import VariationBar from "../../ui/VariationBar.vue";
import Emphasis from "../../ui/Emphasis.vue";
import type { HintLabels } from "../../hint-panel";
import { computed } from "vue";
import Icon from "../../ui/Icon.vue";
import { t } from "../../i18n";
import type { ReviewModel } from "../../screens/review";
const props = defineProps<{ labels: HintLabels; model: ReviewModel }>();
const move = computed(() => props.model.move);
</script>

<template>
  <main class="play-main">
    <aside class="panel review-pane review-live">
      <div class="review-players">
        <span class="stone-ico b"></span><span class="p-name" id="rv-black"></span>
        <span class="stone-ico w"></span><span class="p-name" id="rv-white"></span>
      </div>
      <div class="review-context">
        <strong id="rv-turn"></strong>
        <button
          class="btn"
          id="rv-import"
          :aria-label="t('rec.import')"
          data-record-import
          :title="t('rec.import_tip')"
        >
          <Icon name="import" /><span>{{ t("rec.import") }}</span>
        </button>
        <input id="rv-import-file" type="file" hidden />
      </div>
      <div id="rv-quick-notice" role="status" hidden>{{ t("hint.previous_stale") }}</div>
      <div class="review-quiet">
        <canvas class="bowl" id="rv-bowl" width="420" height="420" aria-hidden="true"></canvas>
        <button class="btn" id="rv-open"><Icon name="hint" />{{ t("review.open") }}</button>
      </div>
      <HintList :labels="labels" review />
      <div class="rules-note" id="rv-meta">
        {{ model.meta }}<b>{{ model.marks }}</b>
      </div>
    </aside>
    <section class="board-wrap">
      <div class="board-frame"><canvas id="rv-canvas"></canvas></div>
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
        <div class="own-canvas-wrap"><canvas id="rv-curve" width="536" height="300"></canvas></div>
        <div class="curve-axis">
          <span>0</span><span id="rv-curve-position"></span><span id="rv-curve-total">0</span>
        </div>
      </section>
      <section class="sec key-picks" id="rv-keys" hidden></section>
    </aside>
  </main>
  <footer class="review-bar">
    <button class="nav-btn" id="rv-home" :title="t('rv.first')"><Icon name="first" /></button>
    <button class="nav-btn" id="rv-prev" :title="t('rv.prev') + ' · ' + t('rv.undo_tip')">
      <Icon name="back" />
    </button>
    <div class="move-label" id="rv-label">0 / 0</div>
    <button class="nav-btn" id="rv-next" :title="t('rv.next')"><Icon name="next" /></button>
    <button class="nav-btn" id="rv-end" :title="t('rv.last')"><Icon name="last" /></button>
    <button class="btn primary" id="rv-quick" hidden></button>
    <input
      type="range"
      class="move-slider"
      id="rv-slider"
      :aria-label="t('play.moves')"
      min="0"
      max="0"
      value="0"
    />
    <div class="divider"></div>
    <button class="btn toggle" id="rv-terr"><Icon name="territory" />{{ t("rv.terr") }}</button>
    <button class="btn toggle" id="rv-hint"><Icon name="hint" />{{ t("play.hint_toggle") }}</button>
    <div class="divider"></div>
    <button class="btn" id="rv-takeover">{{ t("rv.takeover") }}</button>
    <button class="btn" id="rv-back">{{ t("rv.menu") }}</button>
  </footer>
  <nav class="rv-tabs" :aria-label="t('review.actions')">
    <button data-tab="live">{{ t("review.moves") }}</button>
    <button data-tab="keys">{{ t("review.keys") }}</button>
    <button data-tab="chart">{{ t("review.graph") }}</button>
  </nav>
  <VariationBar />
</template>
