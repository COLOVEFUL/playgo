import { matchesBuild } from "./build";
import { initLang, t } from "./i18n";
import { migratePreferences } from "./migrate-preferences";

// 校验后才加载包含命令和订阅的应用。
void matchesBuild().then(ok => {
  if (ok) {
    // 棋具、最近落子和缩放在模块加载时即读取本地偏好。
    migratePreferences();
    return import("./app/start");
  }
  initLang();
  document.getElementById("app")!.textContent = t("app.mismatch");
});
