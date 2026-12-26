<script setup lang="ts">
import { useTemplateRef } from "vue";

/** 单个原生按钮承接 id、键盘、禁用、焦点和调用方事件。按下态只需提供一次。 */
type Variant = "normal" | "primary" | "danger" | "toggle" | "choice" | "icon" | "nav";
withDefaults(defineProps<{ variant?: Variant; pressed?: boolean }>(), {
  variant: "normal",
  pressed: undefined,
});
const emit = defineEmits<{ click: [event: MouseEvent] }>();
const element = useTemplateRef<HTMLButtonElement>("element");
function activate(event: MouseEvent) {
  const button = element.value;
  if (button?.isConnected && !button.disabled) emit("click", event);
}
defineExpose({ element, focus: (options?: FocusOptions) => element.value?.focus(options) });
</script>

<template>
  <button
    ref="element"
    type="button"
    @click="activate"
    :class="{
      btn: variant === 'normal' || variant === 'primary' || variant === 'danger' || variant === 'toggle',
      primary: variant === 'primary',
      danger: variant === 'danger',
      toggle: variant === 'toggle',
      'nav-btn': variant === 'nav',
      'icon-btn': variant === 'icon',
      on: pressed === true,
    }"
    :aria-pressed="pressed"
  >
    <slot />
  </button>
</template>
