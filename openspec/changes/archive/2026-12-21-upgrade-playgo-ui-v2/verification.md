# Verification Report · upgrade-playgo-ui-v2

2026 年 12 月 21 日　spec-driven

## Summary

| 维度 | 结果 |
| --- | --- |
| 完整性 | 4/4 项任务，4 份增量规格，3 项新增和 3 项修订要求，无移除或改名 |
| 正确性 | 6/6 项要求，核查 14 个场景。中英文桌面、横向小窗、窄屏、离线失败和真实 CPU 分析均有验证 |
| 一致性 | 沿用现有三屏、独立题面、版本保护与消息协议。棋具在本机应用，预览不会提交落子，双盘只在主动打开时发起两条推演 |

[对局](screens/play.jpg)　[棋具](screens/kit.jpg)　[复盘推荐](screens/hints.jpg)　[遮答案重下](screens/ask.jpg)　[揭晓](screens/revealed.jpg)　[双盘](screens/pair.jpg)　[窄屏切线](screens/mobile.jpg)

## Requirements and scenarios

| 要求 | 代码位置 | 验证 |
| --- | --- | --- |
| 棋盘优先的界面 | `frontend/src/screens/play.ts:43,447,678`、`frontend/src/screens/review.ts:98,696`、`frontend/src/review.css` | 切换视口和语言，桌面五候选加实战与三题，窄屏预览和原位重下。无分析时收起空趋势。开关推荐不移动桌面盘面，本手留在右上。390 宽可直接重下 |
| 棋桌与棋谱库 | `frontend/src/screens/menu.ts:65,171,403,741` | 暂存正式局、当前和上次试下、复盘游标同屏，进入独立棋谱库再回棋桌。检查计时中入口、9 路预设、局面冲突和取消 |
| 本机棋具偏好 | `frontend/src/kit.ts:15-38`、`frontend/src/kit-picker.ts:36`、`frontend/src/board-art.ts:38,110,159` | 实际预览 80 种组合的像素采样各异。应用、刷新、取消、还原，非法值回退和禁止存储下本页应用。13 路四角有子时切预设、推荐、形势和点目，着手历史保持一致 |
| 复盘实战下一手 | `frontend/src/screens/review.ts:543`、`frontend/src/hint-panel.ts:164,226`、`frontend/src/board.ts:432` | 受控流核对 A9 零点重合及来源、候选外实战、停一手、谱尾和窄窗只读退出。另以真实引擎查看整谱估计与实时推荐并存 |
| 两项损失共同分档 | `frontend/src/hint-style.ts:59`、`frontend/src/board-art.ts:159`、`frontend/tests/hints.test.mjs:382` | 胜率与损目边界、达到极值的胜率、色阶线性归一与原绿透明度。保留引擎原始顺序、双环和同点标记 |
| 原位重下与双线对照 | `frontend/src/practice.ts:145-339`、`frontend/src/practice-lines.ts:14-130`、`frontend/tests/recovery_browser.py:529,583` | 按下题、落子、停着和揭晓路径检查隔离。双请求同一版本、预算与题面，长度不同取公共上限，失败保留退出，取消信号阻止旧响应。真实引擎逐步看线，手机同位切线保留步数 |

## Integration checks

- 前端 `npm run build` 通过，`npm test` 19 项通过，`npm run test:recovery` 16 组通过。后端 `uv run --no-sync pytest -q` 426 项通过，原有 FastAPI 生命周期弃用警告 4 条。故障注入有预期的无引擎和写入失败日志。部分 Windows 临时实例关闭时出现连接重置及退出超时日志，测试进程正常结束。
- Chromium 对 320、390、768、901、1024、1093、1280、1366、1440、1920 像素宽的十个视口、两种语言和 11 个画面共 220 组检查。未发现横向溢出或页面脚本异常。原谱与独立练习画布的坐标和边长一致，1366 × 768 下均为 (378, 78)，边长 610 像素。短窗口和手机的开局表单、较长对照或分析区允许纵向滚动。
- 隔离服务使用自编 60 手样谱及对应整谱快照，KataGo v1.19.0 CPU Eigen、B10，整谱每局面 160 次，真实推荐渐进搜索，变化续算 80 次。截图读数仅作样例。另在 1.25 倍像素比下检查长名称、停着和只读预览，样谱内容未变。
- 生产构建与隔离验证使用相同的 `index-3sDK3B2x.js` 和 `index-CFj_bFId.css`。8900 服务返回的入口和资源与本机文件逐字节一致。实际服务仅打开棋桌及棋具窗口后取消，未发送写入请求，暂存的正式棋及两盘试下摘要未变。
- `openspec validate --all --strict` 通过。根指引 11,965 字节，`git diff --check` 通过。

## Issues by priority

CRITICAL 0，WARNING 0，SUGGESTION 0。修复了英文五候选下的侧栏溢出、横竖屏切换时双盘与原层叠显、无数据趋势空图和窄窗棋具选项不可同屏查看的问题。

## Final assessment

实现检查通过，可同步规格和归档。未做真人辨认速度、疲劳度或长期使用研究。没有使用用户的 GPU 实战局做换局测试。
