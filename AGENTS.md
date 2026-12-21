# AGENTS.md

This file provides guidance to AI coding agents (Claude Code, Codex, Gemini CLI, … — any tool that reads AGENTS.md) when working with code in this repository.

弈 · PlayGo：本地围棋对弈程序。Python FastAPI 后端 + TypeScript/Canvas 前端（无框架），通过子进程调用官方 KataGo analysis 引擎提供 AI 行棋/推荐/形势判断/复盘。UI 中英双语（`frontend/src/locales/`，跟随浏览器，顶栏可切换），代码注释语言为中文。

## 文档维护与 OpenSpec

每次交付检查文档一致性，**只更新受影响的内容**。业务行为变更同步对应规格，用户可见功能或用法变化同步中英文 README，架构、接口、协议、命令或全局约束变化更新本文件及相关专题。修复偏离既有规格的问题时补回归验证，规格未变就保留原文。局部实现细节放专题。根文件目标 ≤ 12,000 个 UTF-8 字节，修改后用 `(Get-Item -LiteralPath AGENTS.md).Length` 核对。仓库只维护这一份代理指引，不创建 `CLAUDE.md`。

项目采用 [spec-driven](openspec/config.yaml)。Codex 技能在 `.agents/skills/`，可用 `$openspec-explore` 梳理边界、`$openspec-propose` 提案。变更放 `openspec/changes/<name>/`，已确认行为放 `openspec/specs/`。使用简体中文，保留英文结构标题与 SHALL、WHEN、THEN。未建规格时查实现和测试。运行相关测试及 `openspec validate --all --strict`，同步规格后归档。

用 `$openspec-verify-change <变更名>` 核查实现和测试。历史变更可在临时目录用副本复核，保留原归档。

## 按任务必读

修改前阅读下表中与任务相关的全部规格。跨模块时组合查阅，例如修改复盘中的候选预览要读「复盘」「AI 推荐」「只读变化图」。

| 涉及任务 | 规格 |
| --- | --- |
| 普通开局与悔棋、路数、棋盘、最近落子、菜单往返 | [对局](openspec/specs/game-session/spec.md) |
| 棋桌、棋具、棋盘大小、开局预设、键盘及布局 | [界面](openspec/specs/interface-navigation/spec.md) |
| 未完局保护、保存暂离、恢复文件、版本冲突 | [恢复与保护](openspec/specs/game-recovery/spec.md) |
| 提子、自杀、超级劫、合法性试探 | [棋规](openspec/specs/go-rules/spec.md) |
| 主时、读秒、超时判负 | [计时](openspec/specs/time-control/spec.md) |
| 双停、死活改判、计分、恢复与确认 | [点目](openspec/specs/scoring/spec.md) |
| SGF 读写、导入转换、棋谱库、摆子和先手 | [棋谱](openspec/specs/game-records/spec.md) |
| 原谱回放、游标、整谱分析、曲线及缓存 | [复盘](openspec/specs/game-review/spec.md) |
| 终局直达、选题、隔离重下和双盘对照 | [关键手练习](openspec/specs/key-move-practice/spec.md) |
| 棋盘点击接管、试下悔棋与返回原谱 | [试下](openspec/specs/trial-play/spec.md) |
| AI 推荐、快搜、搜索共享与取消、复盘实战下一手 | [AI 推荐](openspec/specs/ai-hints/spec.md) |
| 上一手、一选、胜率变化、损目、色阶与评级 | [着手评级](openspec/specs/move-grading/spec.md) |
| 候选或实战主线、预览、应手与退出 | [只读变化图](openspec/specs/variations/spec.md) |
| 地盘归属、形势判断、死子预览与推荐叠加 | [形势判断](openspec/specs/territory-estimation/spec.md) |
| 启动、选择、回落、切换、超时与重试 | [引擎运行](openspec/specs/ai-engine/spec.md) |
| 下载、共享组件、旧模型升级、运行库与打包 | [引擎安装与发行](openspec/specs/engine-packages/spec.md) |
| 人类棋风、快速练习、最强档、等级兼容与校准 | [AI 棋力](openspec/specs/ai-difficulty/spec.md) |

需要实现细节或历史排错经验时，按需查 [对局状态](docs/engineering/game-state.md)、[棋谱与复盘](docs/engineering/record-compatibility.md)、[AI 分析](docs/engineering/ai-analysis.md)、[引擎与棋力](docs/engineering/katago-runtime.md) 或 [棋力校准](docs/rank-calibration.md)。

## 产品评审资料

[产品方案](docs/product/README.md)和[离线原型](docs/product/review.html)是提案。[实测](docs/product/findings.md)来自隔离的 CPU 轻量实例和自编样谱。原型只读内嵌的六个局面。重算应记录实际模型与搜索预算，截图数字不能作为精确断言。测试新局、接管、终局和大棋谱库用独立实例与临时棋谱目录，保护在下棋局。

## 常用命令

后端（在 `backend/` 下，uv 管理）：

```bash
uv sync                          # 安装依赖（开发工具加 --group dev：pytest/ruff/ty）
uv run uvicorn playgo.main:app --port 8900   # 开发模式（勿加 --reload，见下方易错约定）
uv run pytest                    # 全部测试（rules/ko/数子/计时判负）
uv run pytest tests/test_rules.py -k superko          # 单个测试
uv run ruff check .              # lint（select=ALL + pyproject 定制忽略表）
uv run python scripts/smoke_engine.py                 # 引擎冒烟（需已下载引擎）
uv run python scripts/check_ranks.py --rank 10k --pairs 6  # 交换黑白比较快速练习和 Human SL
```

前端（在 `frontend/` 下）：

```bash
npm run dev        # Vite 开发服 :5173，/api 与 /ws 代理到 8900
npm run build      # tsc --noEmit + vite build → frontend/dist/
npm test           # Node 内置测试运行器，经 Vite 加载推荐逻辑，无需启动引擎
npm run test:recovery  # 已在 backend 执行 uv sync 后，用 Playwright Chromium 和临时服务验证保护流程
npx tsc --noEmit   # 仅类型检查
```

- `start.bat` 检查并复用 8900 的现有服务。有 `frontend/dist/` 就不重建。后端静态托管该目录，单跑后端前先构建前端。
- `dev.bat` 会停止 8900 旧实例、强制重建并重启。注意未完局。调试使用单进程，不带 `--reload`。
- `package.bat` 重建 `dist-app/`，复制整个 `docs/` 和许可。引擎只打包 CPU 轻量白名单，可选模型、运行库、日志、个人偏好与调优缓存均排除。

Windows 批处理文件使用 UTF-8 无 BOM 和 CRLF（`.gitattributes` 固定检出换行），在中文注释和输出前执行 `chcp 65001`。本机用 LF 保存的 `start.bat` 会让 cmd 截断命令。用 `git ls-files --eol -- start.bat` 确认工作区为 `w/crlf`。`start.bat` 用系统 curl 检查已有 PlayGo 首页，命中则直接打开。新启动时先 `uv sync`，随后运行单进程 `uv run --no-sync uvicorn`，并行的 Windows PowerShell 最多等 30 秒，确认首页返回 200 且含 PlayGo 后打开浏览器。构建、依赖同步或服务启动失败时保留错误输出并暂停。

## 架构要点

- **单实例状态**：`main.py` 模块级 `AppState` 持有全局唯一的 `GameSession`（一次只存在一盘棋）、`EngineManager`、`DownloadManager` 与 WS 客户端集合。命令走 REST `/api/...`，状态经 `/ws` 广播（`state`/`clocks`/`engine`/`download`/`saved`/`review_*`/`error`）。
- **引擎**　一个 `katago analysis` 子进程共用 JSON 行协议。实战、前台、后台依次优先。整谱串行，暂停释放队列，校验断点后续算。重启先等在途启动完成，回落不改偏好，切换后清过期分析并检查 AI 回合。
- **对局与规则**　`game.py` 管回合、计时、点目及悔棋，`rules.py` 管合法性和面积计分。劫历史包含盘面与下一行棋方，0 点和停着须区分。`sgf.py` 管 FF[4] 和棋谱库。预置集中在 `settings.py`。
- **异步隔离**　先验证再替换对局。AI 回复落地前核对会话与回合，点目回复还须仍在 `scoring`。菜单返回不会停表，不能用退出点目的 `/api/game/resume` 恢复画面。
- **缓存**　对局快搜与归属按完整着法序列区分，防止悔棋重下同手数串局。复盘快搜按文件和手数复用，依赖棋谱不可变。切换或下载后重启时清空单次缓存。
- **前端**　`main.ts` 路由至 `screens/menu|play|review`。`board.ts` 与 `board-art.ts` 绘制棋局和棋具。`api.ts` 封装 REST、流和自动重连 WS。改协议同步后端 DTO 和 `types.ts`。

## 关键约定（易错点）

- **分析读数**　`analysis-view.ts` 按完整前缀裁剪趋势，仅已接纳的报告进入评级历史。形势含 `visits`，无报告留空，分差为目，白方已含贴目。重下与两条推演都传 `basis` 校验题面。
- **棋谱索引**　`library.py` 后台分批更新本地索引。`GET /api/records` 默认 30 份，`meta=true` 含分页与进度。详情、接管仍校验原谱。

- **棋局边界**　新局限 9／13／19 路，棋谱与接管支持 2–19 路、先手和摆子。预览只读。试下不限时，`trials.py` 将最近两盘原子写入 `records/.trials.json`，不写 SGF。切换按 ID 和版本，先存后换。
- **正式局保护**　仅一个活动会话和一份正式局恢复记录。`recovery.py` 将可重放进度原子写入 `records/.unfinished.json`。服务重启只展示暂停摘要。修改前核对 `session.revision`，先验证目标和保存，再取消旧 AI 与交接。试下不能清除暂存棋。细节见 [恢复与并发](docs/engineering/game-state.md#恢复与并发)。
- **终局及接管**　开局、接管、恢复试下走 `/api/session/new|takeover|trial`，与认输、确认点目一样强制当前版本。接管先核对 `record_version` 与手数，再存正式棋。返回核对 `review_source.version`，换谱从 0 手打开。禁止回落至旧服务换局。终局先写 `records/.pending-result`，启动优先处理。待存结果未清理前禁止交接，重试不得重复存谱。见 [棋谱写入](docs/engineering/record-compatibility.md)。
- **引擎资源**　可用旧包与缺升级项可能并存。引擎程序、模型、`choice.json`、`KataGoData/` 不入库。升级同步校验值、双语说明、许可和打包白名单。缺人类模型时不能将已选人类段级位静默换成最强。
- **进程读写**　KataGo 单行 JSON 可超过 135 KB，`create_subprocess_exec` 保留 `limit=2**22`。默认 64 KB 会使 `readline()` 异常退出，后续查询持续超时。单次查询按 visits 和后端用 `auto_timeout`，勿固定 60 秒。
- **Windows**　uvicorn 禁用 `--reload` 和 `--workers`。重载或多 worker 会强制使用 `SelectorEventLoop`，异步子进程抛 `NotImplementedError`。改后端需重启，先保护未完棋局。
- **坐标**　内部 `point = y*size+x` 左上为原点，y 向下，归属同序。KataGo 的 Q16 跳 I，从底部数行。SGF 的 pd 不跳字母。转换分别集中在 `katago.py`、`sgf.py` 和其他格式的 `record_import.py`。
- **分析视角与路数**　KataGo 固定 `reportAnalysisWinratesAs=BLACK`，胜率、目差、归属和整谱曲线保持黑方视角，禁止按轮次翻转。仅展示和评价按落子方换算。旧复盘缓存缺 `perspective:"black"` 不用。所有 `analyze/pick_move` 显式传实际 `size` 与 `komi`，否则小棋盘或非标准贴目会分析错局面。
- **错误协议**　后端 `PlayGoError` 携带稳定的 `code` 与 `params`，REST detail 和 WS error 下发 `{"code","args"}`。文案由 `i18n.errText` 组合，新增错误同步 `errors.py`、`ERR_KEY` 和两份词典。
- **语言切换**　以 `locales/zh.ts` 为准，`en.ts` 用 `Record<keyof typeof zh, string>` 检查键完整性。只在渲染时调用 `t()`，`main.ts` 重建三屏并用 `reapplyPlay()/reapplyReview()` 重放状态。

## 代码风格

- 后端 ruff `select=["ALL"]`，豁免见 `pyproject.toml`，行长 100，目标 py311。允许全角标点（RUF001–3 忽略），注释使用中文。
- 提交信息用中文 Conventional Commits（`fix:`、`feat:`、`docs:`、`chore:`、`ui:` 等）。
