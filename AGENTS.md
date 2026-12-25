# 弈 · PlayGo

本地围棋程序。后端在 `backend/src/playgo/`（Python、FastAPI），前端在 `frontend/src/`（原生 TypeScript、Canvas，中英双语）。对弈、推荐、形势判断和复盘共用一个 KataGo analysis 子进程。

## 操作边界与数据保护

- **重启前先检查并保护未完棋局。** 每个服务最多一盘活动棋，返回菜单不会停表或暂停 AI。`dev.bat` 会强制停止 8900 上的服务并重建前端。
- 测试开局、接管、终局、恢复或大棋谱库时，**用独立实例和临时棋谱目录**。确认前端连到测试端口，避免写入用户的 `records/`。
- `start.bat` 会复用已有服务和前端产物。后端改动需重启，静态页面改动需重新构建。用 `python -m playgo` 绑定本机退出操作。Windows 上 uvicorn 用单进程，禁用 `--reload` 和 `--workers`，以支持异步子进程。
- 引擎程序、模型、`choice.json` 和 `KataGoData/` 不入库。`package.bat` 重建 `dist-app/`，按白名单打包 CPU 轻量引擎、模型及许可。

## OpenSpec 与交付

项目采用 [spec-driven 配置](openspec/config.yaml)，工作流技能在 `.agents/skills/`。

1. 修改前按下表读完涉及的规格，跨模块合并查阅。没有规格的行为查实现和测试。
2. 规划变更时，按需用 `$openspec-explore` 梳理范围，用 `$openspec-propose` 在 `openspec/changes/<name>/` 生成提案。用简体中文，保留英文结构标题和 SHALL、MUST、WHEN、THEN。
3. 交付前按配置的 `rules.tasks` **只更新受影响的文档**。行为变化写入变更规格，用户可见变化同步双语 README。全局约定更新本文件，局部细节写入专题。修复规格偏差时保留原规格并补回归测试。
4. 运行相关测试和 `openspec validate --all --strict`。

### 独立验证

每个 OpenSpec 变更实现后都必须独立验证。**验收通过后，才可同步正式规格到 `openspec/specs/` 并归档。**

- 每轮独立验证（含复验），主 Agent 必须新建独立上下文的子 Agent（Codex 用 `fork_turns="none"`）。OpenSpec 变更由该子 Agent 执行 `$openspec-verify-change <变更名>`。子 Agent 不再委派。
- 任务输入仅限交付件（版本、代码、测试、文档、产物）及验收标准（已确认需求、规格与场景、设计约束、任务清单）。禁止传入或查阅父对话及摘要、记忆、实现过程、自测结果、旧报告或结论。
- 子 Agent 只读交付件，自行验证并逐项报告证据、问题及未验证项。报告与验收标准分开存放。历史复核可用临时副本，保留原归档。
- 主 Agent 须等待报告。修复验收发现的问题后，须另起子 Agent 独立复验。无法新建、隔离或取得报告时标明「未独立验证」，不得以自测或 `validate` 代替。

## 按任务必读

例如，修改复盘候选预览时，同时读复盘、AI 推荐和只读变化图。

| 涉及任务 | 规格 |
| --- | --- |
| 普通开局、悔棋、路数、棋盘绘制、最近落子、菜单往返 | [对局](openspec/specs/game-session/spec.md) |
| 棋桌、棋具、棋盘缩放、开局预设、键盘与布局 | [界面](openspec/specs/interface-navigation/spec.md) |
| 未完局保护、保存暂离、恢复文件、版本冲突、退出保存 | [恢复与保护](openspec/specs/game-recovery/spec.md) |
| 提子、自杀、超级劫、合法性试探 | [棋规](openspec/specs/go-rules/spec.md) |
| 主时、读秒、超时判负 | [计时](openspec/specs/time-control/spec.md) |
| 双停、死活改判、计分、恢复与确认 | [点目](openspec/specs/scoring/spec.md) |
| SGF 读写、导入、棋谱库、摆子与先手 | [棋谱](openspec/specs/game-records/spec.md) |
| 原谱回放、游标、整谱分析、曲线与缓存 | [复盘](openspec/specs/game-review/spec.md) |
| 终局直达、选题、隔离重下与双盘对照 | [关键手练习](openspec/specs/key-move-practice/spec.md) |
| 棋盘点击接管、试下悔棋与返回原谱 | [试下](openspec/specs/trial-play/spec.md) |
| 推荐、快搜、搜索共享与取消、复盘实战下一手 | [AI 推荐](openspec/specs/ai-hints/spec.md) |
| 上一手、一选、胜率变化、损目、色阶与评级 | [着手评级](openspec/specs/move-grading/spec.md) |
| 候选或实战主线、预览、应手与退出 | [只读变化图](openspec/specs/variations/spec.md) |
| 地盘归属、死子预览与推荐叠加 | [形势判断](openspec/specs/territory-estimation/spec.md) |
| 启动、选择、回落、切换、超时与重试、退出程序 | [引擎运行](openspec/specs/ai-engine/spec.md) |
| 下载、共享组件、旧模型升级、运行库与打包 | [引擎安装与发行](openspec/specs/engine-packages/spec.md) |
| 人类棋风、快速练习、最强档、等级兼容与校准 | [AI 棋力](openspec/specs/ai-difficulty/spec.md) |

产品评审参阅[方案](docs/product/README.md)、[离线原型](docs/product/review.html)与[实测](docs/product/findings.md)。原型只含六个预设局面。重算时记录实际模型与搜索预算，截图数字仅供参考。

## 开发与验证命令

| 目录 | 用途 | 命令 |
| --- | --- | --- |
| `backend/` | 安装依赖及开发工具 | `uv sync --group dev` |
| `backend/` | 启动服务（端口空闲时） | `uv run python -m playgo --port 8900` |
| `backend/` | 全量测试或只测超级劫 | `uv run pytest` 或 `uv run pytest tests/test_rules.py -k superko` |
| `backend/` | 静态检查 | `uv run ruff check .` |
| `backend/` | 引擎冒烟测试（需已安装引擎） | `uv run python scripts/smoke_engine.py` |
| `backend/` | [棋力校准](docs/rank-calibration.md)，交换黑白 | `uv run python scripts/check_ranks.py --rank 10k --pairs 6` |
| `frontend/` | 安装依赖并启动开发服 5173（默认代理到 8900） | `npm install` 后 `npm run dev` |
| `frontend/` | 构建到 `frontend/dist/` 或仅检查类型 | `npm run build` 或 `npx tsc --noEmit` |
| `frontend/` | 单元测试，无需引擎 | `npm test` |
| `frontend/` | Playwright 回归，先同步后端依赖 | `npm run test:recovery` |

## 核心约束与排错入口

- [对局状态](docs/engineering/game-state.md)　`main.py` 的 `AppState` 持有活动会话。换局先核对 `session.revision`、校验目标并保存，再取消旧 AI。禁止回落到旧服务换局。异步回复核对会话与回合，点目还须处于 `scoring`。
- [恢复与并发](docs/engineering/game-state.md#恢复与并发)　正式棋仅存一份恢复记录，重启后保持暂停。最近两盘试下独立保存，不覆盖正式棋、不写 SGF。`/api/game/resume` 用于退出点目，回到棋局画面不能调用它。
- [棋谱与复盘](docs/engineering/record-compatibility.md)　普通新局限 9、13、19 路，棋谱与接管支持 2–19 路。接管核对原谱版本与手数，同名换谱从第 0 手打开。预览只读。[终局存谱](docs/engineering/record-compatibility.md#库内文件与导入)待处理时禁止交接，重试不能重复存谱。
- **棋规与坐标**　`game.py` 管轮次、时钟和点目，`rules.py` 按盘面及下一行棋方判超级劫。左上为 0 点，与停着分开。`point = y * size + x`，y 向下递增。KataGo 列跳 I、行从底部数，SGF 不跳字母。
- [AI 分析](docs/engineering/ai-analysis.md)　`analyze`、`pick_move` 显式传实际 `size`、`komi`。`reportAnalysisWinratesAs=BLACK`，胜率、目差、归属和整谱曲线固定黑方视角，仅展示和评价按落子方换算。对局缓存区分完整着法前缀，趋势与评级只用已接纳的报告。复盘单次快搜须携带详情的 `record_version`，两端核对版本、前缀手数和轮次。重下与两条推演均用 `basis` 校验题面。
- [引擎运行与发行](docs/engineering/katago-runtime.md)　读取超长 JSON 行保留 `limit=2**22`。单次查询用 `auto_timeout`。回落不改偏好，切换后清理过期分析并复查 AI 回合。升级同步校验值、双语说明、许可和打包白名单。
- **前端**　`main.ts` 路由到 `screens/`，`board.ts` 与 `board-art.ts` 负责棋盘绘制。`api.ts` 通过 REST 发命令、经 `/ws` 收状态。改协议同步后端 DTO 与前端 `types.ts`。

## 代码与提交

- 代码注释用中文。界面文案同步 `frontend/src/locales/` 下的 `zh.ts` 和 `en.ts`。只在渲染时调用 `t()`，切换语言后重放状态。
- 结构化错误传 `{"code","args"}`，由 `i18n.errText` 本地化。新增错误同步 `errors.py`、`ERR_KEY` 和两份词典。
- Windows 批处理用 UTF-8 无 BOM、CRLF，中文注释和输出前执行 `chcp 65001`。用 `git ls-files --eol -- start.bat` 确认 `w/crlf`。
- 仓库仅维护根目录这份代理指引，不建 `CLAUDE.md`。修改后用 `(Get-Item -LiteralPath AGENTS.md).Length` 核对，目标 ≤ 12,000 字节（UTF-8）。
- 提交信息使用中文 Conventional Commits，如 `fix: 修复复盘游标回退`。
