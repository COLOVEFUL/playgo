# Verification Report · refine-review-curve-layout

## Completeness

3/3 项任务完成。提案涉及 `interface-navigation` 的 1 条新增要求、3 个场景，均已核对。没有待处理的阻塞项。

## Correctness

| 场景 | 实现和证据 |
| --- | --- |
| 调整桌面窗口和棋盘大小 | `frontend/src/review.css:27-36,68-115` 限制图高，增加高窗口下的读数间距。`frontend/src/screens/review.ts:731-738` 将评级和手数放在一起换行。中英文实测覆盖目标窗口和棋盘大小调整 |
| 充分显示全部关键手 | `frontend/src/review.css:68-80` 给精选保留三行，全部清单使用余下空间并局部滚动。固定六题和真实整谱的 47 题分别验证短清单和长清单。未改动选题、排序或练习流程 |
| 点击曲线和切换布局 | `frontend/tests/recovery_browser.py:519-588` 检查图高、界面切换和起止手数。`review_panes` 同时检查双语五候选及重算入口。[独立验收](independent-verify.md)用四种窗口完成 12 次手数和游标像素核对 |

- 回归先在原布局失败，1366×768 窗口下固定样谱的绘图区实测 152.53 像素。调整后命中 120 像素。补充 1280×821 的小数像素边界回归，确认第三行可见。
- `npm run build`、`npm test`（21 项）、`npm run test:recovery`（19 组）通过。后端 `uv run --no-sync pytest -q` 426 项通过，4 条既有 FastAPI 生命周期弃用提示。
- 浏览器回归按设计覆盖无引擎和写入故障。临时实例退出时偶有 Windows 10054 连接断开日志，最终独立验收无页面异常。
- `openspec validate --all --strict` 归档前 18 项通过，`git diff --check` 通过。

## Coherence

保留既有黑方胜率、完整手数域、画布重绘和点击逻辑。未调整实战实时趋势、棋盘档位和后端。中英文 README 已同步。极短桌面窗口保留右栏纵向滚动以容纳模型说明。旧浏览器不支持 CSS 取整时仍有高度限制，列表末端可能出现部分行。
