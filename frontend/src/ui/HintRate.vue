<script setup lang="ts">
import type { HintLabels } from "../hint-panel";
defineProps<{ label?: HintLabels[string] }>();
</script>

<template>
  <span class="hint-rate">{{ label?.rate }}</span
  ><span class="hint-delta" :data-sign="label?.sign">{{ label?.delta }}</span>
</template>
