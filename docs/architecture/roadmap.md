# 06　首个 90 天与年度路线

[总提案](README.md) · [运行门槛](operations.md) · [第一项任务](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/tasks.md)

**交付单位是一条可独立验收的行为或一个可撤回的模块。** 以一位主要维护者配合 AI 为前提。下面的人日包含开发、回归、文档和一轮验收的维护者投入，不含等待试用者、硬件和返工的日历时间。AI 可辅助生成样例、执行测试和独立验收，不按固定倍数折算工时。

## 实施盘点

**2026-12-25**　M1 [独立复验并归档](../../openspec/verification/2026-12-25-isolate-review-quick-hints/round-2.md)。M2–M9 的 9 项任务已通过[独立验收](../../openspec/verification/2026-12-25-modernize-playgo-architecture/round-7.md)，正式规格已同步，[变更已归档](../../openspec/changes/archive/2026-12-25-modernize-playgo-architecture/tasks.md)。以下为实现索引，后文保留原计划估算。运行命令和未测试环境见[交付指南](../engineering/delivery.md)。

| 里程碑 | 交付件与核对入口 |
| --- | --- |
| M2 自动检查 | [Windows 隔离入口](../../tools/check.py)、[CI](../../.github/workflows/windows.yml)、独立 SGF 和选题样例、[导入与双语检查](../../frontend/tests/boundaries.test.mjs) |
| M3 开发工具 | [构建环境](../../tools/build_info.py) 固定 Node 24.22.1，Vite 8.4.6，Pydantic 为直接依赖 |
| M4 跨端契约 | [传输模型](../../backend/src/playgo/contracts.py)、[实录](../../contracts/examples.json)、OpenAPI、流帧模式与 [TS 生成物](../../frontend/src/generated/api.ts) |
| M5 后端复盘 | [谱源](../../backend/src/playgo/records/source.py)、[作业](../../backend/src/playgo/review/jobs.py)、[路由](../../backend/src/playgo/review/routes.py)、只读快照、终态摘要与锁回收 |
| M6 前端解耦 | [导航注入](../../frontend/src/app/ports.ts)、[连续进度接纳](../../frontend/src/features/review/state.ts)、[重放投影](../../frontend/src/domain/replay.ts)。入口反引从 9 降到 0，运行时循环为 0 |
| M7 Vue 试点 | [同机对照与决策](pilot.md)。Vue 3 仅接管复盘任务和关键手列表，原生对照仅在工具目录 |
| M8 会话生命周期 | [交接协调](../../backend/src/playgo/sessions.py)、[上下文](../../backend/src/playgo/runtime.py) 和 [双应用回归](../../backend/tests/test_factory.py) |
| M9 Windows 发行 | [构建](../../tools/package_app.py)、[校验启动](../../tools/launch.py)、[双版本演练](../../tools/rehearse.py)。普通权限本机演练，冷启动未覆盖全新操作系统和拔网环境 |

## 后续实施盘点

2026-12-26。每项独立验收通过后才同步、归档。下文第一批计划、耗时和当时的触发条件保留为历史决策记录。

| 阶段 | 范围 | 核对 |
| --- | --- | --- |
| M10 隔离分析来源 | 对局与棋谱身份、引擎绑定、取消与迟到帧 | [任务](../../openspec/changes/archive/2026-12-25-isolate-analysis-streams/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-isolate-analysis-streams/accepted.md) |
| M11 多页同步 | 独立发送队列、版本与序号、缺口补快照 | [任务](../../openspec/changes/archive/2026-12-25-synchronize-local-sessions/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-synchronize-local-sessions/accepted.md) |
| M12 数据保护 | 同源保护、单根写锁、游标、备份恢复和回退 | [任务](../../openspec/changes/archive/2026-12-25-protect-local-data/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-protect-local-data/accepted.md) |
| M13 对局命令 | 会话写入者、分组 API、跨读秒与版本冲突 | [任务](../../openspec/changes/archive/2026-12-25-centralize-game-commands/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-centralize-game-commands/accepted.md) |
| M14 本机契约 | 协议 3、生成传输类型和运行时检查 | [任务](../../openspec/changes/archive/2026-12-25-complete-local-contracts/tasks.md) · [独立验收](../../openspec/verification/2026-12-25-complete-local-contracts/accepted.md) |
| M15 引擎调度 | 两槽准入、同源共享、真实断连、[本机诊断与双轮实测](../engineering/performance.md) | [任务](../../openspec/changes/archive/2026-12-26-schedule-and-measure-analysis/tasks.md) · [独立验收](../../openspec/verification/2026-12-26-schedule-and-measure-analysis/accepted.md) |
| M16 跨谱错题 | 暂缓。保留[设计样例](practice.md)和原有单谱关键手练习 | 未启动变更 |
| M17 界面迁移 | Vue 3 单文件组件，快照与页面动作分离，Canvas 独立 | [交付说明](../engineering/ui.md) · [验收记录目录](../../openspec/verification/) |

**剩余评估**　全新 Windows 环境、GPU、慢盘和长期资源趋势需分别采样。五万谱强制扫描与热首页有明显差异，大库索引如需调整应先测各阶段开销。桌面宿主和后端换语言仍属有条件选项。

## 一、先做的九项

建议工作量合计 **33–50 人日**。以 90 个日历日约 12–13 周计，按约 60 个可用工作日做容量检查，预留 10–27 日给正常功能、小范围试用和返工。首项结束后用真实耗时校准。若实际每周只有 2 天，首季只承诺 M1–M4 及一次小包回退演练，其余顺延。

| 时段与编号 | 交付件和主要改动 | 前置 | 人日 | 放行和退路 |
| --- | --- | --- | ---: | --- |
| 1–30 天 M1（已归档） | [快搜版本隔离](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/proposal.md)。锁定两个补算入口，服务端双重校验和有界缓存 | 无 | 3–5 | 九个场景通过，E5 显示自身 42.0%。若无法确认来源，只禁用缺失补算，保留回放 |
| M2 | 建可复跑的 Windows 检查入口。固定样例、导入图、协议实录和独立临时目录。汇总现有测试 | M1 的反例 | 3–4 | 新环境一次命令可定位错误。首次只拦新增循环，已有违规逐项跟踪，保留本地独立命令 |
| M3 | 独立升级 Node 与 Vite，显式声明直接依赖。更新工具说明、锁文件、构建清单草案 | M2 | 2–4 | 验证 Vite 代理、`ssrLoadModule` 测试、静态资源和退出。失败回退工具与锁文件，不与功能变更混发 |
| M4 | HTTP 控制应答、会话快照、快搜响应、对应 WS 和逐行帧的首批模型、生成类型与双端样例 | M2，先完成 M3 可减少工具漂移 | 4–6 | 无任务暂停、部分结果、完整结果、错误、停着和 0 点独立校验。回退整个前后端版本 |
| 31–60 天 M5 | 从 `main.py` 移出 `review.jobs`、`records.source` 和复盘路由。加入任务身份与只读快照，清理作业和逐谱锁 | M4 | 5–7 | 双页同谱仅一作业，暂停/重开/整谱断点和晚到事件都可测。旧完整缓存保护通过才切换 |
| M6 | 解开 `main.ts` 反向导入，抽离复盘状态和纯展示输入。棋盘分开更新盘面和叠加层 | M2、M4 | 4–6 | 入口反引 9→0，运行时无跨层循环。棋盘与重放对照一致，必要时回退绘制优化 |
| M7 | [Vue 右栏对照试点](client.md#pilot)，同数据、同功能、互斥构建。交付测量记录与去留决定 | M3、M6 | 4–6 | 试点失败也是有效结论。撤回框架依赖，保留原生 TS 和已拆出的模块 |
| 61–90 天 M8 | 提取会话交接协调器与应用工厂，先移交切换、暂停、恢复和终局保存顺序，不并行化写入 | M2、M4 | 5–7 | 双实例隔离、双标签过期、跨读秒、AI 晚到、磁盘故障、重启后单份终局全部通过。按完整用例切回，禁止双写 |
| M9 | 小范围发行演练。暂存目录全量重建、资源白名单、版本清单、联网准备、离线使用、升级回退 | M3、M4，集成所有准备发布的项目 | 3–5 | 一台干净 Windows 普通账户完成安装到恢复。失败不覆盖可用包，保留测试数据和诊断 |

第 1 个月 12–19 人日，第 2 个月 13–19 人日，第 3 个月 8–12 人日。实施时按单人顺序工作。发布控制不必等到 M9 才启动，M1 起每个候选包都应在临时目录新构建、核对摘要并能整套撤回。M9 负责将这些步骤自动化并在新环境复验。

### 首项拆到可以直接开工

| 实施顺序 | 工时份额 | 产出及完成标准 |
| --- | ---: | --- |
| 1. 写出失败样例 | 0.5 天 | 同一路径 A→B，旧实现能重现错误，同时保留同版本两次只算一次的对照 |
| 2. 服务端 | 1–1.5 天 | 必填 `record_version`，版本和范围错误不启动分析。计算期间替换、删除、切换实例与取消不写旧缓存 |
| 3. 页面两入口 | 0.75–1 天 | URL 与接纳函数共用，旧响应丢弃，缺估值仍能回放。双语和相应文档同步 |
| 4. 集成与复验 | 0.75–2 天 | 双页、真实 HTTP、固定首报和模拟引擎复验。全套检查与独立报告，未通过先修复 |

完整工作项以 [OpenSpec tasks](../../openspec/changes/archive/2026-12-25-isolate-review-quick-hints/tasks.md) 为准。M2–M9 的实施情况见本页开头。

## 二、6–12 个月按证据推进

| 窗口 | 事项和额外工作量估计 | 触发条件 | 结束条件 |
| --- | --- | --- | --- |
| 第 4–6 月 | 补全推荐流、变化图的谱源身份，WS 独立发送和重同步，8–14 人日 | M4、M5 的任务和版本约定可用 | 同谱替换、慢页、断线重连不串结果，重算保留新任务 |
| 第 4–6 月 | 会话命令和计时的剩余入口收口，数据根、备份及恢复演练，7–12 人日 | M8、M9 完成 | 测试可注入时间和根目录，启动无隐式共享写入，旧恢复样本可验证 |
| 第 4–6 月 | [错题复练](practice.md)可用性样例 3–5 人日，试用通过后再投 8–15 人日 | 有试用棋友且支持独立题面、来源与历史 | 先拿跨日复练和解释评分的证据，符合门槛后才做持久化完整版 |
| 第 7–12 月 | 分区域迁移界面，预计 12–24 人日 | M7 通过。原生方案胜出则只做局部解耦 | 无两套长期并行渲染、无额外订阅，关键交互通过 |
| 第 7–12 月 | 大库索引或分析调度优化，按瓶颈各 4–8 人日试验 | [性能预算](operations.md)连续未达，并定位到排序、慢客户端或排队 | 指标改善，其他前台指标无明显退化，能撤回试验 |
| 需求触发再评估 | 自包含运行时、独立桌面宿主、.NET 或 Rust 对照实现 | 首次依赖准备持续阻断，或现栈性能问题可归因且局部优化失败 | 先验证一个高风险切片、真实包与回退。不得同时重写规则、宿主和界面 |

后半年事项是候选池，不能相加当作承诺。每月只推进一个高风险迁移，最多伴随一个低风险修复。没有数据证明下一个改造必要时，优先交付棋手可感知的练习改进。

## 三、变更与回归对照

实施前从对应正式规格的完整场景开始，以下关注容易跨模块丢失的行为。每条行为变化另写增量规格，纯组织调整以行为不变的回归证据验收。

| 涉及规格 | 关键场景 | 首批改造 | 主要证据 |
| --- | --- | --- | --- |
| [对局](../../openspec/specs/game-session/spec.md)、[恢复](../../openspec/specs/game-recovery/spec.md)、[试下](../../openspec/specs/trial-play/spec.md) | 多页交接、暂停恢复、两盘试下、退出失败后可继续 | M4、M8、M9 | `test_recovery.py`、`test_trials.py`、`test_exit.py` 与浏览器双页 |
| [规则](../../openspec/specs/go-rules/spec.md)、[计时](../../openspec/specs/time-control/spec.md)、[点目](../../openspec/specs/scoring/spec.md) | 超级劫、停着和点 0、主时溢出、旧判定迟到、半目胜负 | M2、M8 | `test_rules.py`、`test_game.py`、跨语言固定局面 |
| [棋谱](../../openspec/specs/game-records/spec.md)、[复盘](../../openspec/specs/game-review/spec.md) | 五格式、版本失配、终局不重复、作业恢复与曲线 | M1、M4、M5、M6 | `test_record_import.py`、`test_result_recovery.py`、`test_review.py` |
| [推荐](../../openspec/specs/ai-hints/spec.md)、[着手评级](../../openspec/specs/move-grading/spec.md)、[变化图](../../openspec/specs/variations/spec.md)、[形势](../../openspec/specs/territory-estimation/spec.md) | 当前首报、两个补算入口、共享与取消、黑方视角、冻结预览、归属优先级 | M1、M4、M6，后续推广 | `test_hints.py`、`test_variations.py`、`hints.test.mjs`、隔离浏览器与受控时序 |
| [关键手练习](../../openspec/specs/key-move-practice/spec.md)、[界面](../../openspec/specs/interface-navigation/spec.md) | 题面与答案隔离、原位重下、双盘同步、键盘、双语、窄屏和缩放 | M6、M7、复练样例 | 固定选题表、题面版本冲突、`recovery_browser.py` 多视口回归 |
| [引擎](../../openspec/specs/ai-engine/spec.md)、[安装发行](../../openspec/specs/engine-packages/spec.md)、[棋力](../../openspec/specs/ai-difficulty/spec.md) | 实际回落、只重试一次、长行、单实例退出、包资源、不同策略 | M3、M5、M9 | `test_katago.py`、`test_engine_packages.py`、`test_strength.py`、真实硬件分组与发行清单 |

## 四、评估是否值得继续

| 决策点 | 记录方式 | 通过或停止 |
| --- | --- | --- |
| 分析可信度 | 重放同位置不同版本、不同实例、错序和出错的固定序列 | 错误接纳数必须为 0。任何一次错估、丢局或重复终局阻断发布 |
| 改动成本 | 每次记录受影响的业务模块、需要同改的协议字段、为修复回归花的时间。测试、词典、生成物单列 | M5 后选一个新复盘动作，改动限制在复盘、对应视图与契约，不能改动会话保存或引擎协议 |
| 可独立测试 | 目标模块直接加载时是否依赖全局 DOM、目录初始化或真实引擎 | 选题、会话决策和复盘控制器均能独立构造。目标模块不反引入口 |
| 发布可追溯性 | 每个试用包保存版本、摘要、通过与未测项、回退试验 | 用户能确认当前前后端来自同一构建。未验证的硬件不标通过 |
| 棋手收益 | 主动选题且在揭晓前提交合法选择并看到对照的棋谱数，除以打开过且至少一题可练的棋谱数。按人、谱与周去重 | 观察趋势及跨日复练。同步访谈失败原因，不从小样本推断真实棋力提升 |

**每次评审保留四项记录。** 记录当时的问题与证据、选择及舍弃项、触发复议的条件、实际验收和回退结果。涉及业务、接口、命令或全局约束的实施分别同步规格、工程专题、双语使用说明和必要的根指引。现行约束以正式规格、根指引与工程专题为准。
