<script setup lang="ts">
import Exited from "./Exited.vue";
import Workspace from "./Workspace.vue";

defineProps<{ state: { generation: number; exited: boolean } }>();
</script>

<template>
  <main v-if="state.exited" id="exit-screen" tabindex="-1"><Exited /></main>
  <Workspace v-else :generation="state.generation" />
</template>
