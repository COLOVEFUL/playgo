<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { restoringTrial, suspendingGames } from "../../session";
import { isScreen } from "../../app/ports";
import { useViewActions } from "../../ui/useViewActions";
import HintList from "../../ui/HintList.vue";
import VariationBar from "../../ui/VariationBar.vue";
import Emphasis from "../../ui/Emphasis.vue";
import type { HintLabels } from "../../hint-panel";
import { computed, ref, watch } from "vue";
import { t } from "../../i18n";
import { coordName, fmtClock } from "../../domain/format";
import { scoreParts } from "../../analysis-view";
import Icon from "../../ui/Icon.vue";
import { usePlayTrend } from "./usePlayTrend";
import ScoreActions from "./ScoreActions.vue";
import PlayerCard from "./PlayerCard.vue";
import type { PlayModel, PlayActions } from "../../screens/play";
const props = defineProps<{ labels: HintLabels; model: PlayModel; actions: PlayActions }>();
const actions = useViewActions(props.actions, () => isScreen("play"));
const { tooltip, reading, hover } = usePlayTrend(() => props.model.trend);
const list = ref<HTMLDivElement>();
const s = computed(() => props.model.game);
const playing = computed(() => s.value?.status === "playing");
const scoring = computed(() => s.value?.status === "scoring");
const parts = computed(() =>
  s.value?.score_preview ? scoreParts(s.value.score_preview, s.value.komi) : null,
);
watch(
  () => s.value?.moves.length,
  () => {
    if (list.value) list.value.scrollTop = list.value.scrollHeight;
  },
  { flush: "post" },
);
</script>

<template>
  <main class="play-main">
    <aside class="panel left">
      <PlayerCard side="b" :game="model.game" :clocks="model.clocks" />
      <HintList :labels="labels" />
      <div class="rules-note" id="rules-note">
        <template v-if="s && s.time.main">
          <b>{{ t("play.rules_title") }}</b
          ><br /><Emphasis
            :text="
              t('play.rules_timed', {
                main: fmtClock(s.time.main, false),
                byo: s.time.byo,
                periods: s.time.periods,
              })
            "
          />
          <br /><Emphasis :text="t('play.rules_komi_move', { komi: s.komi, n: s.moves.length + 1 })" />
        </template>
        <template v-else-if="s"
          ><b>{{ t("play.rules_free") }}</b
          ><br />{{ t("play.rules_komi", { komi: s.komi }) }}<br /><Emphasis
            :text="t('play.rules_move', { n: s.moves.length + 1 })"
        /></template>
      </div>
      <div class="strength-note" id="strength-info">{{ model.strength }}</div>
    </aside>
    <section class="board-wrap">
      <div class="board-frame"><canvas id="play-canvas"></canvas></div>
    </section>
    <aside class="panel right play-side">
      <PlayerCard side="w" :game="model.game" :clocks="model.clocks" />
      <div id="play-history" :hidden="scoring">
        <div class="sec move-history">
          <h3>{{ t("play.recent") }}</h3>
          <div class="movelist" id="movelist" ref="list">
            <template v-if="s">
              <div class="mv-row" v-for="i in Math.ceil(s.moves.length / 2)" :key="i">
                <span v-for="m in s.moves.slice(i * 2 - 2, i * 2)" :key="m.n"
                  ><i class="n">{{ m.n }}.</i>
                  <b :class="m.color === 1 ? 'b' : 'w'"
                    >{{ m.color === 1 ? "●" : "○" }}
                    {{ m.point == null ? t("play.pass_mark") : coordName(m.point, s.size) }}</b
                  >
                </span>
              </div>
            </template>
          </div>
        </div>
        <div class="sec" id="trend-panel" :hidden="!model.trend.points.length">
          <h3>{{ t("play.trend") }}</h3>
          <div class="own-canvas-wrap">
            <canvas
              ref="trendCanvas"
              id="wr-cv"
              :title="tooltip"
              @pointermove="hover"
              width="536"
              height="192"
            ></canvas>
          </div>
          <div class="wr-now">
            <span
              >{{ t("stone.black") }} <b id="wr-b">{{ reading.black }}</b></span
            ><span id="wr-lead">{{ reading.lead }}</span
            ><span
              >{{ t("stone.white") }} <b id="wr-w">{{ reading.white }}</b></span
            >
          </div>
          <div class="wr-bar" :hidden="!reading.valid">
            <i id="wr-fill" :style="{ width: reading.width }"></i>
          </div>
          <small class="trend-source" id="wr-source">{{ reading.source }}</small>
        </div>
      </div>
      <section id="score-panel" :hidden="!scoring" aria-live="polite">
        <template v-if="scoring && s">
          <div class="sec">
            <h3>{{ t("play.score_title") }}</h3>
            <template v-if="parts">
              <div class="score-line">
                <span class="stone-ico b"></span><Emphasis :text="t('play.black_area', parts)" />
              </div>
              <div class="score-line">
                <span class="stone-ico w"></span><Emphasis :text="t('play.white_area', parts)" />
              </div>
              <strong>{{ model.summary }}</strong>
              <p><Emphasis :text="t(s.takeover ? 'play.score_desc_takeover' : 'play.score_desc')" /></p>
            </template>
            <p v-else><Emphasis :text="t('play.scoring_wait')" /></p>
          </div>
          <ScoreActions
            :key="model.revision"
            :revision="model.revision"
            :ready="!!parts"
            :actions="actions"
          />
        </template>
      </section>
    </aside>
  </main>
  <footer class="controls">
    <UiButton id="btn-undo" :disabled="!model.canUndo" @click="actions.undo">
      <Icon name="undo" />{{ t("play.undo") }}<span class="kbd">Ctrl+Z</span>
    </UiButton>
    <UiButton id="btn-pass" :disabled="!model.canPass" @click="actions.pass">
      {{ t("play.pass") }}
    </UiButton>
    <UiButton id="btn-score" :disabled="!playing" @click="actions.score">
      {{ t("play.score_btn") }}
    </UiButton>
    <div class="divider"></div>
    <UiButton
      variant="toggle"
      id="btn-hint"
      :pressed="model.hints"
      @click="actions.hints"
      :disabled="!playing"
    >
      <Icon name="hint" />{{ t("play.hint_toggle") }}
    </UiButton>
    <UiButton
      variant="toggle"
      id="btn-terr"
      :pressed="model.territory"
      @click="actions.territory"
      :disabled="!playing"
    >
      <Icon name="territory" />{{ t("play.terr_toggle") }}
    </UiButton>
    <div class="divider"></div>
    <UiButton
      id="btn-previous-trial"
      :disabled="!!restoringTrial"
      :hidden="!model.previous"
      :title="model.previous"
      @click="actions.previous"
    >
      <Icon name="swap" />{{ t("trial.previous") }}
    </UiButton>
    <UiButton id="btn-review" @click="actions.review" :hidden="!model.canReview">
      {{ t("rv.return") }}
    </UiButton>
    <UiButton
      variant="primary"
      id="btn-suspend"
      :disabled="suspendingGames.has(model.revision)"
      @click="actions.suspend(model.revision)"
      :hidden="!model.canSuspend"
      class="pause-game"
    >
      <Icon name="pause" />{{ t("save.away") }}
    </UiButton>
    <UiButton id="btn-menu" @click="actions.menu">
      <Icon name="home" />{{
        t(
          s?.status === "playing" && !s.takeover && !s.clocks["1"].unlimited
            ? "play.menu_timed"
            : "play.menu",
        )
      }}
    </UiButton>
    <UiButton variant="danger" id="btn-resign" :disabled="!playing" @click="actions.resign">
      {{ t("play.resign") }}
    </UiButton>
  </footer>
  <VariationBar />
</template>
