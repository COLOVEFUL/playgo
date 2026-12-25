# 03　客户端与通信协议

本页保留选型时的方案与触发条件。M10–M15、M17 实施后的约束见[运行中的协议与调度](../engineering/ai-analysis.md)和[界面边界](../engineering/ui.md)。


> 本文保留原始设计和当时的基线。M2–M9 当前实现见[路线图](roadmap.md#实施盘点)、[右栏实测](pilot.md)及[交付指南](../engineering/delivery.md)。

[总提案](README.md) · [后端边界](system.md) · [练习样例](practice.md) · [路线图](roadmap.md)

要让一次改动停在它所属的功能里，先明确哪些信息在切页后仍有效、哪些请求应取消、哪些结果必须冻结。渲染框架只承担最后一部分工作。

## 一、保留三种通信，各自处理一种寿命

| 通道 | 用途 | 可靠性与失败方式 |
| --- | --- | --- |
| HTTP 请求与响应 | 命令、快照、列表、导入和单次快搜 | 修改棋局的命令统一携带界面确认时的 revision。超时后先读状态核对，不自动重放落子、认输或替换。导入继续为有上限的原始字节 |
| WebSocket | 状态、走时、下载和共享整谱任务 | 首连与重连发权威快照。按实体、版本和事件序号合并。断线不得触发重复作业。确认退出后停止重连 |
| HTTP NDJSON | 当前页面的渐进推荐、变化图、练习线 | 每行有完整类型。中断只取消相应订阅。区分首报前 HTTP 错误、已开流的错误帧、正常结束与无最终帧断线 |

不把高频推荐广播给所有窗口。整谱分析可以离页继续，推荐和推演受当前页面订阅控制。单个应用可用这些语义完成当前需求，无需再维护消息代理和第二套 RPC。

### 第一个可执行的契约样例

[现有类型偏差](evidence.md)表明，同一复盘任务的 HTTP 控制响应和 WS 通知需要不同类型。首轮引入三组模型，覆盖 `SessionView`、`ReviewControlReply` 和 `ReviewQuickHint`。下列为**后续目标**，不扩大[首项快搜范围](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/proposal.md)。

```ts
type ReviewControlReply =
  | { kind: "idle"; status: "paused" | "done" }
  | { kind: "job"; job: ReviewSnapshot }

type ReviewSnapshot = {
  job_id: string
  file: string
  record_version: string
  status: "queued" | "running" | "paused" | "done" | "error"
  progress: number
  total: number
  seq: number
}

type ReviewEvent =
  | { type: "review_status"; job: ReviewSnapshot }
  | { type: "review_progress"; job: ReviewSnapshot; position: ReviewPosition }
  | { type: "review_done"; job: ReviewSnapshot }
  | { type: "review_error"; job: ReviewSnapshot; error: ErrPayload }
```

`progress` 是已完成局面数，取值 0 到 N+1。显示“已分析多少手”时才取 `max(0, progress - 1)`。示例只列最小字段。真实快照另带估时、实际模型、后端、预算及可选完整前缀，缺失需显式建模。空闲控制结果不制造不存在的任务 ID。重算同一谱同一版本产生新任务 ID，旧任务的完成事件不能覆盖它。

### 产生、验证和发布契约

1. **一份权威定义。** Python 侧按用途定义 Pydantic 输入、输出和事件联合。领域对象不直接序列化。响应先用真实样本验证再接 [FastAPI response model](https://fastapi.tiangolo.com/tutorial/response-model/)，避免无意滤掉字段。选择一个小接口开始，校验成功、冲突、缺失、参数无效与服务失败。
2. **把实际协议写出来。** HTTP 用 OpenAPI，双响应练习路由[显式声明两种媒体类型](https://fastapi.tiangolo.com/advanced/additional-responses/)。WS 与逐行消息另用 [Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/) 导出序列化模型。说明每个流的结束、错误、空值、顺序及取消规则。单靠 OpenAPI 无法表达完整会话时序。
3. **可重复生成。** 在临时路径创建不启动引擎的应用，导出稳定排序的 `contracts/openapi.json` 与事件模式。拟用 [openapi-typescript](https://openapi-ts.dev/introduction) 生成 HTTP 类型，WS 与流帧模型可通过构建时的组件集合一起导出。产物进入 `frontend/src/generated/`，提交生成结果并在 CI 重跑后比对差异。禁止手改生成物。传输模式定义留在后端，TS 另写显示模型。
4. **真实样本比对。** 用隔离 ASGI 请求、WS 事件及流帧生成去除时间和随机 ID 的样例，固定跨端测试。分别验证 `null`、字段缺失、0、空数组、非有限估计、棋色、版本及错序。生成的静态类型不提供运行时保护，高风险入口仍需解析校验。`detail` 中的业务错误沿用 `{code,args}`，422 参数数组另处理。
5. **试用期一次切换。** 前后端用同一构建标识和协议版本。发现不匹配时禁用风险操作，引导保存、更新和重开。不因旧接口曾可调用就保留无版本写入。已有旧服务保护用例须随相关规格一同调整，不能在此次提案中提前移除。

### 顺序、断线与恢复

- 服务启动分配 `instance_id`，单局 revision 只判等。另加单调 `state_seq`，同版本的时钟也有顺序。收到新实例握手先清旧订阅和临时分析，重取状态。HTTP 晚到只在同实例且序号更新时应用，不覆盖 WS 首手。
- 按 `file + record_version + job_id` 和任务内序号接纳整谱更新。缺口出现时标记正在同步，调用只读作业快照接口补齐。只有连续前缀能进入曲线和选题。终态重读经过校验的结果，缺帧不能默认“完成”。
- 复盘在加载、导航、预览和答题各有轻量请求序号，切换时中止旧订阅。冻结题面与预览只允许补足允许的缺项。即使网络层没能中止，过期成功和失败都不得回写。语言切换只改变投影，沿用现有已接纳的报告。
- [MDN 对 WebSocket 的说明](https://developer.mozilla.org/en-US/docs/Web/API/WebSocket)指出浏览器接口缺少自动背压。测试慢页、后台页和正常页并存，验证服务端有界队列、页面合并和断线补快照共同工作。

## 二、把页面、状态、棋盘分开

```text
frontend/src/
  main.ts                  # 仅创建实例并装配
  app/                     # 路由、应用寿命、通知与语言
  transport/               # HTTP、WS、NDJSON、错误与取消
  generated/               # 传输类型
  domain/                  # 坐标、重放、评级、局面身份、选题
  board/                   # 画布、输入命中、棋具与缩放
  features/
    desk/  library/  play/  review/  practice/  engine/
  ui/                      # 对话框、焦点、工具栏、通用样式
  locales/                 # zh / en
```

功能目录按需包含 `state.ts`、`actions.ts`、`selectors.ts` 与视图。纯函数通过事件返回下一状态，I/O 由动作处理器执行。页面只消费派生值和意图接口。允许 `app → features → domain/board/ui/transport`，禁止任何模块导入 `main.ts`、业务之间直接操纵对方 DOM、棋盘自行提交网络命令。共享状态模块持有快照，跨功能导航由 app 注入回调。

| 状态所有者 | 何时创建及销毁 | 不能做的事 |
| --- | --- | --- |
| 应用会话 | 打开网页后常驻，确认服务退出后停止。持有会话、时钟、引擎、连接状态 | 离开对弈页不能停止后台状态接收，返回菜单不能暂停 AI |
| 棋桌与棋谱库 | 分页、扫描进度、最近记录与焦点由各自视图管理 | 无变化的轮询不能重建按钮、丢焦点或覆盖恢复入口 |
| 复盘控制器 | 打开详情建立版本，游标更新只改前缀。切谱释放请求并保存版本化游标 | 后台对局广播不能切换复盘。缺失分析不能补零或连线 |
| 预览与练习 | 冻结报告或题面，退出、换题、重试各有明确生命周期 | 不修改原谱、活动棋、计时、整谱曲线。提交练习不能调用接管 |
| 棋盘视图 | 挂载一次，输入不可变画面快照，组件卸载释放全部资源 | 不持有引擎、计时或棋局写权限。落点逻辑只发出交叉点意图 |
| 偏好与语言 | 可用时保存在当前浏览器来源，失败时退回本页内存 | 不将本地化文字保存在领域状态中，切语言须恢复键盘焦点与用户进度 |

**先拆反向依赖。** 将 `coordName/fmtClock/beforeLastStone` 移入纯模块，将 `toast/showDialog/closeDialog/escapeHtml` 移入 ui。把 `showScreen/refreshNav/setEngineStatus` 从导入的全局函数改为构造时传入的导航和状态接口。再拆 `session.ts ↔ play.ts` 一类双向关系，最终以完整运行时导入图检测，不能只 grep 入口。使用现有 TypeScript AST 在测试中忽略纯类型导入，跨层循环数目标为 0。

**棋盘渲染。** 将盘面键与叠加层键分开。切谱、开局或游标变化才重放。推荐更新只刷新估值与标记。先保留完整重放作为对照实现，若长谱仍慢，再按固定间隔保存棋盘快照，从最近快照重放。每帧只提交一次画面，保持提子、最近手、死子、实战、变例与候选的原有优先级。棋盘变量在组件外，避免深度监听每个交叉点。现有 `dispose()` 会取消动画和观察器，`bindInput` 的匿名监听器还须随同一画布释放。以反复挂载后一次点击只触发一次意图验收。

<a id="pilot"></a>
## 三、Vue 试点，限 4–6 人日

**试点选复盘右栏的任务状态和关键手列表。** 既有进度更新、条件展示、双语和键盘焦点，也能与 Canvas、计时及接管隔离。原生实现和 Vue 实现复用同一个只读视图模型及动作接口，分别挂到互斥的根节点。试点只建一个，保留同一批数据回放的对照构建。

1. 先完成纯 TS 状态模块，得到 A 组。B 组用 Vue 3 单文件组件、`<script setup lang="ts">`、[vue-tsc](https://vuejs.org/guide/scaling-up/tooling.html) 和 [shallowRef](https://vuejs.org/guide/extras/reactivity-in-depth.html) 消费快照。暂不引入 Pinia、第二套路由或组件库。副作用在[卸载钩子](https://vuejs.org/api/composition-api-lifecycle.html#onunmounted)清理。依赖打入本机产物，无外网 CDN。
2. 两组做相同变更练习。例如增加“只看当前手”的等待说明与重试状态，使用相同的状态转换、双语提示和测试。控制功能和样本相同，统计实际新增依赖、改动文件、手写 DOM 同步分支及测试难度。单人第二次实现有学习效应，不把开发耗时单独当结论。
3. 在 390、768、1366、1920 像素视口验证两种语言、键盘、缩放、已完成/中断/重算、6 题清单及焦点。每组持续注入每秒 4 份报告，重复切换 50 次，检查监听器数量与重复动作。

| 放行项 | 建议门槛 |
| --- | --- |
| 正确性 | 已有浏览器场景与契约测试都通过，额外评分、重复请求与焦点丢失均为 0 |
| 维护收益 | 两项同类变更均无入口反引、无额外共享状态。至少一项减少两个以上分散的手写 DOM 同步点，另一项不增加。记录具体差异供复审 |
| 体验成本 | 同机更新至下一帧 P95 不恶化超过 10% 或 2 ms 中较宽者。单个新框架带来的生产 JS gzip 增量目标 ≤ 45 kB，独立报告首屏与按需加载体积 |
| 回退 | 任一正确性门槛失败立即停扩。成本超标或维护收益不成立时回到 A，撤出 Vue 依赖，保留纯状态、类型与棋盘适配器 |

试点通过后依次迁移复盘侧栏、棋谱库与棋桌、练习面板，最后才动计时实战。一次一个区域，切换成功后删除对应旧渲染路径。窗口变窄时仍保留四角命中、预览退出和关键操作。中文、英文、键盘与焦点是放行条件。
