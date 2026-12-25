<script setup lang="ts">
import HintList from "../../ui/HintList.vue";
import VariationBar from "../../ui/VariationBar.vue";
import Emphasis from "../../ui/Emphasis.vue";
import type { HintLabels } from "../../hint-panel";
import { computed, ref, watch } from "vue";
import { t } from "../../i18n";
import { coordName, fmtClock } from "../../domain/format";
import { scoreParts } from "../../analysis-view";
import Icon from "../../ui/Icon.vue";
import PlayerCard from "./PlayerCard.vue";
import type { PlayModel, PlayActions } from "../../screens/play";
const props = defineProps<{ labels: HintLabels; model: PlayModel; actions: PlayActions }>();
const list = ref<HTMLDivElement>();
const s = computed(() => props.model.game);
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
      <div class="strength-note" id="strength-info"></div>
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
        <div class="sec" id="trend-panel">
          <h3>{{ t("play.trend") }}</h3>
          <div class="own-canvas-wrap"><canvas id="wr-cv" width="536" height="192"></canvas></div>
          <div class="wr-now">
            <span>{{ t("stone.black") }} <b id="wr-b">—</b></span
            ><span id="wr-lead"></span><span>{{ t("stone.white") }} <b id="wr-w">—</b></span>
          </div>
          <div class="wr-bar" hidden><i id="wr-fill"></i></div>
          <small class="trend-source" id="wr-source"></small>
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
          <div class="actions">
            <button
              v-if="parts"
              class="btn primary"
              id="dlg-confirm"
              @click="actions.confirm(model.revision)"
            >
              {{ t("play.score_confirm") }}
            </button>
            <button class="btn" id="dlg-continue" @click="actions.resume">
              {{ t("play.score_resume") }}
            </button>
          </div>
        </template>
      </section>
    </aside>
  </main>
  <footer class="controls">
    <button class="btn" id="btn-undo" @click="actions.undo">
      <Icon name="undo" />{{ t("play.undo") }}<span class="kbd">Ctrl+Z</span>
    </button>
    <button class="btn" id="btn-pass" @click="actions.pass">{{ t("play.pass") }}</button>
    <button class="btn" id="btn-score" @click="actions.score">{{ t("play.score_btn") }}</button>
    <div class="divider"></div>
    <button class="btn toggle" id="btn-hint"><Icon name="hint" />{{ t("play.hint_toggle") }}</button>
    <button class="btn toggle" id="btn-terr"><Icon name="territory" />{{ t("play.terr_toggle") }}</button>
    <div class="divider"></div>
    <button class="btn" id="btn-previous-trial" hidden><Icon name="swap" />{{ t("trial.previous") }}</button>
    <button class="btn" id="btn-review" @click="actions.review" style="display: none">
      {{ t("rv.return") }}
    </button>
    <button class="btn pause-game" id="btn-suspend" @click="actions.suspend($event)" hidden>
      <Icon name="pause" />{{ t("save.away") }}
    </button>
    <button class="btn" id="btn-menu" @click="actions.menu">
      <Icon name="home" />{{
        t(
          s?.status === "playing" && !s.takeover && !s.clocks["1"].unlimited
            ? "play.menu_timed"
            : "play.menu",
        )
      }}
    </button>
    <button class="btn danger" id="btn-resign" @click="actions.resign">{{ t("play.resign") }}</button>
  </footer>
  <VariationBar />
</template>
