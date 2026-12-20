# OpenSpec 独立验证报告 · retain-recent-trials

2026-12-20，PlayGo 本地工作区，归档前复验。采用 `openspec-verify-change`，以 `spec-driven` 活动变更为准。审查人与实现者分开。复验基于更新后的源码副本，前端产物为 `index-Byu3jjJw.js`。

## 结论

| 维度 | 结果 |
| --- | --- |
| Completeness 完整性 | 4/4 任务完成，4/4 项需求均有实现。2 项 ADDED、2 项 MODIFIED，无 REMOVED 或 RENAMED。 |
| Correctness 正确性 | 4/4 项需求实现符合预期，11/11 个场景均有代码和验证证据。 |
| Coherence 一致性 | 4/4 项设计决策得到落实。文件位置、持久化、会话保护、双语及错误协议沿用项目约定。 |

**全部验证项通过，可以归档。** 初审发现 2 项 WARNING，已由实现者修复，独立使用相同输入复验通过。当前 CRITICAL 0，WARNING 0，SUGGESTION 0，无跳过的适用检查。此报告不执行同步、归档或提交。

## 按优先级列出问题

- **CRITICAL**　无。
- **WARNING W1，已关闭**　损坏的试下文件可包含不可能的先手或接管后连续同色。原 `backend/src/playgo/trials.py:75-98` 直接交给 `backend/src/playgo/game.py:259-268` 重放，后者只按传入颜色复盘。先手黑、从第 0 手开始却记录白黑，或从第 1 手后接管却记录黑黑，初审均被接纳。修复后 `backend/src/playgo/trials.py:76-84` 校验第一手及接管后的轮次，同时容许导入的原谱内部连续同色。两份坏档都得到 `trial.invalid` 和零个入口，正常样本仍能恢复。回归见 `backend/tests/test_trials.py:113-136`，独立证据见 `probe_turns.py`、`turns.log`、`turns-recheck.log`。
- **WARNING W2，已关闭**　试下写入受阻时连续停着、认输，回菜单仍显示磁盘上旧的两手和末手 A9，漏掉实际第 3 手停着及已结束状态。原 `frontend/src/screens/menu.ts:190-198` 把普通继续按钮可见性当作使用内存摘要的条件。现 `frontend/src/screens/menu.ts:190-201` 分开判断当前 ID 和入口，`frontend/src/session.ts:121-135` 依据内存棋局显示。复验在重试前即显示正确信息，重试后能够回看结果且不能续下。回归见 `frontend/tests/recovery_browser.py:620-646`。独立证据见 `probe_ui.py:77-111`、`ui-first.log`、`ui.log`、`menu-first.png`、`menu-ended-save-failure.png`。
- **SUGGESTION**　无。

## 任务与规格覆盖

已核对 `openspec list --json`、`status --change retain-recent-trials --json`、`instructions apply --change retain-recent-trials --json`。项目根是本地仓库，四类制品齐全，已逐份阅读 proposal、design、tasks 和三个规格增量。任务跟踪启用，返回 `total=4, complete=4, remaining=0`，无不可读文件。已对照正式规格中的试下、对局、界面、正式恢复、点目、计时、棋规、棋谱、复盘和 AI 推荐。变更中两处 MODIFIED 的新表述取代原有试下替换警告，等待后续同步。

| 任务 | 对应实现与证据 |
| --- | --- |
| 1.1 独立存储和重放 | `backend/src/playgo/trials.py:22-177` 的快照、重放、顺序、上限和错误处理，`backend/src/playgo/recovery.py:223-235` 刷盘及原子替换。`backend/tests/test_trials.py:40-155,180-264`。 |
| 1.2 会话切换、恢复、失败保护 | `backend/src/playgo/main.py:99-108,125-200,501-578,1068-1115,1544-1549,1574-1586`。`backend/tests/test_trials.py:217-349`、`probe_api.py:88-203`、`probe_ai.py:6-65`。 |
| 1.3 双语交互和窄窗 | `frontend/src/session.ts:19-59,121-186`、`frontend/src/screens/menu.ts:66-84,155-215`、`frontend/src/screens/play.ts:577-584,803-815`、`frontend/src/screens/review.ts:574-603`、`frontend/src/layout.css:109-120`，两套语言和错误映射见下。 |
| 2.1 文档和验收 | `README.zh-CN.md:51-54,158-160,282`、`README.md:72-80,382-386`、`AGENTS.md:89-91`、`docs/engineering/game-state.md:52-58,68-78`。AGENTS.md 为 11,967 字节。隔离测试、构建及严格校验见末节。 |

## 需求与场景逐项映射

下表左列给出 `openspec/changes/retain-recent-trials/specs/<能力>/spec.md` 的场景行号。表中 `main.py`、`trials.py` 均位于 `backend/src/playgo/`，`test_*.py` 位于 `backend/tests/`。`session.ts` 位于 `frontend/src/`，`menu.ts`、`play.ts`、`review.ts` 位于 `frontend/src/screens/`。浏览器回归文件为 `frontend/tests/recovery_browser.py`，独立探针与报告同目录。

| 需求和场景 | 实现核对 | 独立复验或项目回归 |
| --- | --- | --- |
| game-session MODIFIED 替换前核对现局，9-11 取消和默认选择 | `session.ts:173-258` 保留安全默认焦点和二次确认，`main.py:501-519` 拒绝未处理的正式棋冲突 | `recovery_browser.py:96-142,594-617`、`probe_ui.py:63-76` |
| 同上，13-16 另一标签页已走棋或改变会话 | `main.py:125-127,162-181,449-453,1068-1081` 校验所见版本，首个异步等待前更换版本 | `test_recovery.py:203-237`、`test_trials.py:217-228`、`probe_api.py:154-160`。同版本并发 6 次恢复，1 次成功，5 次 HTTP 409 |
| 同上，18-20 同时有暂存棋和试下 | `menu.ts:155-215` 各自保留入口，`main.py:506-538,552-558` 恢复前保存试下，另开正式棋需放弃确认 | `test_trials.py:267-292`、`probe_api.py:173-191`、`recovery_browser.py:594-617` |
| 同上，22-25 试下间直接交接 | `session.ts:139-183` 按服务能力选择是否确认，`main.py:501-538` 主动正式棋需明确 suspend | `probe_ui.py:18-76`、`recovery_browser.py:522-590`。有版本但无 trials 的旧响应仍保留防丢确认，缺版本时禁止交接 |
| interface-navigation ADDED 找回最近试下，9-11 快速比较 | `menu.ts:186-215` 依 ID 和顺序显示当前、上一次及来源，`play.ts:577-584` 直接切回，`session.ts:121-158` 组合末手标签 | `probe_ui.py:40-76`、`recovery_browser.py:555-617`。360×800 和 390×844 下中英文可用，0 点显示 A9，停着单独显示 |
| 同上，13-15 保存反馈 | `session.ts:19-59` 按错误类型显示并重试，`play.ts:578-584` 无上一盘则隐藏，`review.ts:596` 新协议不显示旧提示 | `recovery_browser.py:522-529,570-579,620-665`、`probe_ui.py:77-111` |
| trial-play MODIFIED 接管前保留正式棋，9-11 一次提交保存和首手 | `review.ts:574-603` 首手只提交一次，`main.py:1084-1115,511-538,176-200` 先验证并写入，再停 AI 和切换 | `test_recovery.py:240-285`、`probe_api.py:93-112`、`probe_ai.py:18-65`，复盘返回位置见 `recovery_browser.py:562-582` |
| 同上，13-16 无冲突或取消 | `session.ts:173-183,249-257` 仅保留必要保护，`main.py:1089-1115` 先验证目标 | `test_trials.py:299-349`、`probe_ui.py:18-76`、`probe_api.py:93-112`。取消、不合法首手和写失败均未交接 |
| trial-play ADDED 最近两盘试下，24-27 第三次试下 | `trials.py:130-141,167-177` 上限两盘并按 ID 去重，`main.py:162-169,523-538,728-735` 更新实际盘、隔离正式存谱 | `probe_api.py:113-133` 依次 A、B、C 后仅余 C/B，切回 B 再建立 D 仅余 D/B。两次被淘汰 ID 均从文件消失且不可恢复 |
| 同上，29-32 切换和重启 | `trials.py:40-127,152-165` 按实际着手恢复提子、劫、点目及结果，`main.py:176-194,286-317,1068-1075` 等待判定时重新调度，旧结果按对象和版本隔离 | `test_trials.py:40-85,180-214,231-264`、`probe_api.py:161-191`。实际关闭服务并重新启动，移走两份原谱后仍可恢复改判和终局 |
| 同上，34-37 交接失败 | `main.py:139-148,501-538,561-578` 写入失败不撤换旧局，`trials.py:76-88,152-177` 拒绝坏档，成功再更新顺序 | `test_trials.py:88-155,299-349`、`probe_api.py:134-153,192-203`、`probe_ai.py:29-65`。文件受阻后接管、恢复试下、继续正式棋、另开正式棋均失败，磁盘保持旧内容，内存仍能重试 |

## 设计与工程一致性

1. `design.md:13` 的本机单文件和按使用顺序保留两盘由 `trials.py:130-177` 及 `recovery.py:223-235` 实现。独立 HTTP 探针同时核对磁盘和状态摘要。
2. `design.md:14` 的最小重放数据、独立会话和来源版本由 `trials.py:22-127`、`game.py:104-150,259-268` 实现。待判、空死子集合、人工改判、计分终局、认输均可区分。
3. `design.md:15` 的能力标识、版本保护和先存后换由 `main.py:99-108,176-200,501-538,1068-1115` 及 `frontend/src/types.ts:239-258` 实现。临时文件写失败时原 AI 保持可用，完成交接后迟到结果不会回写。
4. `design.md:16` 的同步更新、重试和旧服务保护由 `main.py:162-169,561-578` 及 `session.ts:19-59,162-183` 实现。`backend/src/playgo/errors.py:12`、`frontend/src/i18n.ts:77-78`、`frontend/src/locales/zh.ts:112-125` 和 `frontend/src/locales/en.ts:114-127` 保持双语反馈与既有错误协议一致。持久化和会话职责分离，新增代码位置与已有模块一致。

## 执行记录与边界

核验仅在临时目录的源码副本、随机回环端口、独立棋谱和无头 Chromium 中执行。源码读取与 OpenSpec 校验从项目根执行。没有接触现有 8900 进程或用户棋谱，没有启动 dev.bat。探针和日志位于配套证据包 `PlayGo-recent-trials-verification.zip` 中的 `independent/` 目录。

| 检查 | 最终结果 | 证据 |
| --- | --- | --- |
| OpenSpec | `openspec validate --all --strict --no-interactive` 18/18 通过，含当前变更和 17 份主规格 | `list.json`、`status.json`、`apply.json`、`validate-final.txt` |
| 后端 | 全量 pytest 426 通过，含单独再跑的试下 23 项。ruff check 全部通过 | `pytest-final.log`、`pytest-trials.log`、`ruff-final.log` |
| 前端 | npm test 16/16 通过。tsc --noEmit 和 Vite 构建通过 | `frontend-test-final.log`、`build-final.log` |
| 项目浏览器回归 | 11 组流程通过，含新增的终局保存失败用例。退出码 0 | `browser-final.log` |
| 独立试验 | 错误轮次、真实 HTTP 切换和重启、并发、写入失败、可控 AI、旧服务兼容及窄窗菜单均通过 | `probe_turns.py`、`probe_api.py`、`probe_ai.py`、`probe_ui.py` 及 `turns-recheck.log`、`api.log`、`ai.log`、`ui.log`、`menu-zh.png`、`menu-en.png` |

后端有 4 条既有 FastAPI 生命周期 API 弃用提示。浏览器测试主动制造磁盘写入失败，临时副本没有安装 KataGo，日志包含相应错误。退出阶段另见 Uvicorn 零任务超时提示和一次 Windows 连接关闭提示，测试进程与独立服务均已关闭，无浏览器脚本异常。首轮复制源码时遗漏了 Node 测试依赖的 `docs/product/review.html`，补入仓库原件后重新测试通过。AI 落子和点目迟回由受控应答验证，未运行真实引擎棋力测试。
