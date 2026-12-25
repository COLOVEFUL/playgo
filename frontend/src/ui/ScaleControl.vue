<script setup lang="ts">
import Icon from "./Icon.vue";
import { t } from "../i18n";
defineProps<{ min: number; max: number }>();
</script>

<template>
  <div class="scale-tools">
    <span>{{ t("scale.title") }}</span>
    <button type="button" data-scale="less" :title="t('scale.less')" :aria-label="t('scale.less')">
      <Icon name="minus" />
    </button>
    <input type="range" :min="min" :max="max" step="1" :aria-label="t('scale.title')" />
    <button type="button" data-scale="more" :title="t('scale.more')" :aria-label="t('scale.more')">
      <Icon name="plus" />
    </button>
    <button type="button" data-scale="reset" :title="t('scale.reset')" :aria-label="t('scale.reset')">
      <Icon name="reset" />
    </button>
  </div>
  <button type="button" data-scale="toggle"></button>
</template>
