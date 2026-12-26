import { onScopeDispose } from "vue";

/** 事件可能已入队。组件卸载后撤销它向长寿命控制器派发动作的权限。 */
export function useViewActions<T extends object>(actions: T, active: () => boolean = () => true): T {
  let live = true;
  onScopeDispose(() => {
    live = false;
  });
  const local = { ...actions };
  for (const name of Object.keys(actions) as (keyof T)[]) {
    const run = actions[name];
    if (typeof run === "function") {
      local[name] = ((...args: unknown[]) => {
        if (live && active()) return run(...args);
      }) as T[keyof T];
    }
  }
  return local;
}
