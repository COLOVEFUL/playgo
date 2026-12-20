# 对局、棋谱与试下迁移对照表

2026-12-19 从首批迁移后的工作区开始，基线为 UTF-8、CRLF、29,002 字节。技术专题位于 `docs/engineering/`，下文的对局和棋谱分别指 `game-state.md`、`record-compatibility.md`。

按迁移前根文件的行号和标题检索。下表关联本批增量，后续修改以根文件索引中的正式规格为准。

| 原行与标题 | 行为归属 | 技术专题与核对依据 |
| --- | --- | --- |
| 62 职责分层 | [go-rules](specs/go-rules/spec.md) | 对局 · 合法性与回退、时钟与点目。另见 game-session、time-control、scoring 及试下的继承与存谱约定 |
| 63 AI 行棋竞态防护 | [game-session](specs/game-session/spec.md) | 对局 · 会话与路数。`main.py` 的 `_ai_move` 在等待后复查会话与回合 |
| 69 新对局路数 | [game-session](specs/game-session/spec.md) | 对局 · 会话与路数。`test_board_sizes.py` 的严格整数、无效开局保护和 AI 首手用例 |
| 70 棋盘几何与点目 | [game-session](specs/game-session/spec.md) | 对局 · 会话与路数、时钟与点目。`board.ts` 的星位、坐标和 `play.ts` 右栏切换 |
| 73 最近落子 | [game-session](specs/game-session/spec.md) | 对局 · 会话与路数。`hint-panel.ts` 的共享偏好与 `GoBoard.setHistory` |
| 75 对局页的路由约束 | [game-session](specs/game-session/spec.md) | 对局 · 复盘接管与菜单。`applyState`、`deactivatePlay` 对后台状态的处理 |
| 77 菜单恢复入口 | [game-session](specs/game-session/spec.md) | 对局 · 复盘接管与菜单。`showScreen`、`refreshMenu` 与 `currentReview`，复盘游标另见 game-review |
| 79 试下悔棋 | [trial-play](specs/trial-play/spec.md) | 对局 · 合法性与回退。`test_game.py` 覆盖停着、提子与点 0，另核对旧后端补退与只读 Ctrl+Z |
| 81 复盘往返与异步隔离 | [trial-play](specs/trial-play/spec.md) | 对局 · 复盘接管与菜单。`test_repeated_takeovers_have_different_game_ids` 与 `test_inflight_analysis_keeps_original_position_and_does_not_cache` |
| 94 死活判定 | [scoring](specs/scoring/spec.md) | 对局 · 时钟与点目。`auto_scoring` 与 `Board.score`，预览阈值继承首批形势规格 |
| 95 停一手与点目 | [scoring](specs/scoring/spec.md) | 对局 · 时钟与点目。`test_pass_then_scoring_flow`、`test_pass_scoring_resume_keeps_passes`、`test_takeover_passes_allow_play_until_manual_scoring` |
| 96 复盘点击试下 | [trial-play](specs/trial-play/spec.md) | 对局 · 复盘接管与菜单。`test_takeover_plays_clicked_move_once` 和 `test_invalid_takeover_keeps_current_game_and_ai` |
| 99 自动整谱复盘与实时推荐独立 | [game-review](specs/game-review/spec.md) | 棋谱 · 分析与缓存。`test_review_budget_prefixes_and_progressive_curve`、`test_review_duplicate_request_restores_progress_without_duplicate_search`、`test_review_interruption_keeps_previous_saved_curve` |
| 101 复盘曲线尺寸与点击坐标 | [game-review](specs/game-review/spec.md) | 棋谱 · 曲线与回归。`review.ts` 的 `drawCurve`、点击反算、`style.css` 的曲线和菜单布局 |
| 103 本地棋谱导入 | [game-records](specs/game-records/spec.md) | 棋谱 · 库内文件与导入。`test_record_import.py` 验证分块上限、原件保留、失败不写入、对局不变 |
| 104 格式转换 | [game-records](specs/game-records/spec.md) | 棋谱 · 格式转换。`test_convert_other_formats` 和 `test_invalid_conversions_write_nothing` |
| 105 SGF 兼容性 | [game-records](specs/game-records/spec.md) | 棋谱 · SGF 解析。`test_sgf.py` 与 `test_record_import.py` 的编码、属性、主线和贴目用例 |
| 106 第 0 手与接管 | [game-records](specs/game-records/spec.md) | 棋谱 · SGF 解析。`test_opening_setup_rectangle_and_player_to_move` 与 `test_setup_review_hints_takeover_capture_and_undo` |
| 108 复盘缓存与升级 | [game-review](specs/game-review/spec.md) | 棋谱 · 分析与缓存。`test_fox_review_does_not_reuse_old_komi`、`test_review_reuses_sufficient_cache_and_upgrades_old_results` |

## 交叉核对和范围

- 时钟的独立入口见 [用时](specs/time-control/spec.md)。依据 `test_byo_period_refreshes_each_turn`、`test_byo_multi_periods_in_one_turn` 和 `test_resume_not_charged_clock`。同回合多扣是连续时钟检查的结果，不承诺一次延迟回调结算多个周期。
- 旧文及源码注释称「位置超级劫」。实际 `Board._pos_keys` 同时含棋盘和下一行棋方。规格与两份 README 按判定条件描述，未改规则代码或宣称遵循其他规则集。
- 「校验完整树」指树结构，逐手重放限所取主线。旧缓存允许展示和可跳过重算是两种条件。试下不存谱，成功接管会替换活动棋局，菜单恢复游标不等于保存未完局。
- 新增的冲突确认、暂存、暂停续算等仍为提案。计分分差与中文胜差标签的差异保留在技术专题，未把误标写成要求。
- 第 9、15–22 行的目标和阅读索引更新，新增七项入口。单实例、异步隔离、路数与试下警示保留在根文件。

## 验收依据

根文件 29,002 → 18,588 字节。后端在 `backend/` 使用 `uv run --no-sync pytest -q`，对局、规则与路数三份测试共 62 项通过，导入、SGF、复盘、推荐和变化图五份测试共 163 项通过。前端 `npm test` 11 项通过，`tsc --noEmit` 通过。界面行为按代码和已有文档核对，本批没有启动浏览器或真实引擎。
