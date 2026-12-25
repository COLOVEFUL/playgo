<script setup lang="ts">
import Icon from "../ui/Icon.vue";
import { t } from "../i18n";
</script>

<template>
  <header>
    <button class="logo" id="nav-home">
      <span class="badge">弈</span><span class="name">PlayGo</span
      ><span class="sub">{{ t("app.tagline") }}</span>
    </button>
    <nav class="navigation">
      <button id="nav-desk"></button>
      <button id="nav-play" hidden></button>
      <button id="nav-review" hidden></button>
      <button id="nav-records"></button>
    </nav>
    <div class="spacer"></div>
    <span class="mode-chip" id="top-chip" style="display: none"></span>
    <button class="icon-btn" id="nav-kit"><Icon name="board" /><span></span></button>
    <button class="icon-btn" id="nav-lang" :title="t('app.lang_tip')">EN</button>
    <button class="icon-btn" id="nav-exit" aria-haspopup="dialog"><Icon name="power" /><span></span></button>
  </header>
  <div id="save-notice" role="alert" hidden><span></span><button class="btn" id="retry-save"></button></div>
  <section class="screen" id="screen-menu"></section>
  <section class="screen" id="screen-play"></section>
  <section class="screen" id="screen-review"></section>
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
  <div id="toast"></div>
</template>
