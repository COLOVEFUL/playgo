<script setup lang="ts">
import Icon from "./Icon.vue";
import { t } from "../i18n";
import { computed, nextTick, onMounted, onScopeDispose, useTemplateRef } from "vue";
import { level, min, max, opened, adjust, layout } from "../board-scale";
import { useViewActions } from "./useViewActions";

const owner = Symbol();
const isOpen = computed(() => opened.value === owner);
const title = computed(() => t(isOpen.value ? "scale.close" : "scale.title"));
const label = computed(() =>
  level.value === 0
    ? t("scale.auto")
    : t(level.value < 0 ? "scale.smaller" : "scale.larger", { n: Math.abs(level.value) }),
);
const slider = useTemplateRef<HTMLInputElement>("slider");
const toggle = useTemplateRef<HTMLButtonElement>("toggle");
function focusSlider() {
  void nextTick(() => {
    if (isOpen.value) slider.value?.focus({ preventScroll: true });
  });
}
const actions = useViewActions({
  expand() {
    opened.value = isOpen.value ? null : owner;
    focusSlider();
  },
  change(n: number) {
    adjust(n);
    focusSlider();
  },
  input(event: Event) {
    adjust((event.currentTarget as HTMLInputElement).valueAsNumber);
  },
  close(event: KeyboardEvent) {
    if (!isOpen.value) return;
    event.preventDefault();
    event.stopPropagation();
    opened.value = null;
    void nextTick(() => toggle.value?.focus({ preventScroll: true }));
  },
});
onMounted(layout);
onScopeDispose(() => {
  if (isOpen.value) opened.value = null;
});
</script>

<template>
  <div
    class="board-scale"
    role="group"
    :aria-label="t('scale.title')"
    :class="{ expanded: isOpen, adjusted: level !== 0 }"
    @keydown.esc="actions.close"
  >
    <div class="scale-tools">
      <span>{{ t("scale.title") }}</span>
      <button
        type="button"
        data-scale="less"
        :disabled="level === min"
        @click="actions.change(level - 1)"
        :title="t('scale.less')"
        :aria-label="t('scale.less')"
      >
        <Icon name="minus" />
      </button>
      <input
        ref="slider"
        type="range"
        :value="level"
        :aria-valuetext="label"
        :title="t('scale.title') + ' · ' + label"
        @input="actions.input"
        @keydown.left.stop
        @keydown.right.stop
        @keydown.up.stop
        @keydown.down.stop
        :min="min"
        :max="max"
        step="1"
        :aria-label="t('scale.title')"
      />
      <button
        type="button"
        data-scale="more"
        :disabled="level === max"
        @click="actions.change(level + 1)"
        :title="t('scale.more')"
        :aria-label="t('scale.more')"
      >
        <Icon name="plus" />
      </button>
      <button
        type="button"
        data-scale="reset"
        :disabled="level === 0"
        @click="actions.change(0)"
        :title="t('scale.reset')"
        :aria-label="t('scale.reset')"
      >
        <Icon name="reset" />
      </button>
    </div>
    <button
      type="button"
      ref="toggle"
      data-scale="toggle"
      :title="title"
      :aria-label="title"
      :aria-expanded="isOpen"
      @click="actions.expand"
    >
      <Icon :name="isOpen ? 'close' : 'resize'" />
    </button>
  </div>
</template>
