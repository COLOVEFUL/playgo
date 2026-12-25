# 弈 · PlayGo 系统架构演进提案

**2026-12-25　试用期决策稿**　|　评审范围为当前工作树　|　规划期 6–12 个月

**实施进度**　2026-12-26，M1–M15 已分批独立验收并归档，M16 跨谱复练暂缓，M17 完成界面组件化，交付记录以 [OpenSpec 验收目录](../../openspec/verification/) 为准。M2–M9 的 3 条要求和 6 个场景已并入正式规格。[实施索引](roadmap.md#实施盘点) · [归档任务](../../openspec/changes/archive/2026-12-25-modernize-playgo-architecture/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-modernize-playgo-architecture/round-7.md) · [M1 归档](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/proposal.md)

Windows 本机普通权限演练通过，干净系统或新账户的对外发行放行另列。详见[交付说明](../engineering/delivery.md)。

## 建议采用的方案

**保留浏览器、本机 Python 服务和 KataGo，重建三者之间的接口和状态管理。前端首选 Vue 3 + TypeScript 管理界面，保留 Canvas 棋盘。后端按业务模块重新组织，在单进程内明确每类状态的唯一写入者。** [同机试点](pilot.md)后已扩展至棋桌、棋谱库、引擎、对局、复盘和设置。见[界面边界](../engineering/ui.md)与[本机性能样本](../engineering/performance.md)。SQLite 仍为跨谱学习数据的设计候选。本文保留当初选型的估算和取舍。

做这次改造的理由可以从一手棋看清。在测试中，棋手打开新谱看见的落点是 **E5**，软件却沿用了旧谱 **D6** 的胜率，把本应显示的「恶手」评成「缓手」。现有 442 个 Python 测试和 24 个 Node 测试全部通过，仍遗漏了这条跨端路径。问题发生在文件版本、缓存和页面的交接处。[复现记录](evidence.md#quick-hint)使用可辨认的模拟数值，覆盖真实页面与快搜接口。

**第一笔投入为 3–5 人日。** 先交付[复盘快搜版本隔离](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/proposal.md)，无需等待换框架。随后用同一套版本规则约束推荐、变化图和练习。首个 90 天内要能证明，增加一个复盘行为不必同时改动会话保存、KataGo 管道和页面入口。

**90 天总投入预计 33–50 人日，已含首项。** 第一个月解决错估并建立协议测试，第二个月拆复盘任务和前端依赖、作出 Vue 去留决定，第三个月提取会话交接并验证升级回退。若时间不足，先保住正确性、可重复测试和可撤回发布，推迟框架迁移。

| 想决定的事 | 直接阅读 |
| --- | --- |
| 当前哪里有问题，证据有多强 | [01　架构审视与实测](evidence.md) |
| 哪个模块拥有棋局、存档、分析任务和引擎 | [02　目标系统与后端边界](system.md) |
| 如何改协议、消除循环依赖、验证组件框架 | [03　客户端与通信协议](client.md) |
| 错题复练能否在不影响实战的前提下独立落地 | [04　错题复练设计演练](practice.md) |
| 数据保护、安全、性能、自动化和 Windows 发行 | [05　运行与交付标准](operations.md) |
| 从哪个任务开始，每一步怎样验收、停止和回退 | [06　90 天分解与年度路线](roadmap.md) |
| 已完成独立验收的第一项 | [提案](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/proposal.md) · [设计](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/design.md) · [增量规格](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/specs/ai-hints/spec.md) · [任务](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/tasks.md) |

## 设计决策树

下图左侧为确认过的目标和约束，右侧为本提案建议的工程选择。选择可以根据样机结果调整。

```mermaid
flowchart LR
    Goal["个人棋友持续提升棋力"] --> Trust["对局安全、分析可信"]
    Goal --> Learn["复盘后能再练"]
    Goal --> Local["Windows 本地离线、多标签"]
    Goal --> Cost["一人配合 AI 滚动交付"]
    Trust --> A["会话单一写入者与棋谱版本"]
    Trust --> B["跨端契约与确定性回归"]
    Learn --> C["独立题面快照和练习历史"]
    Local --> D["浏览器和本机单服务"]
    Local --> E["引擎可降级、数据可备份"]
    Cost --> F["按业务拆模块，按场景迁移"]
    Cost --> G["单个侧栏验证 Vue"]
    A --> H["先隔离复盘快搜"]
    B --> H
    C --> I["用本地错题复练检验扩展性"]
    F --> I
```

- **用户与用途**　主要服务个人业余棋手。以对弈、定位关键手、独立重下和日后再练串联产品。保留研究模式，不把每次复盘强制变成答题。
- **使用边界**　Windows 为目标环境，浏览器可长期作为主入口，多个标签共享一盘活动棋。首次安装允许联网，准备完成后核心流程可断网。先满足自己和少量棋友的分发与回退。
- **投资原则**　可以大改，优先可维护性和可验证性。试用阶段允许接口、内部模块、缓存和安装结构重做。成套更新前后端，可直接去掉旧接口分支。未完局、SGF 与主动保存的练习属于用户数据，升级前须有备份与恢复路径。
- **范围限制**　没有云账号、联机对弈、移动端和公共平台的近期要求。错题复练用于检验设计，须经小规模试用再决定正式投资。此文不改变任何现行行为，后续改变既有规格时单独立项。

## 从零比较整套方案

同一目标下，先过三条硬条件。必须能在无外网时下棋和回放，能在写盘失败、重复确认和重启后保护用户数据，能在 Windows 上只回收本实例的引擎。未过实机验证的方案只能试点。

下表是架构判断，**并非框架跑分**。每列 1–5 分，5 表示更适合本项目。维护 30%、回归保障 25%、安装与离线 15%、交互与 AI 响应 10%、迁移可控性 20%。后者把工作量和回撤难度一起计入。没有实机优势证据的候选按相同响应分处理。

| 候选，均使用本机 KataGo | 维护 | 回归 | 交付 | 响应 | 迁移 | 加权 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A　模块化 Python + 原生 TS，浏览器 | 3 | 5 | 4 | 4 | 5 | 4.15 |
| B　模块化 Python + Vue 3，浏览器 | 5 | 4 | 4 | 4 | 4 | **4.30** |
| C　模块化 Python + React，浏览器 | 5 | 4 | 4 | 4 | 4 | **4.30** |
| D　在 B 上增加 WebView2、Tauri 或 Electron 宿主 | 4 | 4 | 3 | 4 | 3 | 3.65 |
| E　ASP.NET Core + Vue，浏览器 | 4 | 2 | 5 | 4 | 2 | 3.25 |
| F　Rust + Tokio + Vue，浏览器 | 4 | 2 | 4 | 4 | 1 | 2.90 |
| G　C# + WPF 原生重做棋盘和应用 | 4 | 2 | 5 | 3 | 1 | 2.95 |

### 为什么选 B，何时退回 A

1. **A 是最有竞争力的保守路线。** 它保留最充分的测试复用和最小的构建面。当前三屏共用 HTML 字符串、手动重建与生命周期钩子，词典切换、重复订阅和焦点恢复的规约要长期自建。若提取纯状态和独立视图后已经足够简单，框架收益就会缩小。
2. **B 与 C 打平。** 两者都能只接管一个 DOM 子树。[Vue 的使用方式](https://vuejs.org/guide/extras/ways-of-using-vue.html)和 [React 的渐进接入](https://react.dev/learn/add-react-to-an-existing-project)均支持这种路径。首选 Vue，因现有页面已大量使用 HTML 模板，可把模板、样式和事件按现有视觉区块迁入单文件组件。棋盘和业务状态仍是纯 TS 接口。React 的 [useSyncExternalStore](https://react.dev/reference/react/useSyncExternalStore) 也适合外部状态源，若后续团队已有 React 经验可重新评估。一次只试一个。
3. **结论对维护收益很敏感。** 若 B 的维护分只有 4 分，综合分降至 4.00，A 胜出。必须通过[同功能侧栏试验](client.md#pilot)，否则移除试点依赖并保留提取出的状态模块。不能把已经投入的试点成本当作继续迁移的理由。
4. **E 与 F 的收益集中在部署和系统控制。** 后端 18 个测试模块都直接依赖 Python 包。换语种必须重新验证棋规、计时、SGF、恢复与管道。KataGo 在独立进程运算，换服务语言本身没有缩短搜索的证据。[.NET 自包含发布](https://learn.microsoft.com/en-us/dotnet/core/deploying/)能减少运行时前置条件，仍需验证[双管道读取](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.redirectstandardoutput)。Rust 需显式设计[子进程回收](https://docs.rs/tokio/latest/tokio/process/struct.Command.html#method.kill_on_drop)。若发布故障持续集中在 Python 环境，先试同语言自包含发行，再用同一测试协议验证替代服务。
5. **G 换来完整的 Windows 窗口控制。** 代价是同时替换 Canvas 绘制、命中、缩放、双语布局及浏览器测试，还要另做多窗口同步。当前没有必须依赖系统级绘制或无端口运行的需求。

### 桌面形态单独决策

| 方案 | 可以得到的能力 | 新增责任及何时投入 |
| --- | --- | --- |
| 默认浏览器 + 本机 URL | 现有多标签、同源三种通信、棋盘绘制全部复用 | 处理端口占用、启动和服务退出。关标签与停服务保持分离 |
| WPF + WebView2 | 原生窗口、托盘、系统文件操作，仍可访问同一服务 | 核实[WebView2 Runtime 分发](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution)、用户数据目录、末窗关闭。Windows 独立窗口成为刚需时先试此路 |
| Tauri 2 | 可分发[外部进程](https://v2.tauri.app/develop/sidecar/)，适合有跨平台宿主计划时 | 另管 Rust 构建、平台产物、WebView2 与权限。已有 Python 宿主需要明确定义谁停止谁 |
| Electron | [主进程控制窗口和应用生命周期](https://www.electronjs.org/docs/latest/tutorial/process-model)，界面运行时可随包固定 | 增加 Chromium 与 Node 的更新责任。只有系统浏览器差异造成可复现阻断，且包体、启动和内存实测合格时才进入候选 |

三种宿主都可先访问同一个回环 URL。改为直接打开本地 HTML 会影响相对路径、WebSocket、请求来源、浏览器存储及退出校验。若试点，宿主仅管理自己拉起的服务，Python 独占 KataGo。复用已有服务的窗口关闭时不得终止它。

### 架构原则的出处和适用范围

采用[模块化单体的演进思路](https://martinfowler.com/bliki/MonolithFirst.html)，结合 PlayGo 的单局单写入者约束，维持进程内调用。参考[逐步替换实现](https://martinfowler.com/bliki/BranchByAbstraction.html)，在高风险边界先建立可替换接口。保留短期对照实现是为测量和撤回，试用期不长期维护两套客户端、两份业务协议或两条写入路径。
