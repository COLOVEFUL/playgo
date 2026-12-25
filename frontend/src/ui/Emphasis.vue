<script setup lang="ts">
import { computed } from "vue";
// 双语词典仅需换行和强调。任何其他字符仍由 Vue 作为普通文本输出。
const props = defineProps<{ text: string }>();
const parts = computed(() => props.text.split(/(\*\*[^*\n]+\*\*|\n)/g));
</script>

<template>
  <template v-for="(part, i) in parts" :key="i">
    <br v-if="part === '\n'" />
    <b v-else-if="part.startsWith('**')">{{ part.slice(2, -2) }}</b>
    <template v-else>{{ part }}</template>
  </template>
</template>
