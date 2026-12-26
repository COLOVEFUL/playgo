<script setup lang="ts">
import UiButton from "../../ui/UiButton.vue";
import { computed, type ShallowRef } from "vue";
import type { Tasks, Keys, Action } from "./sidebar-view";
import Icon from "../../ui/Icon.vue";

const props = defineProps<{
  task: ShallowRef<Tasks | undefined>;
  list: ShallowRef<Keys | undefined>;
  target: HTMLElement;
  action: (id: Action) => void;
}>();
const job = computed(() => props.task.value);
const data = computed(() => props.list.value);
</script>

<template>
  <template v-if="job">
    <div
      id="rv-analysis-status"
      role="status"
      aria-live="polite"
      :aria-busy="job.busy"
      :data-state="job.state"
    >
      {{ job.text }}
    </div>
    <UiButton
      id="rv-analyze"
      :hidden="job.busy"
      :disabled="job.disabled || job.busy"
      :title="job.title"
      :aria-label="job.title"
      @click="action('rv-analyze')"
    >
      <Icon name="refresh" /><span>{{ job.redo }}</span>
    </UiButton>
    <div id="rv-analysis-source">{{ job.source }}</div>
    <div id="rv-job-buttons" class="job-buttons" :hidden="!job.running">
      <UiButton id="rv-pause" :disabled="job.disabled" @click="action('rv-pause')">
        {{ job.pause }}
      </UiButton>
      <UiButton id="rv-only" :disabled="job.disabled" @click="action('rv-only')">
        {{ job.only }}
      </UiButton>
    </div>
  </template>
  <Teleport :to="target">
    <template v-if="data">
      <div class="key-heading">
        <h3>{{ data.title }}</h3>
        <span class="key-status">{{ data.status }}</span>
        <button class="text-action" id="key-all">{{ data.toggle }}</button>
      </div>
      <div class="pick-sides" role="group" :aria-label="data.select">
        <button
          v-for="s in data.sides"
          :key="s.value"
          :data-side="s.value"
          :aria-pressed="s.value === data.side"
        >
          {{ s.text }}
        </button>
      </div>
      <div v-if="data.rows.length" class="key-columns" :title="data.basis">
        <span v-for="column in data.columns" :key="column">{{ column }}</span>
      </div>
      <div class="key-list">
        <button
          v-for="r in data.rows"
          :key="r.n"
          :data-n="r.n"
          :class="{ 'next-move': r.n === data.current }"
          :title="r.title"
          :aria-label="r.label"
        >
          <span>{{ r.text }}</span
          ><span v-if="r.delta" class="key-delta" :data-sign="r.sign">{{ r.delta }}</span> <b>{{ r.loss }}</b
          ><span class="try-label">{{ data.retry }}</span>
        </button>
        <p v-if="!data.rows.length">{{ data.empty }}</p>
      </div>
    </template>
  </Teleport>
</template>
