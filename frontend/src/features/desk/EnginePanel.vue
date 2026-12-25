<script setup lang="ts">
import { computed, ref } from "vue";
import { t, type MsgKey } from "../../i18n";
import Icon from "../../ui/Icon.vue";
import { modelLabel } from "../../model-label";
import Diagnostics from "../../ui/Diagnostics.vue";
import type { MenuState, EnginePackageInfo } from "../../types";
import type { DeskModel, DeskActions } from "../../screens/menu";
import Download from "./Download.vue";

const props = defineProps<{ model: DeskModel; st: MenuState; actions: DeskActions }>();
const status = computed(() => props.st.engine);
const diagnostics = ref(false);
const busy = computed(
  () => props.st.downloading || !!status.value.starting || !!props.model.switching || props.model.installing,
);
const fallback = computed(() =>
  status.value.packages.find((p) => p.active && p.id !== status.value.selected),
);
const expanded = computed(
  () =>
    props.model.expanded ??
    (!!fallback.value || (!status.value.available && !status.value.starting) || props.st.downloading),
);
const title = (id: EnginePackageInfo["id"]) => t(("pkg." + id + "_title") as MsgKey);
const description = (id: EnginePackageInfo["id"]) => t(("pkg." + id + "_desc") as MsgKey);
const line = computed(() => {
  const eng = status.value.engine;
  if (eng)
    return t("menu.engine_ready", {
      version: eng.version ? " " + eng.version : "",
      backend: t(("engine." + eng.backend) as MsgKey),
      model: modelLabel(eng.model).replace(/^KataGo /, ""),
    });
  return status.value.starting
    ? t("menu.engine_starting", { pkg: title(status.value.selected) })
    : t("menu.engine_not_ready");
});
</script>
<template>
  <div class="sec">
    <div class="eng-line">
      <span style="font-size: 12.5px" :class="{ 'engine-warning': !status.engine && !status.starting }">{{
        line
      }}</span>
      <span v-if="fallback" class="engine-warning">{{
        t("menu.engine_fallback", { sel: title(status.selected), cur: title(fallback.id) })
      }}</span>
      <div style="flex: 1"></div>
      <button
        class="btn"
        id="btn-recheck"
        style="padding: 7px 16px; font-size: 12px"
        @click="actions.recheck"
      >
        {{ t("menu.refresh") }}
      </button>
      <button class="btn" id="engine-toggle" :aria-expanded="expanded" @click="actions.expand(!expanded)">
        {{ t("menu.manage") }}<Icon name="more" />
      </button>
    </div>
    <div id="engine-options" :hidden="!expanded">
      <button class="btn" id="btn-diagnostics" @click="diagnostics = true">{{ t("diag.title") }}</button>
      <div class="pkg-cards">
        <div
          v-for="p in status.packages"
          :key="p.id"
          class="pkg-card"
          :class="{ active: p.active }"
          :data-pkg="p.id"
        >
          <div class="pkg-head">
            <b>{{ title(p.id) }}</b>
            <span v-if="p.active" class="chip">{{ t("pkg.active") }}</span>
            <button
              v-else-if="p.installed"
              class="btn"
              :data-switch="p.id"
              :disabled="busy"
              @click="actions.select(p.id)"
            >
              {{ t(model.switching === p.id ? "pkg.switching" : "pkg.switch") }}
            </button>
            <button v-else class="btn primary" :data-dl="p.id" :disabled="busy" @click="actions.install(p)">
              {{ t("pkg.download", { n: p.size_mb }) }}
            </button>
          </div>
          <p class="pkg-desc">{{ description(p.id) }}</p>
          <p v-if="p.model.startsWith('lionffen_')" class="pkg-desc">{{ t("pkg.cpu_upgrade") }}</p>
          <button
            v-if="p.installed && p.missing.length"
            class="btn primary"
            :data-dl="p.id"
            :disabled="busy"
            @click="actions.install(p)"
          >
            {{ t("pkg.upgrade", { n: p.size_mb }) }}
          </button>
          <Download
            v-for="item in p.missing"
            :key="item.id"
            :item="item"
            :progress="model.progress[item.id]"
          />
        </div>
      </div>
      <div class="pkg-card human-card">
        <div class="pkg-head">
          <b>{{ t("diff.human_title") }}</b>
          <span v-if="status.human_sl.installed" class="chip">{{ t("diff.installed") }}</span>
          <button v-else class="btn primary" id="btn-human-download" :disabled="busy" @click="actions.human">
            {{ t("pkg.download", { n: status.human_sl.size_mb }) }}
          </button>
        </div>
        <p class="pkg-desc">{{ t("diff.human_intro") }}</p>
        <Download
          v-if="!status.human_sl.installed"
          :item="{ id: 'human-model', size_mb: status.human_sl.size_mb }"
          :progress="model.progress['human-model']"
        />
      </div>
    </div>
    <Diagnostics v-if="diagnostics" @close="diagnostics = false" />
  </div>
</template>
