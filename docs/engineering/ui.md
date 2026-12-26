# 界面边界与生命周期

[组件和样式约定](components.md)

[架构盘点](../architecture/roadmap.md) · [通信与调度](ai-analysis.md) · [对局交接](game-state.md) · [打包和验收](delivery.md)

自 M17 起使用 Vue 3 单文件组件渲染可操作页面、分析列表、对局时钟和对话框。TypeScript 控制器处理请求、会话与棋盘交互，组件和组合式函数管理控件、展示值和局部监听。直接操作 DOM 主要用于焦点、尺寸、Canvas、原生 dialog、选区和高频交互。棋盘由 `GoBoard` 持有。棋局权威状态和落子合法性仍在本机服务。

## 应用所有权

每个文档在 `app/start.ts` 只创建一次 Vue 应用。`Shell.vue` 在交互工作区和退出提示之间切换，`Workspace.vue` 组合棋桌、对局和复盘。退出时整棵工作区卸载，释放模板缓存与控制器内的宿主引用，普通切屏保留三屏。换语言通过代数更新子组件，旧组件移除前释放画布、推荐面板、侧栏和观察器，挂载后按最新数据恢复。页面逻辑不单独创建应用。`useViewActions` 让已卸载组件持有的动作失效，避免它们继续调用长寿命控制器。

需要同步测量或立即聚焦的原生对话框、复盘侧栏和练习内容通过 `ui/mount.ts` 渲染，宿主移除前成对调用 `renderView(null, 宿主)`，先卸载嵌套内容。附加原生监听用 `viewEvents(宿主)`，重绘或卸载即取消。服务确认退出时使导航失效，结束文档交互期并清理订阅、弹窗和页面，应用根只显示并聚焦退出提示。普通断线和取消退出保留交互期。

## 页面组合式函数

- `features/desk/useNewGame.ts` 管理开局草稿、预设、可选等级和单次提交。`NewGame.vue` 根据路数重绘预览，提交前冻结参数，窗口卸载令原调用失效。`menu.ts` 核对版本并在成功后保存可重复使用的配置。
- `features/play/usePlayTrend.ts` 将已接纳的趋势快照换算成双方胜率、来源、当前手与悬停值。历史接纳和分支裁剪由对局控制器负责，时钟单独更新。
- `features/review/useReviewNavigation.ts` 管理滑杆、键盘、跳转、曲线点击和尺寸观察。读取详情时保持最后已接纳位置，禁用定位。组件卸载前解绑按键和观察器，换语言不触发额外游标写入。

## 模板和浏览器交互

`app/ports.ts` 的导航状态先于异步渲染更新。业务层用 `isScreen` 检查当前屏幕，`Workspace.vue` 根据该状态和入口可用性绘制顶栏。`ScaleControl.vue` 复用于顶栏、重下和双盘，档位在窗口内共用，各实例凭自身标识控制展开和焦点。`board-scale.ts` 仅需将布局比例写到根样式。

`RecordImport.vue` 复用原始文件选择和读入状态。`record-import.ts` 用每次请求的身份及所属选择器判断当前回复。重复点击所在导航和同页轮询保持锁定，翻页、切屏或卸载令原入口失效，退出程序中止等待。保存告警和通知使用浅层状态。`ExitConfirmation.vue` 投影会话版本对应的忙碌、失败和重试资格，控制器只向原生对话框请求关闭或显示。顶栏和暂存卡共用恢复中的标记。暂离按会话版本记录请求，试下恢复按对局标识记录，两者跨语言重挂后保持，结束时解除。对局与复盘操作还需核对前台屏幕，`ScoreActions.vue` 按确认时的版本挂载，退出点目或版本变化就撤销该轮动作。

对局和复盘按钮将可用性、按下状态、文字和点击行为绑定在各自模板内。复盘快捷入口与工具栏调用相同的推荐操作。认输、终局和保存保护由当前版本决定是否允许提交，组件卸载后旧事件失效。保留必要的 Canvas 绘制、文件选择、原生模态、聚焦、滚动和尺寸测量。

### 原生操作盘点

以 `c71a367` 为本轮改造前基线，统计 `app/start.ts`、`screens/{menu,play,review}.ts`、`board-scale.ts`、`record-import.ts`、`exit.ts`、`session.ts` 和 `ui/dialog.ts` 九份文件。到 `bind-controls-declaratively`，节点查询由 158 处降到 31 处，手写属性、类名变更和监听注册由 208 处降到 26 处。后续新增的组件和组合式函数不在这组统计内。此数据描述原控制器的维护范围，无法推算运行速度。

- 查询计 `getElementById`、`querySelector` 和 `querySelectorAll` 的调用点。
- 第二组计 `textContent`、`hidden`、`disabled`、`title`、`className`、`on…`、`style.*` 和 `dataset.*` 赋值，以及 `classList.add/remove/toggle`、`setAttribute`、`removeAttribute`、`addEventListener` 调用点。包括窗口监听和信号注册。
- `frontend/tests/boundaries.test.mjs` 对常用控件的文字、选中状态和模拟点击设回归检查。

## 修改入口

| 使用者看到的区域 | 模板与数据 | 动作和释放 |
| --- | --- | --- |
| 导航和退出后提示 | `app/Shell.vue`、`app/Workspace.vue`、`app/Exited.vue` | `main.ts` 核对构建后加载 `app/start.ts`。工作区管理导航与语言按钮，应用入口只订阅一次语言及 WS |
| 棋桌、正式棋和试下 | `features/desk/Desk.vue`，活动棋和两个试下摘要保持独立。用 Teleport 移动继续入口 | `screens/menu.ts` 通过浅层快照显示，使用 `session.ts` 的保护命令。真实棋钟不随返回棋桌暂停 |
| 最近、棋谱库和导入 | `features/desk/Records.vue`，分页与最近记录共享行数据，按规范文件名保留节点 | 更新只替换结果快照。排序使当前按钮失焦且焦点退回 body 时，仅恢复仍在文档中的同一节点。离开时取消轮询和未完成的列表读取。导入已经写盘的结果保留，切屏、切语言或新选谱后旧回调不能跳转或报错。仅确认程序退出时终止等待导入响应 |
| 引擎、下载和本机诊断 | `EnginePanel.vue`、`Download.vue`、`ui/Diagnostics.vue` | 按组件 ID 分发进度，实际引擎与用户偏好各自显示。诊断控制器 `ui/useDiagnostics.ts` 卸载时取消读取、定时器和语言订阅，服务端采集按用户选择的期限到期。下载任务允许离屏继续，过期响应不能关闭新开的设置窗口 |
| 对局 | `features/play/PlayView.vue`、`PlayerCard.vue`、`Resign.vue`、`Result.vue` | `screens/play.ts` 控制棋盘和命令。时钟快照与整局展示分开，逐秒走时不重建着手表。点目和认输使用发起时看到的版本 |
| 复盘 | `features/review/ReviewView.vue`、`SidebarPanel.vue` | `screens/review.ts` 保留游标、整谱任务和当前订阅。`features/review/state.ts` 在显示前检查版本、任务、序号及连续前缀。离开复盘时撤销未接纳的详情、列表和快照读取，作废迟到的回复。服务端已启动的整谱任务继续，重返时核对任务与前缀。切换语言只重放已接纳结果。滑杆聚焦时只依赖原生步进和 input 事件，页面快捷键不重复处理方向键 |
| 推荐和变化图 | `ui/HintList.vue`、`HintGrade.vue`、`HintRate.vue`、`VariationBar.vue` | `hint-panel.ts` 计算展示值、管理冻结预览、标记和键盘。候选固定字母，标签快照不存棋盘实例。离开预览释放请求 |
| 单谱关键手练习 | `features/practice/` 的题面、比较、推演和双盘 | `practice.ts` 和 `practice-lines.ts` 保留冻结答案、局面重放和取消，关闭时释放画布和观察器。沿用单谱练习，不增设跨谱题库或历史 |
| 设置与确认 | `NewGame.vue`、`KitOptions.vue`、`ScaleControl.vue`、`SessionGuard.vue`、`ExitConfirmation.vue` | `ui/dialog.ts` 负责覆盖层的挂载、焦点限制和恢复。原生保护窗二次确认仍限制连点。过期决定不能改用新版本 |

## 更新约定

- 由页面控制器接收 HTTP 或 WS，先做结构和语义核验，再替换浅层显示状态。避免 Vue 深层代理棋盘、引擎报告和 AbortController。组件通过传入的动作调用控制器，公共导航走 `app/ports.ts`，类型引用标注 `import type`。
- 导航及窗口归属与服务端会话版本分开。`app/ports.ts` 的 `viewOwner()` 在提交前记录导航状态。新的页面、开局窗口或重挂载使旧跳转失效，即使用户绕回同一页面也不能替换新选择。已经提交的写操作仍由服务完成。只读请求由所属页面释放。
- 每屏的组件根与棋盘各有生命周期。普通导航保留已挂载页面，关闭不再需要的订阅、轮询与预览。语言切换先释放旧画布、面板和三屏组件，再以控制器状态重新装配。切换语言或导航不应重发已经在执行的走棋命令。
- 棋手、路径、结果、错误和译文均使用文本插值。`ui/Emphasis.vue` 只处理词典中的星号强调和换行。图标通过 `Icon.vue` 与静态路径绘制。测试禁止运行期拼接 HTML、直接插入 HTML 字符串、入口反引与运行时循环。
- 复盘分析渲染不能根据未接纳的消息提前更新。实际引擎变化会使旧报告失效。具体校验见[本机协议检查](ai-analysis.md#本机协议检查)。

## 验收与回退

根目录运行 `python tools/check.py`。`frontend/tests/recovery_browser.py` 使用临时源码、空引擎和独立目录，刻意制造存盘失败和引擎不可用。浏览器场景还覆盖了保护窗收到退出通知、迟到接管、退出后旧节点点击与回收、滑杆双语单步、延迟导入后重选、开局请求与下载过期、诊断读取取消。列表用例把已聚焦记录从第二行调至第一行，核对真实 DOM 身份与焦点。另以六次语言切换和棋桌往返检查棋盘与推荐面板唯一性，单击后抓取真实 HTTP 命令数。原有多标签保护、读秒、恢复、窄屏、棋盘缩放、曲线、练习、试下和退出沿用相同选择器。以命令退出码、场景断言和浏览器脚本异常汇总判断结果。

带 CPU 资源运行 `python tools/rehearse.py`。需要交互延迟抽测时按[性能说明](performance.md)运行 `--samples 3 --rounds 1`，这不替代 M15 的两轮正式采样。单机脚本只使用临时发行包和临时数据根。

保留 `tools/pilot.py` 的原生右栏作为试验对照。对照仅替换复盘任务与关键手列表，M17 两侧的其他区域均为 Vue。历史 [M7 试点](../architecture/pilot.md)测的是首次引入框架的成本，不能拿本次两组差值解释整站迁移。回退使用整个已验证版本，保留相同数据根，启动前正常退出当前服务。

### 2026-12-26 迁移对照

候选版用 `tools/pilot.py --full` 做完整对照。后续加固了导入、下载与开局读取的导航保护，以及滑杆键盘和诊断销毁时的处理。下表使用最终复测的 `tools/pilot.py` 实测，完整浏览器回归在生产实现上另跑。

初次完整对照时，两种复盘右栏的独立临时构建均完成 46 项前端测试和当时的 33 个浏览器场景。Chromium 156.0.8078.4，每组 50 次重新挂载、50 次更新，另测 390、768、1366、1920 像素宽度和 125% 缩放。原生对照仅在工具目录，按 DOM 节点写文本。[计时样本](samples/sidebar.json)保留毫秒值与文件尺寸。

| 同一套 M17 界面 | 入口 JS gzip 字节 | 后续 JS gzip 字节 | 右栏更新 P95 毫秒 | 焦点丢失 |
| --- | ---: | ---: | ---: | ---: |
| 工具中的原生右栏 | 19,647 | 80,942 | 1.4 | 0 |
| 产品 Vue 右栏 | 19,643 | 80,830 | 0.5 | 0 |

本机对照只检验重复动作、焦点和单区更新。单次极值和不同机器表现另看原始样本。M17 归档时有 30 个 Vue 组件。对比 M15 提交 `062bc8e`，前端源码中直接写入 `innerHTML`、`outerHTML`、调用 `insertAdjacentHTML` 及 `v-html` 的位置合计从 33 处降至 0 处。该项检查见 `frontend/tests/boundaries.test.mjs`，只约束生产目录。
