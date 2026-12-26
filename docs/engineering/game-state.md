# 对局状态、试下与界面往返

按任务从源码仓库的 [对局](../../openspec/specs/game-session/spec.md)、[棋规](../../openspec/specs/go-rules/spec.md)、[用时](../../openspec/specs/time-control/spec.md)、[点目](../../openspec/specs/scoring/spec.md) 和 [试下](../../openspec/specs/trial-play/spec.md) 规格开始。本文定位实现边界和回归风险。重现替换对局的操作时使用隔离服务和临时棋谱。

## 会话与路数

[application.py](../../backend/src/ifgo/application.py) 的 `AppState` 每个服务只驱动一盘活动棋局。普通返回菜单不会冻结它。正式局可先保存并暂停，再激活独立的试下会话。「返回原复盘」只恢复原谱游标，继续正式棋走单独的恢复入口。

- `GET /api/state` 的 `board_sizes` 取自 `settings.BOARD_SIZES`。[menu.ts](../../frontend/src/screens/menu.ts) 给两种模式生成同一组选项，旧服务缺字段时只开放 19 路并提示重启。新局 `POST /api/game/new` 的 `size` 是严格整数，省略为 19，非法整数报 `game.bad_board_size`。先验证路数、模式、等级和模型，再取消原 AI。导入、回放与接管保留 2–19 路方盘。
- 新局和接管的响应带实际 `size` 和 `clocks`。前端以请求前的对局对象判别等待期间是否已收到 WS 状态，避免后到的开局快照擦掉 AI 执黑的首手。每个新会话用 UUID，同秒接管仍可区分。AI 回复落地前复查会话身份、状态与回合。
- [board.ts](../../frontend/src/board.ts) 以同一套间距绘制和命中交叉点，棋盘边距至少一格，`coordName` 传实际路数。9 路取三线四角与中心，13 路取四线四角与中心，19 路标九星。换尺寸先清推荐、实战点、变化与归属。回放和切语言先恢复尺寸再重放。
- 最近标号的 1／2／5 手由 `hint-panel.ts` 和 `ifgo.recent` 共享，默认一手。`GoBoard.setHistory(moves, end)` 从已走前缀倒数非停着，保留实际手数。先限定名额，再按当前盘面过滤被提走的子和重复点，同点只留最新。初始摆子不编号，点目优先画叉。

## 退出程序

[启动入口](../../backend/src/ifgo/__main__.py) 持有本实例的 Uvicorn Server。顶栏确认时向 `POST /api/app/exit` 发送打开弹窗时的 `{revision}`，要求本机同源 JSON。保存失败、版本过期、终局待存或下载进行中时保留服务。未绑定退出回调的外部托管返回 `app.exit_unavailable`。

服务在首次等待前完成正式局或试下的写盘和会话隔离，再停止工作并[回收引擎](katago-runtime.md#退出与回收)。退出任务独立于请求连接。收到 `{exiting: true}` 或 WS 的 `exiting` 事件后页面停止交互与重连，普通断线仍自动恢复。关标签页不会发送退出请求。

## 合法性与回退

[rules.py](../../backend/src/ifgo/rules.py) 的 `Board` 从开局摆子及先手建立历史。落子先处理对方无气棋块，再检查己方存活和重复。当前重复键为 `(bytes(grid), opponent(color))`，含下一行棋方。停着不会加入该键。判断回归时按实际键核对，避免仅凭旧注释中的「位置」二字改成只比较棋盘。

`Board.legal` 和 `legal_moves` 使用 `_try_play(commit=False)`。成功试探也要原地恢复棋盘，不能污染下一候选、提子数和历史。点 0 合法，`None` 才是停着。

| 所在模式 | 回退依据与实现 |
| --- | --- |
| 普通双人 | `GameSession.undo` 退一手，末手停着也算一手 |
| 人机 | 先撤末尾 AI 手，再撤最近一次人手，玩家尚未走过时不撤 AI 先手 |
| 试下 | 仅 `cfg.takeover` 时跨过尾部全部停着再撤最近一颗子。仅有停着则清到开局，可退入原谱。较早停着留在前缀 |
| 只读复盘 | `beforeLastStone` 只移动游标，方向键可逐手浏览停着 |
| 变化图 | 拦截 Ctrl+Z，左右键只移动预览。见 [AI 分析开发与排错](ai-analysis.md#只读推演) |

`POST /api/game/undo` 返回 `ok/undid`，`undid` 是实际总数。服务端基于剩余着法重建一次棋盘、提子与劫历史，重置回合起点，不回滚为历史时钟快照。只在 `playing` 可悔。旧服务对试下尾部停着只退一手时，[play.ts](../../frontend/src/screens/play.ts) 每次补退前检查页面、会话 ID、试下标志、状态、剩余长度及逐手颜色与落点，遇到新局立即停止。

## 时钟与点目

[game.py](../../backend/src/ifgo/game.py) 分别维护双方时钟，以单调时间累计。`clock_view` 包含当前回合未结算用时，不限时显示值为 −1。主循环约每 0.5 秒检查一次超时，正常走时约每秒发 `clocks`。主时溢出计入首个读秒周期。及时落子后下回合重置满额，同回合可经多次检查连扣周期。菜单、只读变化图都不停表。

| 触发 | 状态和注意点 |
| --- | --- |
| `/api/game/pass` | 普通局连续双停自动进入 `scoring`。试下只记手、换方，包括原谱末手停着的情况 |
| `/api/game/score` | 两种模式均可主动进入。等待预览时右栏 `#score-panel` 替换手数列表，允许继续对弈，未就绪时界面不提交改判或确认 |
| `auto_scoring` | 等引擎和分析后分别复核当前会话与 `scoring` 状态，迟到的结果不能拉回已恢复对局。黑子归属低于 −0.25 或白子高于 0.25 判死。引擎失败可从空死子集合人工改判 |
| `/api/game/dead-stones` | 点击单个棋子切换标记，提交完整死子点集。活子、单色围空及死子点按归属计入，白方加贴目，混合边界空区不增加分差 |
| `/api/game/resume` | 清死子及预览，保留着法和轮次，计时重新起算并检查 AI 是否需应手。菜单恢复画面不能调用此接口 |
| `/api/game/confirm-score` | 确认后终局。胜负由 `reason/winner/margin` 等结构字段描述。前端按目显示分差，`white_area` 已含贴目，仅展示白方盘面时扣回贴目。 |

## 复盘接管与菜单

1. [review.ts](../../frontend/src/screens/review.ts) 检查详情是否含 `takeover_with_move: true`。没有该字段的旧服务可能忽略首手，只保留按钮。点击空点前沿用棋盘悬停和占用判断，`takeoverPending` 防重复提交。
2. `POST /api/review/takeover` 传 `{file, record_version, moves, point, revision, decision}`，按钮省略 `point`。详情的 `record_version` 由解析的同一份字节计算 SHA-256。缺少版本、文件变化或手数越界返回 409 `record.stale`。在临时会话用 `seed_moves` 重放原始开局与前缀，校验可选首手，检查冲突并保存正式局，成功才取消旧 AI 和交接。
3. 前端使用响应快照直接进入试下，不能再发第二次落子。配置保留 `(file, moves)`，会话另存接管时的原谱版本。快照 `review_source` 为 `{file, moves, version}` 或 null。原谱未变时返回试下第一手之前，悔棋也不变。对局页和终局弹层均支持返回。试下双方由玩家执子，不计时，`finalize_game` 跳过存谱。
4. `open-review` 接受文件名或带手数的对象。续看入口传入版本，`ifgo.review` 在同一标签页的 sessionStorage 保存文件、版本、黑白姓名、尺寸、当前和总手数，禁用存储则退回内存。新标签页无游标时从试下快照取来源。版本缺失或不匹配从第 0 手打开，文件已删除则隐藏失效入口并保留试下。切语言由 `reapplyReview` 恢复。
5. `showScreen("menu", focus?)` 回顶部并执行 `refreshMenu`。先用内存显示独立入口，再取服务状态。请求序号、活跃页面和等待前的对局对象防旧响应回写。`state` 与 `review-loaded` 只刷新入口，姓名用 `textContent`。未终局才显示对局入口。
6. `applyState` 可在后台更新数据。只有 `screen-play.active` 才显示对局角标、点目侧栏和终局弹窗，`deactivatePlay` 隐藏角标。复盘加载用请求序号，推荐另校验文件和手数。对局推荐、形势按 ID 与完整着法隔离，详见 [缓存边界](ai-analysis.md#缓存边界)。

## 最近两盘试下

[trials.py](../../backend/src/ifgo/trials.py) 只写 `records/.trials.json`，所有棋谱共用一个有序列表。按对局 UUID 去重，当前在前，自动保存着手、停着、悔棋、点目和终局变化。打开第 3 盘只保留新盘和刚才的当前盘。切回上一次会交换顺序，不增加副本。正式棋的保存位和待存终局不参与轮换。

试下使用原始摆子、先手、完整实际着手和接管来源重放。保留原谱手数，即使悔棋退入原谱前缀也不改变返回点。重启时仅校验和展示摘要，恢复后重新创建独立会话，未完成的点目重新判定，已有的改判和结果保持。恢复不读取原谱，返回复盘时另行校验版本。

`session.trials` 为按最近使用排序的摘要，缺字段表示旧服务，客户端须保留原有确认。`trial_error` 单独标记保存失败或读取异常。写入失败时保留旧文件并阻止交接，行棋后的自动保存失败仍可在当前会话中重试。损坏记录不提供恢复入口，下次成功新建试下时写入新记录。回归见 [test_trials.py](../../backend/tests/test_trials.py) 与 [recovery_browser.py](../../frontend/tests/recovery_browser.py)。

## 恢复与并发

[恢复规格](../../openspec/specs/game-recovery/spec.md) 定义单份正式局保存、暂停和重启语义。实现见 [recovery.py](../../backend/src/ifgo/recovery.py)、[main.py](../../backend/src/ifgo/main.py) 与 [session.ts](../../frontend/src/session.ts)。

`GET /api/state` 与 WS 的 `state` 提供 `game` 和 `session`。活动对局为空时 `game=null`，不能据此认为没有暂存。会话信息包含 `revision`、`paused` 摘要、`recovered`、`finishing` 和 `error`。新局、接管、恢复成功时返回带 `session` 的棋局快照。WS 的 `clocks` 带版本，界面丢弃过期事件。

认输与确认点目强制要求当前版本。AI 回合拒绝人工落子与停着，确认实际撤手后才取消 AI。已提交交接等待推荐取消时，按会话对象和最新回合调度，不能仅因进入读秒返回冲突。终局待处理时禁止换局，重启后即使活动局为空也可重试存谱，详见[棋谱写入顺序](record-compatibility.md)。

| 操作 | 决策及约束 |
| --- | --- |
| `POST /api/session/new`、`/api/session/takeover` | 页面专用的换局入口，强制检查版本并转入下列同一处理函数。旧服务没有对应路由，不回落到旧请求 |
| `POST /api/game/new` | 正式棋未结束或有暂存正式局时，先提示并二次确认。只接受当前版本与 `decision="discard"` 的明确放弃，原试下保留 |
| `POST /api/review/takeover` | 正式局在下或点目时传 `decision="suspend"`。试下间凭当前版本直接切换，先保存再交接，不动已暂停正式局 |
| `POST /api/session/trial` | 提交 `id`、`revision`，有活动正式棋需 `decision="suspend"`。拒绝已淘汰、当前或过期请求 |
| `POST /api/game/suspend` | 正式局保存成功才停 AI、清活动位置，返回完整会话视图 |
| `POST /api/game/restore` | 自动保留试下并重放暂存棋。返回时点目仍待审查，行棋按轮次重新调度 |
| `POST /api/game/retry-save` | 试下发生 `trial.save_failed` 时仅重试当前试下。正式棋自动保存失败时重试原操作。终局已存谱但恢复文件清理失败时，不重复存谱 |

客户端写棋局时携带看到的 `revision`，确认时不能换成随后收到的新版。冲突未解决返回 409 `game.conflict`，过期确认返回 409 `game.stale`。无冲突开局可省略版本，普通着手缺少版本返回 409，冲突处理、暂离、继续及重试要求版本。服务端在首次异步等待前完成检查、必要写入和会话交接。成功的局面变化更新版本，周期性余时保存不更新版本。

正式局使用 `records/.unfinished.json`，同目录临时文件刷盘后原子替换。启动时先验证版本、配置和历史，回放恢复劫与提子，菜单展示时间，明确继续后才激活新的会话对象。保留原 ID，旧查询须比较对象身份。点目中 `dead=null` 表示待判，继续后重算，`[]` 是已判定的空集合。正常退出补存，计时期间主时约每 10 秒、读秒约每秒补存。试下不写恢复位。

切换所需的保存失败返回 503 `recovery.save_failed`，保留原局。普通自动保存失败仍可行棋，界面持续提示。载入失败为 `recovery.invalid`，下次正式局写入时原文件保留为 `.unfinished-<随机标识>.bad`。恢复文件与 SGF 都是本机数据，独立服务实例不得共享可写目录。

恢复记录 v1 中的配置和用时字段需完整，版本必须为整数。读取时先校验原始字段，再核对模式、时钟、每手余时与真实历史。暂离、周期保存和主动点目均按单调时间投影实际余时，时钟检查前刚越过主时或周期边界也要扣除溢出。

## 回归检查

[浏览器升级入口](../../frontend/src/migrate-preferences.ts) 在握手成功后、棋桌模块加载前运行。同一来源的语言、棋具、缩放、最近落子、应手数和两套开局预设只接续一次。复盘位置按标签页独立处理。两种存储各自使用 `ifgo.migrated`，不覆盖新选择，也不删除原来的设置。

首页预设按模式存入 `ifgo.start.ai` 或 `ifgo.start.pvp`，开局成功后才写入。开局窗聚焦顶部预设或标题，取消替换保护时回到外层可见的取消按钮。棋具偏好独立存于 `ifgo.kit`，应用时只重绘。桌面复盘左侧显示下一手，右侧固定本手、曲线和选题。窄窗在盘下或盘旁切换标签，棋盘由实际容器定宽和撑高。练习按原谱画布的实际位置对齐，使用独立局面。键盘走查覆盖弹窗返回、会话二次确认和 Ctrl+Z 的页面边界。

棋盘显示大小由 [board-scale.ts](../../frontend/src/board-scale.ts) 管理。`ifgo.boardScale` 只保存相对档位（−8 至 +2），还原时移除。0 沿用自适应，负值按可用边长缩小至六成或 240 CSS 像素的较大值，正值收紧布局间距。容器尺寸变化后由 `GoBoard` 的 `ResizeObserver` 重建画布，落点与绘制共用坐标。重下跟随原谱，双盘分别按所在栏计算。调整不发对局或分析请求。

正式终局的 `saved_file` 只取匹配该局 ID 的成功路径。新 SGF 的 `IGHC`、旧谱的 `PGHC` 分别配合本机标识记录人类执色，导入目录忽略该标记。练习从相邻整谱位置选题，缺原谱版本、预算或完整一选不出题，模型和后端标识均须为非空字符串。`POST /api/review/practice` 在临时 Board 重放并校验着手，推演用 NDJSON。请求带 `basis`，含一选坐标 point 和 before、best、after 三组未舍入的黑方胜率与目差。两条线及评分均按该题面匹配在途或完整分析，缺失或失配返回 409 `practice.unavailable`，避免同参数重算静默换题。练习不走接管接口。

在 `backend/` 执行 `uv sync`，在 `frontend/` 执行 `uv run --no-project --with playwright==1.64.0 python -m playwright install chromium` 安装浏览器，再运行 `npm run test:recovery`。脚本将当前前端构建到临时目录，使用临时后端源码副本、随机本机端口和独立棋谱库。覆盖两个标签页、确认焦点、旧服务、消息乱序、写入失败与重试，不要求下载 KataGo。

在 `backend/` 运行 `uv run pytest tests/test_recovery.py tests/test_game.py tests/test_rules.py tests/test_board_sizes.py tests/test_review.py`。验证实时交互时另检查菜单走时、语言切换、首手和旧服务响应先后次序、点目等待期间恢复，以及试下悔棋遇到另一标签页开局的情况。

## 工厂、交接与时间

`create_app(records=…, engine=…, clock=…, recovery=…, trials=…, record_writer=…)` 在 `main.py` 创建独立应用。`create_server(application=…)` 将退出回调绑定至该实例。正式入口使用默认实例，普通服务仍只运行一盘棋。ASGI 中间件 `runtime.ApplicationScope` 绑定 HTTP、WS、生命周期和派生任务，离开时恢复上下文。导入不建目录，启动时才初始化指定路径。

`sessions.SessionCoordinator` 独占棋局、版本和 AI 任务。`api/game.py` 将命令委托给协调器。落子、停着、悔棋、点目、死活改判、恢复对弈、认输和确认的 HTTP 请求必须携带当前 `revision`，缺失或过期返回 409。内部定时任务、AI 回调和用户操作共享同一个协调器。交接时先核对会话版本、冲突、目标与待存终局，再同步落盘和激活。暂离和继续也走协调器。终局复用同一日志和唯一 SGF，写盘失败保留重试依据。`runtime.now()` 供棋局、暂停快照和周期存盘共享。引擎的 I/O 超时仍按真实时间。

`tests/test_factory.py` 通过两个并行 ASGI 生命周期验证独立读秒、重开、过期请求和退出。为并行测试传独立记录根及引擎。禁止并行写入同一恢复文件或下载目录。

## 状态顺序与断线

`instance_id` 标识应用，`state_seq` 在发布棋局或时钟时递增，HTTP 快照返回当前序号。`revision` 仅用于业务冲突核对。每个连接一个发送协程，等待上限 3 秒，队列最多 32 帧，连续同版时钟只留最新。积压无法安全合并时断开该页并重连。退出消息优先，连接及应用后台任务分别收回。整谱仍有独立的 job_id 与 seq。

`app/order.ts` 按当前连接首个完整状态切换服务实例，拒绝旧实例、重复和倒序帧。跨号时钟触发 `GET /api/state`，合并并发补读，仍不完整则重连。重连不重试写操作。`tests/test_events.py` 和浏览器 `recover_missing_state` 分别覆盖拥塞与换实例。

`main.py` 负责路由装配和工厂，`lifecycle.py` 负责启动、计时驱动与停止。`game_options.py` 提供纯局面默认值和可注入时钟。结果由 `sgf.from_session` 转换。新增导入和调用方向约束在 `backend/tests/test_boundaries.py` 中检查。
