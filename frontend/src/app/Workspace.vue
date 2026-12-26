<script setup lang="ts">
import UiButton from "../ui/UiButton.vue";
import { notice, retrySave, session, restoreGame, restoringGame } from "../session";
import { message } from "../ui/dialog";
import Icon from "../ui/Icon.vue";
import { t, lang, setLang } from "../i18n";
import { navigation, showScreen, currentGame, finishExit } from "./ports";
import { useViewActions } from "../ui/useViewActions";
import { openKit } from "../kit-picker";
import { confirmExit } from "../exit";
import ScaleControl from "../ui/ScaleControl.vue";
import { computed, shallowReactive } from "vue";
import Desk from "../features/desk/Desk.vue";
import PlayView from "../features/play/PlayView.vue";
import ReviewView from "../features/review/ReviewView.vue";
import { desk, actions, initMenu, deactivateMenu } from "../screens/menu";
import { playModel, playActions, initPlay, releasePlay } from "../screens/play";
import { reviewActions, reviewModel, initReview, releaseReview } from "../screens/review";
import type { HintLabels } from "../hint-panel";

const props = defineProps<{ generation: number }>();
const views = computed(() => ({
  key: props.generation,
  play: shallowReactive<HintLabels>({}),
  review: shallowReactive<HintLabels>({}),
}));
const active = computed(() =>
  navigation.screen === "menu" ? (desk.library ? "records" : "desk") : navigation.screen,
);
const nav = useViewActions({
  retrySave,
  home: () => showScreen("menu", "engine"),
  records: () => showScreen("menu", "records"),
  review: () => {
    if (navigation.screen !== "review") actions.review();
  },
  play: () => {
    const game = currentGame();
    if (game && game.status !== "ended") showScreen("play");
    else if (session?.paused) void restoreGame();
  },
  kit: openKit,
  language: () => setLang(lang() === "zh" ? "en" : "zh"),
  exit: () => confirmExit(session?.revision, finishExit),
});
</script>

<template>
  <header>
    <button class="logo" id="nav-home" :aria-label="t('app.home')" :title="t('app.tagline')" @click="nav.home">
      <img class="badge" src="../brand/ifgo.svg" alt="" />
      <span v-if="lang() === 'zh'" class="brand-zh">如弈</span>
      <img class="wordmark" src="../brand/ifgo-wordmark.svg" alt="IfGo" />
    </button>
    <nav class="navigation">
      <button id="nav-desk" @click="nav.home" :aria-current="active === 'desk' ? 'page' : undefined">
        {{ t("nav.desk") }}
      </button>
      <button
        id="nav-play"
        :disabled="restoringGame"
        @click="nav.play"
        :hidden="active !== 'play' && !navigation.canPlay"
        :aria-current="active === 'play' ? 'page' : undefined"
      >
        {{ t(navigation.trial ? "nav.trial" : "nav.play") }}
      </button>
      <button
        id="nav-review"
        @click="nav.review"
        :hidden="active !== 'review' && !navigation.canReview"
        :aria-current="active === 'review' ? 'page' : undefined"
      >
        {{ t("nav.review") }}
      </button>
      <button id="nav-records" @click="nav.records" :aria-current="active === 'records' ? 'page' : undefined">
        {{ t("menu.card_review") }}
      </button>
    </nav>
    <div class="spacer"></div>
    <span class="mode-chip" id="top-chip" :hidden="active !== 'play'" :title="playModel.chipTitle">{{
      playModel.chip
    }}</span>
    <ScaleControl :key="generation" />
    <UiButton
      variant="icon"
      id="nav-kit"
      @click="nav.kit"
      :title="t('kit.settings')"
      :aria-label="t('kit.settings')"
    >
      <Icon name="board" /><span>{{ t("kit.title") }}</span>
    </UiButton>
    <UiButton variant="icon" id="nav-lang" @click="nav.language" :title="t('app.lang_tip')">
      {{ lang() === "zh" ? "EN" : "中" }}
    </UiButton>
    <UiButton
      variant="icon"
      id="nav-exit"
      @click="nav.exit"
      aria-haspopup="dialog"
      :title="t('nav.exit')"
      :aria-label="t('nav.exit')"
    >
      <Icon name="power" /><span>{{ t("nav.exit") }}</span>
    </UiButton>
  </header>
  <div id="save-notice" role="alert" :hidden="!notice.text">
    <span>{{ notice.text }}</span>
    <UiButton id="retry-save" @click="nav.retrySave" :hidden="!notice.retry" :disabled="notice.busy">
      {{ t("save.retry") }}
    </UiButton>
  </div>
  <section
    class="screen"
    id="screen-menu"
    :class="{ active: navigation.screen === 'menu', library: desk.library }"
  >
    <Desk
      :key="views.key"
      :model="desk"
      :actions="actions"
      @vue:mounted="initMenu()"
      @vue:before-unmount="deactivateMenu()"
    />
  </section>
  <section
    class="screen"
    id="screen-play"
    :class="{ active: navigation.screen === 'play', 'is-scoring': playModel.game?.status === 'scoring' }"
  >
    <PlayView
      :key="views.key"
      :labels="views.play"
      :model="playModel"
      :actions="playActions"
      @vue:mounted="initPlay(views.play)"
      @vue:before-unmount="releasePlay()"
    />
  </section>
  <section
    class="screen"
    id="screen-review"
    :data-tab="reviewModel.tab"
    :class="{ active: navigation.screen === 'review', 'with-hints': reviewModel.hints }"
  >
    <ReviewView
      :key="views.key"
      :labels="views.review"
      :model="reviewModel"
      :actions="reviewActions"
      @vue:mounted="initReview(views.review)"
      @vue:before-unmount="releaseReview()"
    />
  </section>
  <div class="overlay" id="overlay">
    <div
      class="dialog"
      id="dialog"
      role="dialog"
      aria-modal="true"
      aria-labelledby="dialog-title"
      tabindex="-1"
    ></div>
  </div>
  <div id="toast" role="status" :class="{ show: message.visible, error: message.visible && message.error }">
    {{ message.text }}
  </div>
</template>
