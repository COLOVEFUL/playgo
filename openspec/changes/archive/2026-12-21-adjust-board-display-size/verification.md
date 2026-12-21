# Verification Report · adjust-board-display-size

2026-12-21，3/3 项任务完成，1 条新增要求、4 个场景均有实现和验证。没有待修复的阻塞项。

## Completeness

| 场景 | 代码位置 | 覆盖 |
| --- | --- | --- |
| 调整与还原 | `frontend/src/board-scale.ts:20-110`、`style.css:113-139`、`board.ts:99-118` | `frontend/tests/recovery_browser.py` 的 `board_size`、`trial_start`。独立测量方形画布、实际交叉点和后端着法，覆盖点目与真实推荐 |
| 键盘和窄窗 | `board-scale.css`、`layout.css:196-225`、`review.css:93-139`、`hint-panel.ts:397-410` | `board_size` 覆盖低高度横屏、收起和焦点，`variation_size` 覆盖变化图、原谱和恢复方向键 |
| 记忆与窗口变化 | `board-scale.ts:5-48`、`main.ts:52-60`、中英文词典 | `frontend/tests/hints.test.mjs:15-22` 覆盖档位和异常输入，`board_size` 覆盖语言、刷新、变更窗口和清除偏好。Edge 实测禁止存储 |
| 原位重下和双盘 | `practice.ts:168-211`、`practice-lines.ts:64-67`、`practice.css:80-119` | `practice_review` 和 `paired_review` 核对原位重绘、双盘等大、步数不变和退出后保留最新选择 |

## Correctness

- 前端 `npm run build`、`npm test`（21 项）、`npm run test:recovery`（18 组通过输出）成功。浏览器回归使用临时目录，包含预期的引擎缺失、存储写入失败及恢复场景。
- 对局和复盘各测 21 种窗口，从 320×568、568×320 至 3840×2160。逐一比较默认、最大、最小、还原，检查正方形、横向溢出和工具栏交叠。修正窄屏顶栏挤占与低高度横屏余量。启用滚动条复测双盘，320×568 窗口最大档不再横向溢出。
- [独立验收](independent-verify.md)使用不同浏览器、独立的测试脚本和真实 CPU 引擎。5 组窗口与路数组合，后端 25/25 次落点符合实际像素交叉点。截图使用隔离对局。
- 后端 `uv run --no-sync pytest -q` 426 项通过，4 条已存在的 FastAPI 生命周期弃用警告。未修改后端。
- `openspec validate --all --strict` 归档前 18 项通过。`git diff --check` 通过。

## Coherence

保留自适应基准，按相对档位重排实际容器。调整不重开棋局，不改变路数、计时规则、棋具设置、分析协议或保存格式。重下对齐原谱，双盘按各自可用宽度计算。中英文 README、工程说明和规格索引已同步。窗口余量决定放大幅度，极短横屏的盘下操作区和双盘比较允许纵向滚动。
