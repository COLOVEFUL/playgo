# Verification Report — improve-review-analysis-layout

独立复核于 2026-12-20 20:18 完成，适用于归档前的本地 spec-driven 变更。独立构建为 `index-Bb9iATvt.js` 与 `index-BNEDYWUV.css`，详见 构建日志（`build-final.log`）。

本报告的测试材料均相对于本次证据包 `PlayGo-review-verification.zip` 中的 `independent/` 目录。原始报告与探针、截图和日志一并保留。

## Summary

| 维度 | 结果 |
| --- | --- |
| Completeness | 5/5 项已勾选且有证据。4 个能力下 5 条要求均找到实现，2 条 ADDED、3 条 MODIFIED，无删除或改名 |
| Correctness | 5/5 条实现符合，12/12 个场景有测试或独立探针覆盖 |
| Coherence | 4 项设计决策均符合，代码组织、双语渲染及文档与项目约定一致 |

**结论**　CRITICAL 0，WARNING 0，SUGGESTION 0，无跳过的适用检查。可进入同步和归档流程。本轮仅执行 Verify，未归档或提交。

## Evidence

- 按 `AGENTS.md` 和 `.agents/skills/openspec-verify-change/SKILL.md` 核查 list（`list.json`）、status（`status.json`）、instructions apply（`apply.json`） 和其中全部 7 份规划文件，任务追踪已开启，5 个任务均有描述，未缺失追踪文件。以变更增量的 MODIFIED 文本为准，交叉查阅主规格中的复盘、关键手练习、引擎、界面、AI 推荐、着手评级、变化图、对局和形势判断。
- OpenSpec 严格校验（`strict-final.txt`） 18/18，前端测试（`unit-final.log`） 18/18，TypeScript 与 Vite 构建成功。项目隔离浏览器回归（`browser-final.log`） 13 组通过，构建哈希与上述一致。后端复盘回归（`pytest.log`） 56/56 通过，保留 FastAPI `on_event` 的 4 条既有弃用提醒。
- 在本目录复制后端 Python 源文件，以本地随机端口运行 Uvicorn 和真实 REST、WebSocket、棋谱读写、校验与任务调度，在 Chromium 对独立生产构建执行 来源（`probe.py`）、布局和变化图（`geometry.py`）、读数与重算（`actions.py`）、模型与焦点（`focus.py`） 探针。使用自编样谱、构造的整谱缓存、固定推荐流及模拟引擎控制时序。未调用 8900、用户棋谱、真实 CPU/GPU 引擎或下载组件。数值只证明显示和传参逻辑，不代表引擎棋力。运行日志含故意触发的分析失败、故障写入及部分临时连接关闭时 Windows 的 10054 提示。探针退出码均为 0，页面无未处理异常，临时服务线程已退出。

## Requirement implementation and scenario coverage

| 要求 | 场景和实现证据 | 实测与回归 |
| --- | --- | --- |
| 关键手的两项读数（新增） | 白棋胜率上升仍有损目。见 `frontend/src/key-moves.ts:15-44`、`frontend/src/hint-style.ts:16-36`、`frontend/src/practice.ts:78-100` | 实际读数（`actions.json`） 中黑方 55%→52%，白第 2 手显示 +3.0 个百分点和 −3.0 目。黑第 9 手的微小负差显示 0.0。精选和全部都按手数升序，均有两项读数。另见 `frontend/tests/hints.test.mjs:16-69,159-164` |
| 同上 | 比较和降级。见 `frontend/src/practice.ts:128-175,218-262` | 未揭晓前无对照。TF3 缓存配 B10 当前引擎时，用户选停一手无估计，个人选择无变化数字，实战 +3.0、一选 +6.0 可见。对照图（`exercise.png`） 及 请求（`actions.json`） 可复查。重新尝试保留本题，下一题按原谱顺序跳转。另见 `frontend/tests/recovery_browser.py:361-405,460-496` |
| 模型信息可读（新增） | 当前引擎与整谱来源不同。见 `frontend/src/model-label.ts:4-19`、`frontend/src/screens/menu.ts:257-265`、`frontend/src/difficulty.ts:20-46`、`frontend/src/screens/play.ts:564,800`、`frontend/src/screens/review.ts:269-281,363-364`、`frontend/src/practice.ts:150-156,232-236` | 首页、开局、对局（`focus.json`） 实测 TF3 标签，未见权重文件名。另测首页 B10，整谱和练习 TF3/800，提交请求仍为完整模型名，加上 800、文件版本和三组黑方原始估计，后续 B10/160 结果按自身来源显示。见 操作记录（`actions.json`） |
| 同上 | 陌生模型或尚无结果。见 `frontend/src/key-moves.ts:23-29`、`frontend/src/model-label.ts:4-19` | 5 组来源（`sources.json`） 中陌生路径显示其他模型，缺少有效来源和预算时无虚构值，数字或纯空白标识不再出题，不阻断自动校验。排队且无缓存时来源为空。另见 `frontend/tests/hints.test.mjs:37-41,113-157` |
| 棋盘优先的界面（修改） | 宽窄窗口切换。见 `frontend/src/layout.css:88-105,240-304` | 42 份几何测量（`geometry.json`） 覆盖双语和 DPR 1.25，宽度 320–1920，含横屏及短视口，棋盘与工具栏分离，无横向越界。对局认输有独立间隔，已有 `frontend/tests/recovery_browser.py:498-515` 检查棋盘、工具栏 |
| 同上 | 桌面展开推荐。见 `frontend/src/screens/review.ts:92-148,169-194,630-705`、`frontend/src/layout.css:88-185,211-250` | 19 路 201 手样谱第 145 手，上手评级分两行，实战、5 候选、3 题、曲线和本手分析齐全。1366×768、1920×1080 和 1093×614 中英文两栏均无需滚动，棋盘边长分别为 612、924、482 CSS px。开关推荐前后棋盘边界一致。见 中文桌面（`zh-1366x768.png`）、英文短窗（`en-1093x614.png`） |
| 同上 | 窄屏和只读预览。见 `frontend/src/layout.css:270-304`、`frontend/src/hint-panel.ts:295-415`、`frontend/src/screens/review.ts:204-212,747-813` | 预览图（`en-320x640-pv.png`）。5 种窗口各测双语变化图，步数 10→9→10，Ctrl+Z 保持原谱手数，退出可用。切换语言退出旧预览并保留该手 5 个候选。320 与 1366 宽度点击曲线两端到第 0 和 201 手 |
| 交互焦点和失败引导（修改） | 小窗口与嵌套弹窗。见 `frontend/src/main.ts:61-76`、`frontend/src/session.ts:187-244`、`frontend/src/screens/menu.ts:517-555` | 焦点记录（`focus.json`） 覆盖 1093×614、390×844、684×384，预设、守护弹窗安全返回和取消按钮均在可见区域，按 Esc 退出后焦点回原入口。另见 `frontend/tests/recovery_browser.py:76-149` |
| 同上 | 分析失败。见 `frontend/src/screens/review.ts:292-298,353-373,413-418` | 主动模拟引擎失败，双语均有直接重试入口，中文（`retry-zh.png`）、英文（`retry-en.png`）。项目 `frontend/tests/recovery_browser.py:439-456` 也覆盖无引擎状态按 Enter 重试 |
| 整谱任务控制（修改） | 用户暂时只看当前手。见 `frontend/src/screens/review.ts:195-202,341-419`、`backend/src/playgo/main.py:1236-1289,1388-1401` | 独立操作记录（`actions.json`） 中暂停、只看当前手可得 5 候选，继续后 18 手棋谱合计 19 个局面，每个前缀只算一次。估时至少收齐 3 个耗时样本。见 `backend/tests/test_review.py:247-280` |
| 同上 | 多份棋谱同时请求。见 `backend/src/playgo/main.py:1236-1247,1356-1419` | 双页开两盘，后一盘排队且无重算按钮，能暂停并在继续后完成。另见 `backend/tests/test_review.py:168-203,643-690`，同谱去重、还原前缀、合格缓存复用通过 |
| 同上 | 单项操作直接触达。见 `frontend/src/screens/review.ts:108-116,196-202,347-396`、`frontend/src/layout.css:188-239` | 独立操作记录（`actions.json`） 中完成后鼠标重算、失败后 Enter 重试、暂停后空格重算。每次都发 `force:true` 和当前文件、版本。分析或排队中入口隐藏和禁用，暂停/只看当前手保留，无单项菜单 |

## Coherence and retest

1. 胜率使用既有落子方差值函数，损目使用相对一选的评级结果。展示模型名称与请求标识分离。本手分析节点复用，双栏推荐使用同一报告。重算沿用受版本保护的既有接口。四项设计决策均有直接实现证据。
2. 代码延续 TypeScript 模块、中文注释和中英词典模式。中英文 README、`docs/engineering/ai-analysis.md:73`、`docs/engineering/record-compatibility.md:61-63`、`docs/engineering/game-state.md:90` 已与变更一致。
3. 初版 异常来源记录（`sources-before.json`） 中数字模型触发 split 异常，阻断自动重算。中间版显示中性名但仍可能出题。最终版 来源复核（`sources.json`） 数字模型、空白模型和数字后端均为 0 题，自动校验各发一次，页面无异常。
4. 中间版英文短窗（`en-1093x614-mid.png`） 左栏多出 15 px，最终版（`en-1093x614.png`） 已消除。901×571 的极短窗口允许局部纵向滚动，中文两栏分别 32/0 px，英文 68/22 px。与设计对极短屏的约定一致。

## Issues and final assessment

未遗留需修复的问题。全部适用 Verify 检查均已执行，已具备归档条件。
