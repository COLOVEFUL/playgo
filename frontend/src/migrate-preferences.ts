// 只在同源新版启动时各迁移一次。保留旧键供回退，还原缩放或清空游标后不再读回。
function migrate(area: "localStorage" | "sessionStorage", keys: string[]): void {
  try {
    const storage = window[area];
    if (storage.getItem("ifgo.migrated")) return;
    for (const key of keys) {
      const source = storage.getItem("playgo." + key);
      const target = "ifgo." + key;
      if (source !== null && storage.getItem(target) === null) storage.setItem(target, source);
    }
    storage.setItem("ifgo.migrated", "1");
  } catch {
    // 两种存储可能被分别禁用。部分写入可在下次启动时继续，已有选择优先。
  }
}

export function migratePreferences(): void {
  migrate("localStorage", ["lang", "kit", "boardScale", "start.ai", "start.pvp", "recent", "replies"]);
  migrate("sessionStorage", ["review"]);
}
