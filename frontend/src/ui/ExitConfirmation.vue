<script setup lang="ts">
import { t } from "../i18n";
</script>

<template>
  <h2 id="exit-title">{{ t("exit.title") }}</h2>
  <p class="body" id="exit-detail">{{ t("exit.detail") }}</p>
  <p role="alert"></p>
  <div class="actions">
    <button id="exit-cancel" class="btn" autofocus>{{ t("ng.cancel") }}</button>
    <button id="exit-confirm" class="btn">{{ t("nav.exit") }}</button>
  </div>
</template>
