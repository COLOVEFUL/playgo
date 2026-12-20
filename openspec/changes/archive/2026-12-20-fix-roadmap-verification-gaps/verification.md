# Verification Report · fix-roadmap-verification-gaps

2026-12-20 · spec-driven · **通过**。五个产品模块分别复审后，原 13 项警告均已关闭。新增的原始引擎响应、归属取整、试下来源三个边界也已实测。参见[独立审查与复验对照](../../../verification/2026-12-20-roadmap/README.md)。

## Summary

| 维度 | 结果 |
| --- | --- |
| Completeness | 提案、设计、6 份增量与 6/6 项任务齐全。5 项 ADDED、1 项 MODIFIED 均有实现，无删除或重命名。 |
| Correctness | 6 份增量共 12 个场景通过。五项原变更共 14 项要求、18 个场景已分别核查。重复覆盖的测试按单次运行计数。 |
| Coherence | 复用现有消息总线、文件版本、局面校验、错误码和双语词典。试下来源另存版本，不改变正式棋恢复文件格式。时间测量和故障注入均使用隔离实例。 |

## 逐项复验

| 任务和独立证据 | 复现与结论 | 关键实现和回归 |
| --- | --- | --- |
| 1.1 [P0-2 分析可信度](../../../verification/2026-12-20-roadmap/retest/p02.md) | 同一引擎重连后 30 visits 未覆盖 900 visits。黑 77% 到 70% 显示 −7.0 个百分点。实战和复盘切换语言保留已有推荐，原流继续更新。换引擎后旧值失效。2/2 关闭。 | `frontend/src/hint-history.ts:90`、`frontend/src/screens/play.ts:219`、`frontend/src/screens/review.ts:534`、`frontend/tests/hints.test.mjs:207` |
| 1.2 [P1-2 调度与发布](../../../verification/2026-12-20-roadmap/retest/p12.md) | 16 路混合别名重算、同名替换各只启动一个任务，完成各通知一次。缺失根胜率、非法落点、归属缺失或取整前越界均中止，断点只留正确前缀，旧缓存逐字节不变。跨进程续算只搜索剩余局面。3/3 关闭。 | `backend/src/playgo/main.py:1201`、`main.py:1307`、`katago.py:57`、`backend/tests/test_review.py:168`、`test_katago.py:108` |
| 1.3 [P1-1 关键手练习](../../../verification/2026-12-20-roadmap/retest/p11.md) | 相同预算重算得到不同一选。旧题仍可匹配时保留原评分和推演起点，替换后无法匹配时返回 409，提示重新选题。缺失或越界坐标不出题，0 点和停着均可用。2/2 关闭。 | `backend/src/playgo/practice.py:21`、`review_cache.py:39`、`frontend/src/key-moves.ts:14`、`frontend/src/practice.ts:128`、`frontend/tests/recovery_browser.py:328` |
| 1.4 [P0-3 棋谱库与试下](../../../verification/2026-12-20-roadmap/retest/p03.md) | 同名等长且保留修改时间的替换、旧游标及新标签页均核验内容版本。换谱从 0 手打开，删除隐藏入口，试下继续。无效缓存不显示已分析。索引持续不可写时保持告警，实际写入后消失。3/3 关闭。 | `backend/src/playgo/library.py`、`review_cache.py:80`、`game.py:114`、`frontend/src/screens/review.ts:423`、`backend/tests/test_library.py:102`、`frontend/tests/recovery_browser.py:473` |
| 1.5 [P1-3 界面](../../../verification/2026-12-20-roadmap/retest/p13.md) | 中英长窗 4/4 初始焦点可见。8/8 次取消二次保护后焦点回到外层「取消」，再按 Esc 回到原入口。两种语言的失败提示均能引导发出重算请求，服务接收。3/3 关闭。 | `frontend/src/main.ts:55`、`frontend/src/screens/menu.ts:493`、`frontend/src/locales/zh.ts:398`、`frontend/src/locales/en.ts:400`、`frontend/tests/recovery_browser.py:75` |

试下原有「改变手数后返回」场景保留。用自编 200 手谱，在第 42 手通过接口提交首手进入第 43 手，悔至 40 手。浏览器从对局页、无游标首页和终局弹层均返回第 42 手。原谱字节不变，未生成额外 SGF。独立的新标签页回归另验证了版本缺失、更新和删除。

## 集成验收 · 1.6

- 后端 `uv run --no-sync pytest -q` 通过 403 项。Ruff 检查通过，10 份相关 Python 文件格式合规。前端 `npm test` 通过 16 项，`npm run test:recovery` 通过 8 组。TypeScript 与 Vite 构建通过。生产入口、`index-BsHlCu8i.js`、`index-Vlq2Z7jz.css` 与最终实机副本逐字节一致。构建保留旧静态文件，未强制刷新现有页面。
- 最终独立实例使用 KataGo v1.19.0、Eigen、g170e-b10c128、160 visits。9 路 12 手样谱含停着，共写出 13 个局面，选出 3 道题。提交停着、打开实战和一选两条十手推演、重做、揭示、回到原手数均通过。正式棋 ID 和着手、自动保存、SGF、分析缓存均不变，页面异常为 0。
- 修复中间版本另在 19 路 60 手样谱复测暂停、仅看当前手、继续、选题和推演。每组 30 次，P95 取升序第 29 项，推荐首报空闲 293.7 ms、后台整谱 294.0 ms，缓存选题 74.0 ms、无缓存回放 68.8 ms。最后补充的原始字段校验和试下来源修复完成后，重新执行了上面的 9 路实机验收，未重复这四组计时。千谱热读和并发状态查询的独立复测见 P0-3 报告。
- 主目录在归档前执行 `openspec validate --all --strict` 通过 18/18。各副本同时包含原变更与修复变更，对应 19/19。已检查两份 README、AGENTS.md、工程专题及产品方案，保留初审原文及历史归档。

## Issues by Priority

| 等级 | 本轮遗留 |
| --- | --- |
| CRITICAL | 0 |
| WARNING | 0 |
| SUGGESTION | 0 |

## 验证边界

使用临时服务和自编棋谱。断网、损坏响应、异常写入等用可控条件复现。125% 缩放使用等效视口和 DPR 1.25，未操作系统缩放。另有测试专门在未安装引擎的副本验证失败指引，重试 HTTP 200 只证明请求被接收。个别 Windows 测试服务退出时出现连接重置或等待超时日志，相关脚本成功退出。未复测 GPU、真人试用或棋力提升。

后端原有 FastAPI `on_event` 弃用提示仍在，pytest 共 4 条，独立 `ty check` 仅报告两处弃用并返回非零。它们与本轮产品行为检查分开记录。本次没有改动现有服务生命周期，也没有对运行中的用户服务发起写操作。

## Final Assessment

五项交付的独立复验与整体验收均通过，修复变更可同步正式规格并归档。
