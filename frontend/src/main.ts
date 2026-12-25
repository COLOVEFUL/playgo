import { matchesBuild } from "./build";
import { initLang, t } from "./i18n";

// 校验后才加载包含命令和订阅的应用。
void matchesBuild().then(ok => {
  if (ok) return import("./app/start");
  initLang();
  document.getElementById("app")!.textContent = t("app.mismatch");
});
