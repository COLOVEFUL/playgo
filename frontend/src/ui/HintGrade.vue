<script setup lang="ts">
import type { HintLabels } from "../hint-panel";
defineProps<{ label?: HintLabels[string] }>();
</script>

<template>
  <span class="hint-coordinate">{{ label?.coordinate }}</span
  ><span class="hint-grade"
    >{{ label?.gradeLabel }}<small v-if="label?.loss">{{ label.loss }}</small></span
  >
</template>
