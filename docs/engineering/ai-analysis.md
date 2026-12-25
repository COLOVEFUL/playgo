# AI 分析开发与排错

从根目录 `AGENTS.md` 的任务索引进入。改行为先读对应规格，查协议、竞态和渲染时再按下表定位。下文的规格及前端源码链接适用于源码仓库，离线发行包只带构建后的前端。

| 问题 | 行为规格 | 本文入口 |
| --- | --- | --- |
| 搜索卡住、重复请求或换手后收到旧报告 | [AI 推荐](../../openspec/specs/ai-hints/spec.md) | [请求与预算](#请求与预算) · [搜索生命周期](#搜索生命周期) · [缓存边界](#缓存边界) |
| 评级、实战行、上一手、侧栏数字不一致 | [着手评级](../../openspec/specs/move-grading/spec.md) | [视角与时点](#视角与时点) · [前后局面](#前后局面) · [候选与实战](#候选与实战) |
| 变化图中的颜色、提子或步数异常 | [变化图](../../openspec/specs/variations/spec.md) | [只读推演](#只读推演) |
| 推荐与形势双开、疑似死子显示 | [形势判断](../../openspec/specs/territory-estimation/spec.md) | [归属与点目](#归属与点目) |

## 请求与预算

对局分析接口见 [api/analysis.py](../../backend/src/playgo/api/analysis.py)，预算集中在 [settings.py](../../backend/src/playgo/settings.py)。以下 N 为已落子手数，含停一手。

| 请求 | 局面与返回 |
| --- | --- |
| `GET /api/game/hint/stream` | 当前对局或试下，NDJSON 渐进推荐 |
| `GET /api/review/hint/stream?file=…&moves=N&record_version=…` | 棋谱前 N 手，NDJSON 渐进推荐 |
| `GET /api/game/hint` | 对局单次 JSON 快搜，GPU 200、CPU 80 visits |
| `GET /api/review/hint?file=…&moves=N&record_version=…` | 原谱单次 JSON 快搜，预算同上。必传打开详情时的内容版本，成功返回实际 `record_version`、`move_count`、`to_play` 和分析。`Cache-Control: no-store` |
| `GET /api/game/hint?previous=true` | 只读补算落子前的局面，返回 N−1 手，空盘或局面失效时返回 null |
| `GET /api/game/territory` | 独立 JSON 形势，GPU 120、CPU 60 visits |
| `POST /api/hint/variation` | NDJSON 只读推演，已有主线不足才续算 |

推荐流的 `Content-Type` 为 `application/x-ndjson`。每行独立携带完整报告，按换行拆包，不能假定网络分块与行对齐。WebSocket 用于对局、引擎和整谱进度等事件。协议变动时对照 [types.ts](../../frontend/src/types.ts) 与 [api.ts](../../frontend/src/api.ts)。

- 原谱单次快搜缺参、手数类型不合法返回 422。对有效原谱，版本为空、版本不符或手数超出 0 至谱尾返回 409 `record.stale`，不截断。不存在或越界路径返回 404，内容损坏返回 400。引擎故障或实例被替换返回 503。原谱实时推荐和变化图也必须传入详情的内容版本。
- JSON 与推荐流都有 `move_count`、`to_play`、`winrate_black`、`score_lead_black`、`moves`、`recommend_pass` 及停着自身的 `pass_winrate_black`、`pass_score_lead_black`。候选包含 `point`、`order`、两项估计和 `pv`。
- 推荐流另带 `ownership`、`visits`、`budget_visits`、`ai_visits`、`thinking` 与 `stop_reason`。深化期间原因为 null，正常收尾为 `visits`，无进展为 `idle`，出错为 `error`。后两者在来源仍有效时保留最近结果。谱源或实例失效时发送结构化错误，同时取消前后补算并撤下实时估值。首报前出错或超时时发 `{"error":{"code":…,"args":…}}`。
- `budget_visits` 是应用给 CPU、GPU 设置的同一上限 `ENGINE_MAX_VISITS=100000`。启动和查询共用上限。查询的 `maxVisits` 最多取上限减 `num_threads`，为并行收尾留空间。判断超过最强对局档看实际 `visits > ai_visits`，不以标称预算或最大胜率判定。

## 搜索生命周期

[HintService](../../backend/src/playgo/hints.py) 对同一搜索直接调用 [KataGoEngine.analyze](../../backend/src/playgo/katago.py)。`reportDuringSearchEvery=0.25` 在同一棵树上连续报告，`timeout=None` 取消 Python 总时限，`maxTime=1e20` 避免配置文件截断搜索。此路径不走重启自愈。设计参考本机 Just Go 日志中的连续 `kata-analyze`，实现使用 [KataGo Analysis Engine 协议](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md)，未复制 Just Go 代码。

| 层级 | 首批等待 | 首批以后 | 关键条件 |
| --- | --- | --- | --- |
| 服务端 | 30 秒，含引擎启动与排队 | 15 秒 | 仅正向增长续期。零值、相同及回退报告不续期，回退报告丢弃 |
| 浏览器 | 32 秒 | 17 秒 | `streamHint` 用 `AbortController` 做网络兜底，只有 visits 增长才续期，主动取消不报超时 |

1. **前端。** [play.ts](../../frontend/src/screens/play.ts) 按完整局面去重，确认仍在对局页、轮到玩家且手数相符。[review.ts](../../frontend/src/screens/review.ts) 同时核对请求序号、文件、游标、`move_count` 和取消信号。关闭推荐、离屏或导航时停止原订阅。开关用 `aria-pressed`，推荐区用 `aria-busy`，等待回合、空候选、错误和切语言时应有对应反馈。
2. **共享。** `_running` 按完整键持有一项 `_HintSearch`。新订阅者先取已有进度，独立容量 1 队列只保留最新报告，慢订阅者不阻塞别人。最后一个订阅者退出才停止有效搜索。等待时每隔至多 0.25 秒校验局面与引擎实例。
3. **变更。** 成功落子（含 AI）、停一手、悔棋、新局、接管、点目、认输或超时之后，服务端先 `await cancel_stale()`，通过查询清理写出 KataGo `terminate`，再广播或调度。不等引擎确认，不依赖浏览器断开。拒绝的落子不应取消仍有效的推荐。
   若旧推荐在首报前被取消，浏览器可能先读到空流，再收到新棋盘。仅在对局推荐流正常结束且没有报告时，前端用 `/api/state` 核对对局、状态、轮次和完整着法。过期请求静默结束，仍是当前局面则提示失败。快照不更新棋盘，仍由 WebSocket 通知触发新推荐。
4. **切换。** 显式切换、成功下载后的重启和退出走 `cancel_all()`。引擎启动的创建者和等待者都以 `asyncio.shield` 等待，启动真正结束才清理 `_starting`，避免取消一次等待就留下半启动进程。收到 `engine_restarted` 清掉实时结果。引擎就绪晚于首报期限时，只为当前仍开启、无结果且无在途请求的局面补发推荐。

## 缓存边界

| 用途 | 身份及失效条件 |
| --- | --- |
| 推荐流 | 引擎实例、来源（对局 UUID 或棋谱规范路径与内容版本）、完整着法、行棋方、尺寸、贴目、开局摆子与预算。最多 64 项 LRU，正常收尾才复用。取消、无进展和异常不写入 |
| 单次对局快搜与形势 | `_hint_cache` 与 `_terr_cache` 分开，按完整着法区分。等待前捕获会话、手数与轮次，完成后核对会话和着法，旧回复不写入新对局缓存 |
| 单次复盘快搜 | [ReviewQuickCache](../../backend/src/playgo/review_quick.py) 按实际引擎实例分区，键为规范路径、内容摘要、N 与预算，最多 64 项 LRU。命中也要重新核对源文件。最后一次等待后再确认实例、退出状态和预算，成功才更新缓存 |
| 上一手估计 | 前端只留最近 32 个已接纳的局面。对局 ID 或棋谱版本、先手和摆子，再加尺寸、贴目、完整颜色与落点前缀。普通同源重连保留较深报告，切换模型、后端或显式重启时清空。切换语言时用正在显示的同一份报告重绘。 |

## 视角与时点

官方配置自 v1.13 起使用 `reportAnalysisWinratesAs=BLACK`，启动参数显式固定它。`_normalize` 只映射 `rootInfo`、`moveInfos` 和归属。即使轮白，`winrate`、`scoreLead` 与 `ownership` 仍以黑方为准。`currentPlayer` 只核对轮次。重复翻转曾导致复盘曲线在 50% 附近锯齿振荡、白回合死活反转。冒烟测试选棋子本点验证归属，角部 2-2 点可能因预期点三三入侵被判给对方。

- [move-grade.ts](../../frontend/src/move-grade.ts) 的 `topPick` 与 `assessMove` 负责一选、评级和损失。首选停着用 null 区别于点 0。只有比较其他着手时才计算两项损失。先按落子方算，消除浮点边界误差，再按规格分档。损目导致更差评级时显示损目。等级仅供 PlayGo 参考。
- [hint-style.ts](../../frontend/src/hint-style.ts) 的 `sideWinrate` 和 `winrateChange` 处理展示。候选与实战下一手以 N 后根胜率为起点，上一手以 N−1 后为起点，先做差再保留一位小数。停着数值只取自身 `moveInfos`。相对一选的损失另用于评级和色阶。
- 整谱进度与缓存中的 `best` 成对保留 `point/winrate_black/score_lead_black`。`best:null` 表示没有一选，`best.point:null` 表示首选停着。缓存需有 `perspective:"black"` 且开局相符才可展示。复用时检查 `pick_version:2`，缺失的一选字段随旧缓存重算，合格旧曲线可暂显。

## 前后局面

| 查看第 N 手后 | 取值顺序和保护条件 |
| --- | --- |
| 上一手 `moves[N-1]` | [hint-history.ts](../../frontend/src/hint-history.ts) 先找行棋方匹配的前缀报告，再取整谱 N−1 的完整一选。首报后仍缺才并行补一次。N=0 隐藏，失败时仍可显示落子后胜率 |
| 对局补算 | `HintService.previous` 去掉末手，按末手颜色、原摆子、路数、贴目在同一引擎快搜。纳入两种取消，不重启或写入当前快搜缓存。旧服务忽略参数返回 N 时拒用 |
| 复盘与试下 | 复盘用 `/api/review/hint` 补 N−1，预期行棋方为第 N 手着手方。接管成功后 `carryReviewHints` 核对文件、尺寸、贴目、接管点和全前缀，只关联接管点与前一局面已存在的报告 |
| 实战下一手 `detail.moves[N]` | `playedMove` 优先用同色同点实时候选或成对的停着估计，随后用整谱 N+1，缺失才用本次导航唯一一次 N+1 快搜。沿用当前请求序号和取消信号，不覆盖 N 的推荐、归属或曲线 |

N−1 与 N+1 共同使用 [review-quick.ts](../../frontend/src/review-quick.ts)。N+1 预期轮到实战落子方的对方。两处都用原谱详情版本、手数、轮次、数值和当前请求核对结果。没有版本不请求，无法确认的补算不进历史、评级和推演。保留回放、实际落点和有独立依据的读数。

[HintPanel.onDisplay](../../frontend/src/hint-panel.ts) 将可见报告交给 `renderMoveInfo`。预览冻结当前根胜率、候选与主线，只补等待中的前局面或实战胜率、目差、估计来源及失败状态。开启推荐时左栏放推荐，右栏固定显示本手分析。关闭后本手读数改用整谱相邻局面，位置不变。实战行的来源指该着手的估值，比较基准仍取本次实时报告。

重下以独立棋盘对齐原谱，揭晓时仅标出选点。点「双盘对照」后，[practice-lines.ts](../../frontend/src/practice-lines.ts) 用同一题目的版本、模型、预算和 `basis` 启动实战和一选两条推演。每次只显示共同可用的步数，较短线路不补齐。退回单盘、换题或退出时一并取消两条请求。

[key-moves.ts](../../frontend/src/key-moves.ts) 的 `keyMoveChange` 按落子方调用 `winrateChange`，基准为题面前一局面的根估计，目标为实战落子后、个人选择或一选。损目仍取相对一选的 `pointLoss`。禁止把非负的 `winLoss` 当成带符号的胜率变化。无估值时不填零。

## 候选与实战

`HINT_MOVE_COUNT=5` 对齐 `HINT_LETTERS="ABCDE"`。引擎按 `order` 排序，停着单独保留。展示先看 `recommend_pass`，否则最多显示五个坐标点。仅一选落点画双金环。`hintWeight` 取胜率和目差两种归一损失的最大值，`board-art.ts` 在棋盘和列表共用同一套画笔。钴蓝、松青、藤紫使用不透明底色，墨字调整字色。棋盘与行悬停联动。

复盘的 `PlayedMove` 有独立按钮，手数用次要文字。独立落点使用朱红方标、中文「实」或英文 P。重合时只在候选字母下加点，单独实战行仍可启动变化预览。原谱停着只显示行，谱尾隐藏。实战行仍可在引擎首选停着时显示。

## 只读推演

- 推荐候选 `pv` 来自 `moveInfos.pv`，`pvVisits` 是访问次数。流式请求使用 `analysisPVLen=20`。按实际尺寸换算坐标，普通候选首项为该点，停着为 null。异常尾部截断，不能跳过一手导致黑白错位。
- `POST /api/hint/variation` 传 `game_id` 或 `file` 二选一，以及 `moves=N`、`pv`、`limit`。上限是首手之后的 10 或 20 手，默认 10，偏好键 `playgo.replies`。实战另传 `played:true`，只有该模式允许首手为 null。校验原谱下一手并取真实颜色，后续由客户端提交的候选主线或 AI 续算提供。
- 入流前检查对局 ID、状态、手数或棋谱范围，过期报 `variation.stale`。对局流开始后再核对会话和完整着法。对局预览携带 `position_id`，原谱预览与实战推演携带 `record_version`。
- [variations.py](../../backend/src/playgo/variations.py) 用独立棋盘重放开局和历史，以原劫历史校验。已有主线足够时零查询，否则同一引擎从末端续算，GPU 200／CPU 80 visits，每次查询超时 15 秒。每行 `{moves:[{color,point,captured}],done}` 给出含首手的完整前缀，流内错误为 `{error:{code,args}}`。
- [board.ts](../../frontend/src/board.ts) 用副本绘制。首手是字母或「实」／P，实战首手沿用普通末手圈。后续从 1 编号，停着计步，提子清标号。选中行、Esc、切换路线或页面等操作由 `HintPanel` 管理，切换语言时关闭旧面板。预览拦截 Ctrl+Z，箭头和滑块只改变预览。

## 归属与点目

同一进程 CPU、GPU 均用 `numAnalysisThreads=2`，使长推荐期间仍可查询形势。所有分析与行棋显式传实际 `size` 和 `komi`，取自 `g.board.size/g.cfg.komi` 或 `sgf.size/sgf.komi`。遗漏时默认 19 路、7.5 目，小棋盘的归属长度也会不符。

两个推荐流都把 `ownership` 保留三位小数，独立形势接口返回原精度。对局按完整局面复用，独立请求晚到时不能覆盖先到的流式归属。悔棋由 WS 新状态刷新。复盘优先用整谱当前手归属，尚未算到才取实时值。换手、换谱和引擎重启时丢弃旧实时值。

空点绝对值小于 0.12 时隐藏，推荐和实战点不叠色。对方方块画在预判死子上层，有落子编号时移至右下角。与 `SessionCoordinator.auto_scoring` 同用严格阈值，黑子低于 −0.25、白子高于 +0.25。阈值相同，流式显示与点目输入的精度和搜索预算可能不同。预览不改 `dead_stones`，点目继续使用叉号和手动改判。

## 回归检查

- 在 `backend/` 运行 `uv run pytest tests/test_hints.py tests/test_katago.py tests/test_variations.py tests/test_review.py`，覆盖共享、取消、预算、黑方视角、白先提子、实战停着、过期来源和缓存升级。
- 在 `frontend/` 运行 `npm test`，核对两色评级、目差边界、负零、旧服务与复盘接管。渲染回归另用隔离实例检查延迟首报、失败、双开、悬停、换线、切换语言及连续开关。
- 本节记录调试入口。跨模块的 Windows 单进程和 KataGo 读取上限见根文件「关键约定」。

### 复盘快搜验收入口

在独立工作副本中，从 `backend/` 运行 `uv sync --group dev`、`uv run pytest tests/test_review.py -k "quick_hint or review_hint"` 和 `uv run python scripts/bench_review_quick.py`。计时脚本复制源码到临时目录，模拟引擎并使用随机回环端口。默认取本工作树，`--source <另一份可信的 backend/src/playgo 目录>` 可比较同一路由在不同版本下的表现。每组预热一次后命中 30 次，输出快搜和并发状态查询的独立计时及搜索次数。

在 `frontend/` 准备依赖和 Chromium 后运行 `npm test` 与 `npm run test:recovery`。浏览器场景在脚本自建的临时服务、棋谱目录和独立标签页中运行。合成用例只需两份 9 路谱 `(;SZ[9]KM[6.5];B[dd])` 与 `(;SZ[9]KM[6.5];B[ee])`，模拟快搜按首手返回 0.71 或 0.42。固定推荐首报的候选为 0 点，整谱暂停。无需下载模型或读取个人棋谱。

| 规格场景 | 可复跑入口与观察点 |
| --- | --- |
| 有效前缀与顺序复用 | `test_review_hint_uses_prefix_size_komi_and_cache`、`test_setup_review_hints_takeover_capture_and_undo`、`test_quick_hint_http_contract`。看实际前缀、摆子、贴目、轮次和查询次数 |
| 缺参或越界 | `test_quick_hint_http_contract`。核对 OpenAPI、ASGI 的 422/409、错误码及引擎未启动 |
| 读取失败 | 同一 ASGI 用例与 `test_quick_hint_does_not_publish_stale`。区分 404、400，确认等待期间删除或损坏也不发布 |
| 同路径同手数替换 | `test_review_hint_same_path_replaced` 固定长度和修改时间。浏览器 `quick_hint_versions` 查看 D6、E5 及旧页重取时的冲突 |
| 等待期间换谱 | `test_quick_hint_late_replacement`。分别阻塞启动、搜索和命中前的等待，让新版先完成 |
| 切换引擎与查询异常 | `test_quick_hint_retry_and_partition`、`test_quick_hint_does_not_publish_stale`、`test_quick_hint_cache_lru`。核对有限重试、取消、预算、实例、关闭和第 65 个键 |
| 两个补算入口 | `quick_hint_versions` 在第 0 手和谱尾观察 N+1、N−1。`quick_hint_priority` 和 Node 的“订阅后”两例控制首报、整谱与补算次序，核对左右栏和历史。白先停着用例核对去重 |
| 无法确认来源 | Node 的“原谱快搜只接纳”与“上一手补算在页面拒收后不写历史”用例。浏览器检查换语言、破折号、等级和游标 |
| 切换后旧响应才到达 | Node 的“复盘仅请求落子前的前缀”在网络返回前取消。“白先停着只补一次”检查重连和换谱。浏览器核对另一页和正式局仍可用 |

## 整谱控制与跨端契约

`POST /api/review/analyze` 与 `GET /api/review/snapshot?file=…&record_version=…` 均返回 `kind=idle` 或 `kind=job`。后者只读，不能入队。源版本不符返回 409。`records/source.py` 规范化库内路径并校验版本，`review/jobs.py` 在每个应用内管理共享搜索。控制锁引用计数包含等待者。任务结束移除活动对象，只留最近 32 份不含引擎、任务和前缀的终态摘要。淘汰后回读棋谱的完整分析。

作业建立后先广播身份，再等待引擎。换任务、失败或回到空闲时，未发布的前缀不再参与曲线、估值或新题。仅可回退至详情中已经验证的完整缓存，已经打开的题面独立冻结。

WS 整谱帧以 `job` 携带文件、版本、任务标识、序号和 N+1 进度。前端 `features/review/state.ts` 只追加连续局面，陌生任务、缺号与重连触发快照。结束时按加载序号、文件与版本重新确认来源，只替换分析投影。并行返回的旧详情不能打断新任务的快照核对。版本变化不合并。控制请求失败时，已接纳的作业和进度仍然有效。迟到响应不改变其他页面已确认的任务状态，可用只读快照核对。`/api/review/practice` 答题返回 JSON，推演返回 NDJSON。推荐到 `thinking=false`，推演到 `done=true` 或错误帧结束。取消不制造终态，缺少末帧不当作完整结果。

`contracts.py` 的 HTTP、事件与逐行模型生成根目录 `contracts/` 和 `frontend/src/generated/` 的类型、运行时检查和协议版本。协议 3 的开局与交接返回完整棋局和会话版本。发布时同步 `settings.PROTOCOL` 和 `tools/launch.py`。在 frontend 运行 `npm run contracts` 更新，`npm run contracts:check` 检查漂移。`contracts/examples.json` 是对固定 3 路谱执行控制、快搜、整谱广播与变化图的去标识样本，两端测试共用。新增协议优先声明模型，展示态与传输态分开。

复盘推荐以本次打开的棋谱和手数标记在途订阅。切换语言只重绘游标，不发送写请求。等待首报时原位导航和「只看当前手」复用同一推荐流，换谱、换手、重启引擎、离页和关闭推荐会释放旧订阅。`review_subscription` 用真实浏览器挂起首报，检查请求数与取消信号。

## 流式来源隔离

原谱推荐、候选与实战推演请求携带 `record_version`，不接受错误手数。流中的报告另含 `move_count` 与版本。`records/identity.py` 在计算期间按原始字节复核，规范路径和同一前缀才共享搜索。推演在逐帧发布和续算前核对，错误帧沿用结构化错误码。实战的 `position_id` 由棋局实例、完整着法、先手、轮次、贴目、路数与摆子共同决定，与时钟变化无关。单局快搜和形势另按实例、用途和预算隔离。

KataGo 进度和终态都要核对查询手数、行棋方、估值及归属。无效进度只终止对应请求。实际引擎重建（含自动回落）发 `engine_restarted`，客户端另以 `engine_id` 区分首报并清除旧深报告。等待引擎就绪后，续算还会复核谱源。

### 本机协议检查

所有公开 API 以 OpenAPI 的成功响应为准。业务错误是 `detail.code` 和 `detail.args`，请求校验失败保持 422 数组。棋谱导入是带文件名的原始字节流，最多 2 MiB。棋谱列表默认返回数组，`meta=true` 返回带扫描状态的对象。缺少模型和预算的旧黑方视角缓存仍可显示可靠根值，不能进入练习。版本不明时不能补齐估值来源。

`frames.json` 的 `WsEvent` 覆盖状态、时钟、复盘、引擎、下载、存盘、报错、退出及心跳。两个推荐端点的行遵循 `HintLine`，变化图与练习推演遵循 `VariationLine`，每行独立验证，成功推荐帧必须带非空 `engine_id`。首次和再次读取详情都在绘图前核验完整缓存，坏估值只能回放。练习单次估值另用 `application/json`。服务端在输出边界验证，页面在接纳状态、进度和评级前再核对必要字段、取值与业务身份。`wire-check.ts` 仅核对客户端实际使用的字段，扩展字段不被用作来源。浏览器旧服务展示仅允许在获得受保护会话之前，不能据此发送覆盖操作。

## 分析排队与本机诊断

`analysis_queue.Scheduler` 与单个 KataGo 实例同寿命。正常配置有 2 个分析槽。持续深化最多占一个，另外一个可以执行实战、形势、快搜、练习、变化或整谱。两个槽都忙时在应用层等待，已有工作可正常结束。每次出队优先实战 100，其次交互 0，最后整谱 −100。同级按进入顺序，连续四次越过最早可执行者后让其先执行一次。等待至多 32 项，非实战最多使用前 31 位。饱和返回 `engine.queue_full`，短查询排队超时返回 `engine.queue_timeout`，不据此重启。空槽不会因排着长流而拒绝可执行的短任务。

- 已经启动的长流仍按首报和进展截止时间退出。两个页面请求不同长期搜索时，第二个可能在 30 秒内等不到首报。先关闭不用的推荐再试。同位置共享一次深化，关闭单个页面不影响其他订阅者。
- 短查询只共享相同实际实例、用途、来源和参数的在途任务。原谱快搜用规范路径、字节版本、手数和预算，已绑定完整前缀。对局用 `position_id` 和用途、预算。上手补算、练习与变化另按完整着法、摆子、行棋方、路数、贴目、预算与来源隔开。每个消费者独立做最后校验。全部离开才取消未结束的计算。`runtime.serve_query` 仅替只读短查询转发请求体并监听断连，练习也按规范库内路径共享。走棋、存盘和换局不走这个取消入口。切引擎时关闭旧队列，排队请求不能触发另一次重启。
- 取消已发送的查询仍会向引擎请求终止。至多保存 64 个最近取消的随机编号以观察迟到终态。取消发出到最后一条响应的间隔不代表引擎实际停止时刻。

### 使用与隐私

棋桌打开引擎管理中的「本机诊断」。`GET /api/diagnostics` 返回本次进程的统计。`POST /api/diagnostics` 接受整数 `seconds`，范围 0–600。0 停止，正值清空旧样本并开始计时。默认只留累计计数和最近 12 条异常摘要。开启后在内存中循环保留 512 条事件，到期或停止后可查看，重新开启或重启后清空。手动保存为 JSONL，第一行是计数和异常摘要，后续逐行为事件。诊断不收集文件名、盘面、落点、姓名、路径或模型路径，不自动保存或上报。

| 事件 | 毫秒的起点与终点 |
| --- | --- |
| `enqueue`、`queue` | 前者为排队起点，后者记录至获准发送耗时。含原始请求的排队工作内容留在进程内 |
| `first`、`finish` | 获准发送到首个有效报告、到最终完成。未收到报告的失败请求不生成首报 |
| `accepted`、`paint` | 浏览器发起订阅到接纳、到接纳后的下一帧回调。按 `trace_id` 关联，不能将回调解释成显示器实际出图 |
| `cancel`、`timeout`、`busy`、`error` | 从入队到取消或异常 |
| `late` | 终止请求到迟到终态，无响应时不虚构数据 |

`POST /api/diagnostics/render` 仅在开启时接受最近 60 秒发出的推荐首报编号，每个编号只接受一次，最多暂存 128 个。浏览器读数不能改变搜索、缓存、棋局与评级。前后台各用独立单调时钟。浏览器后台标签、重用缓存或取消时可以缺少渲染样本。参见[性能复测](performance.md)。
