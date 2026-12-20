# 首批迁移对照表

基线为 2026-12-19 迁移前的工作区 `AGENTS.md`，UTF-8、CRLF、130 行、40,951 字节。以下行号指该副本，旧标题用于在其他版本中检索。表中的规格链接指本次归档保留的增量，后续开发按根文件索引读取主规格。

## 逐条去向

行为分为[推荐](specs/ai-hints/spec.md)、[评级](specs/move-grading/spec.md)、[变化图](specs/variations/spec.md)、[形势](specs/territory-estimation/spec.md)。专题章节均在仓库的 `docs/engineering/ai-analysis.md`。下表列出源码和测试的检索入口，界面呈现还需参照专题的手工验证场景。

| 原行与标题 | 行为规格及场景 | 专题章节 | 核对依据 |
| --- | --- | --- | --- |
| 60 渐进推荐 | 推荐 · 渐进搜索与快搜、进展超时与中断、候选顺序与停一手 | 请求与预算、搜索生命周期 | `hints.py`、`katago.py`、`test_single_continuous_search_and_final_cache` |
| 70 推荐选点与色阶 | 推荐 · 候选顺序与停一手，评级 · 两项损失共同分档 | 候选与实战 | `board.ts`、`hint-style.ts`、`test_stream_and_live_hint_offer_five_candidates_without_padding` |
| 71 统一评级 | 评级 · 一选身份与比较基准、两项损失共同分档 | 视角与时点 | `move-grade.ts`、`hints.test.mjs` 的边界、极值、旧缓存用例 |
| 73 上一手评价 | 评级 · 上一手的时点与补算 | 前后局面 | `hint-history.ts`、`hint-panel.ts`、`hints.test.mjs` 的前缀与整谱复用用例 |
| 74 上一手快搜 | 评级 · 中途开启推荐、从原谱点击一选试下 | 前后局面 | `HintService.previous`、`test_previous_hint_is_read_only_and_keeps_the_opening`、`hints.test.mjs` 的旧服务和接管用例 |
| 75 胜率变化 | 评级 · 胜率变化按同一落子方计算，变化图 · 只读预览与冻结 | 视角与时点、只读推演 | `winrateChange`、`test_top_pass_winrate_is_distinct_from_root`、`hints.test.mjs` |
| 77 只读变化图 | 变化图 · 来源及首手校验、主线续算和编号 | 只读推演 | `VariationReq`、`test_pv_uses_coordinates_instead_of_visit_counts` |
| 79 变化图隔离 | 变化图 · 只读预览与冻结、预览导航与退出 | 只读推演 | `variations.py`、`hint-panel.ts`、`test_preview_full_pv_has_no_search_or_side_effects` |
| 81 复盘实战下一手 | 推荐 · 复盘实战下一手，变化图 · 原谱有后续着手 | 候选与实战、前后局面 | `review.ts` 的 `playedMove` 与 `evaluateNext`、`board.ts`、中英文 README 的实战行说明 |
| 82 实战评价与复盘 | 评级 · 复盘两栏的评价一致、一选身份与比较基准 | 视角与时点、前后局面 | `_review_pick`、`renderMoveInfo`、`test_review_keeps_top_pick_pair_in_live_progress_and_saved_analysis` |
| 83 实战变化校验 | 变化图 · 来源及首手校验、原谱有后续着手 | 只读推演 | `hint_variation`、`test_played_variation_preserves_recorded_color_and_capture`、`test_played_pass_uses_original_move_then_ai_replies` |
| 85 推荐开启反馈与在途共享 | 推荐 · 开启反馈与可用回合、两个订阅者查看同一局面 | 搜索生命周期、回归检查 | `play.ts`、`hint-panel.ts`、`test_duplicate_requests_share_one_search_until_last_disconnect` |
| 87 推荐取消/预算/缓存 | 推荐 · 进展超时与中断、共享、取消与复用 | 请求与预算、搜索生命周期、缓存边界 | `api.ts`、`hints.py`、`test_game_mutation_terminates_hint_before_handler_returns`、`test_cancelled_start_waiter_does_not_orphan_engine` |
| 111 复盘推荐 | 推荐 · 带摆子的复盘起点、相同手数的不同局面 | 请求与预算、缓存边界 | `main.py`、`test_review_hint_uses_prefix_size_komi_and_cache`、`test_setup_review_hints_takeover_capture_and_undo` |
| 125 形势判断与推荐并行 | 形势 · 四项要求，含黑白阈值、换手、迟到响应与死子编号 | 归属与点目 | `board.ts`、`auto_scoring`、`test_territory_finishes_while_hint_keeps_running`、`test_engine_has_parallel_slots_for_hints_and_territory` |

## 交叉约束与保留位置

- 第 7–16 行的同步规则和工作流由根文件、两份 README 及 `openspec/config.yaml` 一起调整。旧规则要求每次修改三份文档，现按已确认的决定改为每次核查、按影响更新。新增按任务必读索引。
- 第 58、95 行的局面身份和异步隔离仍可从根文件找到，专题补充缓存和旧请求的边界。第 111 行关于 `size`、`komi` 的要求在根文件保留醒目提醒。
- 第 97、98 行的进程行上限和 Windows 事件循环约束留在根文件。第 100 行保留黑方视角与缓存兼容警示，排错细节见专题「视角与时点」。
- 第 68、107–110、114–116、121、123 行仍管最近落子、下载回调、点目、接管、整谱曲线和特殊开局。本批只说明这些功能与实时分析的接口。

## 核对中的差异与待确认项

| 观察 | 处理 |
| --- | --- |
| 旧文说达到上限才缓存，实际 `_HintSearch.publish(done=True)` 将正常收尾标为 `visits`。请求为并行线程预留余量，`remember` 不要求计数等于 100,000 | 规格写正常收尾，专题区分预算与实际计数。没有改变搜索策略 |
| 第 81 行对实战估计的简述漏了停一手专用分支。`playedMove` 在两项停着估计都完整且颜色一致时优先使用它们 | 以实现和第 82 行交叉核对，补全来源优先级 |
| 「来源已变化」并不意味着可以识别所有原地改谱或请求抵达前的同手数重下。复盘请求未携带文件版本，实战变化只核验下一手，服务端不证明后续每一手均来自 AI | 明列当前校验范围。是否新增版本字段留待独立决策，本批不改协议 |
| 产品评审记录了关闭分析后旧胜率仍留在右栏，以及试下可能覆盖未完局 | 这两项风险未写成应保持的行为。只读预览与接管分开，未来修复另行讨论 |

## 首批验收记录

2026-12-19 在 Windows 工作区核对。根文件从 40,951 字节减至 29,002 字节，减少 11,949 字节（29.2%），距 32 KiB 还有 3,766 字节。15 个迁出段落均能按原行号和标题查到去向。后续批次的 16 KB、12 KB 目标尚未执行。

| 检查 | 结果 |
| --- | --- |
| 规格同步 | 推荐 6 条要求、15 个场景，评级 5 条、9 个，变化图 4 条、7 个，形势 4 条、7 个。四份主规格的目的和要求正文与增量一致 |
| 索引和路径 | 四条任务入口均能定位正式规格。核对根指引、两份 README、技术专题与本次变更内的相对链接及章节锚点 |
| 文档规则 | 重新读取 OpenSpec 任务指令，确认每次检查、按影响更新的规则已生效 |
| 后端 | 在 `backend/` 执行 `uv run --no-sync pytest -q`，316 项通过。4 条告警来自 FastAPI 的 `on_event` 弃用提示 |
| 前端 | 在 `frontend/` 执行 `npm test`，11 项通过。本地 `tsc --noEmit` 通过 |
| 边界 | 仅改文档与 OpenSpec。界面呈现依据源码、双语文档和已有走查核对，本批未重新进行浏览器或真实引擎测试 |
