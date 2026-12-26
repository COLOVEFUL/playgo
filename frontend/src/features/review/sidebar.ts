import { renderView } from "../../ui/mount";
import { h, shallowRef } from "vue";
import type { Sidebar, Action, Keys, Tasks } from "./sidebar-view";
import SidebarPanel from "./SidebarPanel.vue";

export function mountSidebar(root: HTMLElement, keys: HTMLElement, action: (id: Action) => void): Sidebar {
  const task = shallowRef<Tasks>();
  const list = shallowRef<Keys>();
  renderView(h(SidebarPanel, { task, list, target: keys, action }), root);
  return {
    task(data) {
      task.value = data;
    },
    keys(data) {
      list.value = data;
    },
    dispose() {
      renderView(null, root);
    },
  };
}
