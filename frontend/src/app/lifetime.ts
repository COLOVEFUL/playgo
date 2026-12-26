/** 一个浏览器文档只有一个交互期。切屏、重连、换语言都不结束它。 */
const lifetime = new AbortController();
// 提前构造取消原因，避免文档级信号通过异常堆栈持有最后一个确认窗口。
const exited = new DOMException("应用已退出", "AbortError");
export const untilExit = lifetime.signal;
export function endInteraction() {
  lifetime.abort(exited);
}

/** 仅挂载期间持有宿主相关的对象，页面卸载不能留下通向旧 DOM 树的引用。 */
export function viewSlot<T>() {
  let mounted: T | undefined;
  let events = new AbortController();
  return {
    get signal() {
      return events.signal;
    },
    attach(resources: T) {
      if (mounted) throw new Error("视图重复挂载");
      mounted = resources;
    },
    get current(): T {
      if (!mounted) throw new Error("视图未挂载");
      return mounted;
    },
    detach() {
      const previous = this.current;
      mounted = undefined;
      events.abort();
      events = new AbortController();
      return previous;
    },
  };
}
