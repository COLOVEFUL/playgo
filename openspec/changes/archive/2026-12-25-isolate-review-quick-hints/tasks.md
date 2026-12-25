# Tasks

## 1. 锁定后端行为和请求契约

- [x] 1.1 在 `backend/tests/test_review.py` 复用临时棋谱与可控引擎，构造 `B[dd]`、`B[ee]` 同路径同长度且 mtime 相同的两谱。先证明旧实现对第二谱错误返回 0.71，再断言修复后按 0.71、0.42、0.42 返回、累计两次查询。保留原测试的同版本复用和真实开局断言。
- [x] 1.2 为 `GET /api/review/hint` 增加必填版本和带版本的成功响应。在隔离 ASGI 测试中断言参数缺失 422、空版本或过期及越界 409、缺失文件 404、损坏棋谱 400，无效请求均不调用引擎。核对 OpenAPI 必填项和真实 JSON。
- [x] 1.3 实现按规范路径、版本、前缀、实例和预算隔离的缓存与终检。用受控异步事件覆盖等待启动、搜索中换谱、删除、损坏、切引擎、失败重试、调用取消和旧结果晚到。验证 B 完成后 A 仍不能覆写 B，65 个不同键能淘汰最久未用的条目，旧实例释放后不复用。
- [x] 1.4 更新 `docs/engineering/ai-analysis.md` 请求与缓存表，以及 `AGENTS.md` 的跨端版本约束。逐项与真实响应核对，并在根目录用 `(Get-Item -LiteralPath AGENTS.md).Length` 检查目标大小。对后端运行 `uv run pytest tests/test_review.py tests/test_hints.py tests/test_engine_packages.py`。

## 2. 两个页面补算入口共用接纳规则

- [x] 2.1 给 `frontend/src/types.ts` 增加单次复盘快搜专用返回类型。实现版本化请求和响应校验，在 `frontend/tests/hints.test.mjs` 更新原有缺版本的导航替身，新增版本缺失、手数错、行棋方错、无效数值、已取消、特殊字符文件名用例，通过 `npm test`。
- [x] 2.2 接入 `hint-history.ts` 的 N−1 和 `screens/review.ts` 的 N+1。用模拟响应断言两个方向各至多一次，已有报告先用，第 0 手和谱尾不越界，白先、停着和 0 点正确。拒收的补算不能进入历史、试下、评级或预览，重连与换语言后仍成立。
- [x] 2.3 在两份词典和页面处理缺失及过期提示，沿用 `record.stale`。补齐双语 README 关于换谱重新打开和补算缺失的说明。于隔离页面分别检查中英文，确认不会自动移动游标，不用 50% 或 0 补空白，执行 `npx tsc --noEmit`。

## 3. 端到端验证与交付

- [x] 3.1 扩充 `frontend/tests/recovery_browser.py`。两个页面共用独立服务和临时目录，固定推荐首报、暂停整谱、只替换引擎分析函数，走真实快搜 HTTP 路由。确认 D6 对应 71.0%，B 版 E5 对应 42.0%，A 页重新请求冲突后仍能回放。检查无旧评级、原谱未被程序改写、后台棋局和恢复位不变。
- [x] 3.2 记录 60 手样谱和接近 2 MiB 的合法长注释样谱各 30 次命中耗时、引擎查询数、当前服务响应及测试环境。比较变更前后，命中不重复搜索。若慢读阻塞会话请求，先把阻塞操作移出主循环并复测。
- [x] 3.3 后端运行 `uv run pytest`、`uv run ruff check .`、`uv run ty check src`。前端在独立工作副本运行 `npm test`、`npm run build`、`npm run test:recovery`。根目录运行 `openspec validate --all --strict`。记录结果并核对无用户棋谱、引擎和打包产物进入变更。
- [x] 3.4 准备独立验收所需的合成输入及可复跑入口，逐项标出九个规格场景对应的测试或操作步骤。核对样例不依赖个人棋谱、旧验收报告或自测结论。

## Workflow follow-up

- 实施完成后按项目要求新建隔离上下文独立执行 `$openspec-verify-change isolate-review-quick-hints`，报告逐项核对九个场景和任务。发现问题后修复并另起上下文复验。
- 独立验收通过后方可同步 `ai-hints` 正式规格和归档。未取得报告时注明「未独立验证」，保留变更。
- 归档后复查正式规格、双语说明和严格校验结果。
