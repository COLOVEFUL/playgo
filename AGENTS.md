# AGENTS.md

This file provides guidance to AI coding agents (Claude Code, Codex, Gemini CLI, … — any tool that reads AGENTS.md) when working with code in this repository.

弈 · PlayGo：本地围棋对弈程序。Python FastAPI 后端 + TypeScript/Canvas 前端（无框架），通过子进程调用官方 KataGo analysis 引擎提供 AI 行棋/推荐/形势判断/复盘。UI 中英双语（`frontend/src/locales/`，跟随浏览器，顶栏可切换），代码注释语言为中文。

## 文档同步（强制）

每完成一项完整任务（修复一个 bug、新增一个需求、行为变更等），**必须同步更新 `AGENTS.md` 与两份 README（`README.md` / `README.zh-CN.md`），随本任务的改动一并交付**：架构/接口/协议/命令/易错点的变化写进 `AGENTS.md`，用户可见的功能与用法变化写进两份 README；文档与代码不一致视作任务未完成。本仓库只维护 `AGENTS.md`，不设 `CLAUDE.md`（Claude Code 2.1.277+ 直接读取 `AGENTS.md`，勿再创建）。

## 常用命令

后端（在 `backend/` 下，uv 管理）：

```bash
uv sync                          # 安装依赖（开发工具加 --group dev：pytest/ruff/ty）
uv run uvicorn playgo.main:app --port 8900   # 开发模式（勿加 --reload，见下方易错约定）
uv run pytest                    # 全部测试（rules/ko/数子/计时判负）
uv run pytest tests/test_rules.py -k superko          # 单个测试
uv run ruff check .              # lint（select=ALL + pyproject 定制忽略表）
uv run python scripts/smoke_engine.py                 # 引擎冒烟（需已下载引擎）
```

前端（在 `frontend/` 下）：

```bash
npm run dev        # Vite 开发服 :5173，/api 与 /ws 代理到 8900
npm run build      # tsc --noEmit + vite build → frontend/dist/
npm test           # Node 内置测试运行器，经 Vite 加载推荐逻辑，无需启动引擎
npx tsc --noEmit   # 仅类型检查
```

一键启动 / 打包（Windows）：`start.bat`（构建前端→起服务→开浏览器，:8900，**有 dist 就不重建**）；`dev.bat`（调试入口：杀 8900 旧实例→强制重建前端→起服务，可反复执行即重启，**不带** `--reload`）；`package.bat`（仅含CPU轻量包的默认发行版 → `dist-app/`；GPU/Human SL由用户按需下载）。后端同时静态托管 `frontend/dist/`，单跑后端前需先构建前端。

Windows 批处理文件使用 UTF-8 无 BOM 和 CRLF（`.gitattributes` 固定检出换行），在中文注释和输出前执行 `chcp 65001`。本机用 LF 保存的 `start.bat` 会让 cmd 截断命令。用 `git ls-files --eol -- start.bat` 确认工作区为 `w/crlf`。`start.bat` 用系统 curl 检查已有 PlayGo 首页，命中则直接打开。新启动时先 `uv sync`，随后运行单进程 `uv run --no-sync uvicorn`，并行的 Windows PowerShell 最多等 30 秒，确认首页返回 200 且含 PlayGo 后打开浏览器。构建、依赖同步或服务启动失败时保留错误输出并暂停。

## 架构要点

- **单实例状态**：`main.py` 模块级 `AppState` 持有全局唯一的 `GameSession`（一次只存在一盘棋）、`EngineManager`、`DownloadManager` 与 WS 客户端集合。命令走 REST `/api/...`，状态经 `/ws` 广播（`state`/`clocks`/`engine`/`download`/`saved`/`review_*`/`error`）。
- **一个 KataGo 进程服务全部功能**　`settings.engine_packages()` 注册 `cpu`（默认 Eigen + g170e-b10c128）、`gpu`（经典 OpenCL + b18c384nbt）、`transformer`（OpenCL + TF3）、`tensorrt`（TensorRT + TF3）。两个 OpenCL 包共用程序，两个 Transformer 包共用 `kata1-tf3-b11c768-s12802M-d6703M.bin.gz`。`KataGoEngine.is_gpu` 含两种 GPU 后端，最大档与整谱均为 800 visits。`katago analysis` 通过 stdin/stdout JSON 行协议服务行棋、推荐、形势与复盘，预热查询 5 visits。可选 `-human-model` 仍用独立的 Human SL 权重。
- **引擎选择和回落**　`POST /api/engines/select` 仅接受已装的包。`restart()` 在 `_restart_lock` 内同步显式选择与 `backend/engines/choice.json`，下载后重新推导缺省值。优先尝试用户选择，然后按 `ENGINE_PRIORITY` 依次尝试其余已装包（TensorRT → Transformer OpenCL → GPU 经典版 → CPU）。回落不改写选择。`/api/engines/status` 和 WS 的 `starting` 表示正在启动，`engine.version` 从实际进程日志读取，`packages[].active` 同时匹配后端和模型。切勿只按 GPU 标志或后端判断。重启必须等待在途 `_starting` 收尾，不能直接 cancel。挂起查询收到 `engine.exited`，`_retry_on_wedge` 对退出和超时重试一次。`restart(failed=...)` 在锁内检查失败的实例是否仍为当前引擎，旧请求遇到新实例直接复用，避免重复启动。切换或下载成功后清理缓存并调用 `schedule_ai()`。
- **版本与下载**　[KataGo v1.19.0](https://github.com/lightvector/KataGo/releases/tag/v1.19.0) 在 `bundled/eigen-v1.19.0` 和 `downloaded/{opencl,tensorrt}-v1.19.0` 独立安装。`runtime_exe` 仅为旧 `cpu` / `gpu` 兼容无版本目录，`installed` 与 `missing` 可以同时非空。升级需同步版本、发布资产 SHA-256、[权重校验值](https://katagotraining.org/api/networks/kata1-tf3-b11c768-s12802M-d6703M/)、界面描述与 `package.bat`。`downloader.py` 验证长度和 SHA-256 后才发布，解压至临时目录检查标志文件，校验失败发 `download.integrity` 并保留当前进程。多个包共享的下载项在前端须同步更新所有进度行。回归见 `tests/test_engine_packages.py` 和 `tests/test_katago.py`。
- **Windows GPU 运行库**　TensorRT 使用官方 CUDA Runtime 13.2.86 与 TensorRT 10.16.1.11 Windows x64 wheel，解压到 `downloaded/` 下的版本目录，保留许可证。`settings.nvidia_dirs()` 的两个目录只在 TensorRT 子进程的 PATH 前追加。首次调优和构建可能需几分钟，GPU 启动上限 600 秒，CPU 120 秒，推荐流的进展时限不变。`scripts/smoke_engine.py` 检查已装包和真实回落情况，测试期间只写临时选择文件。
- **职责分层**：`rules.py` 纯规则（提子、positional superko、中国规则数子法，全单测）；`game.py` 权威状态机（回合、双方独立计时/读秒、悔棋语义、点目流程；读秒为日本式：每次轮到重新满额计时，落子即作废当前周期，仅回合内超时才扣机会，同回合可连扣；`seed_moves()` 以棋谱前缀开局供复盘接管，`cfg.takeover` 标记试下对局——终局**不存谱**）；`sgf.py` SGF(FF4) 读写 + `records/` 棋谱库；`settings.py` 集中所有预置（难度表、用时、官方下载 URL）。
- **AI 行棋竞态防护**：`schedule_ai()` 的回复在落子前重新校验当前该谁走，悔棋/新对局期间到达的回复直接丢弃。
- **缓存键 = 完整着法序列**（非手数）：`_hint_cache`/`_terr_cache`，悔棋重下同手数也会失效。棋谱不可变，`_review_hint_cache` 在同一引擎上按 `(file, 手数)` 复用快搜，显式切换或下载后重启引擎时清空。
- **前端**：`main.ts` 路由 → `screens/menu|play|review`；`board.ts` Canvas 渲染器（动画、悬停、推荐环——play 与 review 模式均画、归属热力、死子标记）；`api.ts` REST 封装 + WS 事件总线（自动重连）；`types.ts` 与后端 DTO 一一对应，改协议需两侧同步。
- **渐进推荐**：`hints.py` 的 `HintService` 服务 `GET /api/game/hint/stream` 与 `/api/review/hint/stream?file&moves`，响应为 `application/x-ndjson`（每行完整推荐，非WS）；旧 `/hint` JSON端点保留GPU200/CPU80快速单次兼容行为。推荐流仅发一次搜索，CPU/GPU均以`ENGINE_MAX_VISITS=100000`为上限，通过`reportDuringSearchEvery=0.25`逐步报告，沿同一棵树持续深化，不重复快搜/深搜。`timeout=None`禁用Python查询总时限，`maxTime=1e20`避免cfg时间限制截断；上层严格监测进展：首批最多30秒（含启动/排队），之后每次visits增长续期15秒，相同/倒退/零visits报告不得续期，正常搜索可持续超过30秒。不走自愈重试；无进展/错误保留最后结果，无结果则流内`{error:{code,args}}`。DTO字段`visits/budget_visits/ai_visits/thinking/stop_reason:visits|idle|error|null/recommend_pass`；黑方视角保持不变，展示按行棋方换算，pass首选不得显示次选落点。超过最强档预算依据实际visits，不承诺逐手更优。

## 关键约定（易错点）

- **新对局路数**　`settings.BOARD_SIZES = (9, 13, 19)` 仅限制普通开局。`GET /api/state` 返回 `board_sizes`，`menu.ts` 据此为人机和双人生成同一组按钮，旧服务缺少该字段时只允许 19 路并提示重启，防止静默忽略尺寸。`POST /api/game/new` 接收严格整数 `size`，省略时为 19。未支持的整数在取消原 AI 前返回 `game.bad_board_size`。成功快照包含实时 `clocks` 和 `size`，已有较新 WS 快照时不能回退到空盘。棋谱列表也返回 `size`。SGF、复盘与接管仍支持 2～19 路方盘，不能套用新对局白名单。
- **棋盘几何与点目**　`GoBoard` 按当前路数共用绘制和点击坐标，边距至少一格。9 路标三线四角与天元，13 路标四线四角与天元，19 路标九星。切换尺寸先清除推荐、实战点、变化图和归属，再应用新快照。`coordName` 必须传实际路数。点目期间右栏 `#score-panel` 替换手数列表，棋盘保持可点击，判定到达后才允许改判。回归见 `backend/tests/test_board_sizes.py`。
- **CPU 模型升级**　`lite-model` 从 [KataGo g170 官方存档](https://katagoarchive.org/g170/neuralnets/index.html) 下载 g170e-b10c128（约 11 MB）。原 [lionffen b6c64](https://katagotraining.org/extra_networks/) 面向 19 路训练，本机多种局面实测归属全零。旧装机缺新网时 `EnginePackage.runtime_model` 允许原网继续启动，此时 `installed` 和 `active` 可为真，同时 `missing` 仍含 `lite-model`，前端必须保留下载入口。升级后重启同一引擎，保留用户选择和旧文件。冒烟脚本校验小棋盘归属、候选和策略长度，不能只检查是否返回数组。

- **最近落子**　对弈、试下和复盘共用 `hint-panel.ts` 的 1/2/5 手控件，本地键 `playgo.recent`，默认 1。`GoBoard.setHistory(moves, end)` 从当前手倒序取最近的非停着手，编号用原手数。复盘只传已重放前缀的终点，不能泄露后续着手。已提走的子不标，同点重下取最新手数。开局摆子不计手数，点目时让位给死子标记。

- **推荐选点与色阶**　`settings.HINT_MOVE_COUNT=5` 与前端 `HINT_LETTERS="ABCDE"` 的长度一致。对局与复盘按同一引擎顺序取前五个落点，不补齐。绿色圆内居中显示字母，文字用浅色和松绿描边。仅 `order === 0` 的落点画金色双环。`recommend_pass` 优先，左栏显示停一手，棋盘和列表不显示次选。棋盘与侧栏悬停互相高亮并显示两项损失。`hintBackground` 按胜率损失 3～25 个百分点、目差损失 1～7 目分别线性降低不透明度，取较浅者，最低 25%。
- **统一评级**　`frontend/src/move-grade.ts` 的 `assessMove` 服务 A–E、实战下一手、上一手和复盘本手分析。命中 `topPick`（含停一手、0 点）标一选。其余按落子方比较落子前引擎一选和目标着手的估计，黑方取一选减目标，白方取目标减一选。胜率差乘 100 成为百分点，目差直接相减，分别截断负值。两项同时低于 1pp、0.5 目为好手，达到 1/3/8/15pp 或 0.5/1/2/5 目分别为本手、缓手、疑问手、恶手，取较差者。禁止先按界面精度舍入。缺完整一选时两项共同退回落子前局面，目标估计不完整不猜评级。标签为 PlayGo 参考值，目损导致降档时显示损目。

- **上一手评价**　`hint-history.ts` 在对弈、试下和复盘读取第 N 手 `moves[N-1]`，包含 0 点和停一手，N=0 隐藏。按实际落子方把第 N 手后的实时根胜率换算为上一手胜率。评价基准取 N−1 局面，与复盘「实战」第 N+1 手分开。前端仅为此保留最近 32 个局面报告，键含对局 ID 或棋谱文件和开局设置、路数、贴目及完整着法前缀。校验行棋方，引擎事件清空。有上次推荐优先复用，其次取整谱已有的完整一选，首报后仍缺前局面才并行补算一次，沿用推荐的取消信号，失败仍显示落子后胜率。
- **上一手快搜**　`GET /api/game/hint?previous=true` 由 `HintService.previous` 以末手颜色分析去掉末手的真实历史，保留摆子、路数和贴目。沿用 GPU 200 / CPU 80 visits，绑定当前引擎，纳入 `cancel_stale` 和 `cancel_all`，不重启引擎、不写当前局面缓存。空盘或局面已变返回 null，成功时 `move_count=N-1`。旧服务忽略参数会返回 N，前端拒用。复盘复用 `GET /api/review/hint?file&moves=N-1`。接管成功后 `carryReviewHints` 核对棋谱、尺寸、贴目和接管前缀，仅将接管点和前一局面的已有报告关联到新对局，保留点击试下时的一选判断。
- **胜率变化**　`hint-style.ts` 的 `winrateChange` 对前后胜率按同一落子方换算，以落子后减落子前，乘 100 得到百分点，最后保留一位小数。A–E 和实战下一手均以当前第 N 手后的根胜率为基准，上一手以第 N−1 手后的根胜率为基准。候选间的差距只用于相对评价和色阶。JSON 与 NDJSON 的 `pass_winrate_black` 取自停一手自身的 `moveInfos`，缺失时不虚构变化。变化图冻结本次根胜率和候选，只允许补齐待返回的前局面或实战分析。回归见 `frontend/tests/hints.test.mjs`、`backend/tests/test_hints.py` 和 `test_katago.py`。

- **只读变化图**　推荐的 JSON 与 NDJSON 候选带 `pv`，来自 [KataGo moveInfos.pv](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md)，按实盘路数转为落点数组，首项是该候选，停一手为 null。`pvVisits` 是访问次数，不能当落点。推荐流请求 `analysisPVLen=20`。点击候选行冻结该次报告，`POST /api/hint/variation` 提交 `{game_id 或 file, moves, pv, limit}`，`limit` 为候选之后的 10 或 20 手，默认 10，偏好键 `playgo.replies`。响应为 NDJSON，每批 `{moves:[{color,point,captured}],done}` 是含候选的完整前缀。来源已变化返回 `variation.stale`，流内错误沿用 `{error:{code,args}}`。

- **变化图隔离**　`variations.py` 用独立 Board 重放真实历史和开局摆子以校验提子与劫。能覆盖所选手数就不再搜索，否则沿末端用同一 KataGo 续算（GPU 200 / CPU 80 visits），双停结束。独立请求不改变实战、计时、整谱曲线或推荐缓存。画面只覆盖棋盘副本，首手显示候选字母或实战标记，应手从 1 编号，停一手计步。左右键和滑块只控制预览，预览时禁止实际点击落子和 Ctrl+Z。退出、换线、换手、换谱、切屏、重建语言时终止旧流。退出即恢复当前推荐。回归见 `tests/test_variations.py`、`tests/test_hints.py`。

- **复盘实战下一手**　仅复盘开启推荐且当前手数 N 未到谱尾时，`review.ts` 从 `detail.moves[N]` 构造独立 `PlayedMove`，左栏实战行与普通候选共用交互样式，手数用次要文字。棋盘单独出现的实战点复用圆形推荐标记，松绿底 55% 不透明度，显示「实」或 P。与 A–E 同点时仅在字母下方加小点，保留候选原色阶和一选金色双环。变化图中的实战落子仅标「实」或 P，沿用普通末手圈。AI 首选停一手仅隐藏 A–E。原谱停一手保留实战行，棋盘不画落点。实战胜率按原谱落子方换算，同色同点优先复用实时候选的胜率和主线，其余读取 `analysis.positions[N+1]`。若尚未分析到，单次调用 `GET /api/review/hint?file&moves=N+1` 补算，复用推荐请求序号和取消信号，不覆盖当前局面的推荐、归属和曲线。
- **实战评价与复盘**　`PlayedMove` 中胜率与目差取同一来源，预览中也成对补齐。JSON 与 NDJSON 的 `pass_winrate_black`、`pass_score_lead_black` 保留停一手自身的估计。整谱 WS 进度与缓存的 `best` 包含 `point/winrate_black/score_lead_black`，`point:null` 代表首选停一手，`best:null` 代表无一选，不能用次选代替。缓存头 `pick_version:2` 参与复用校验，旧曲线可暂时显示并自动重算。`HintPanel.onDisplay` 把当前或冻结的报告交给 `renderMoveInfo`，使左右栏对同一手的评价一致，关闭推荐后用整谱前后局面。实时分析不回写曲线。测试见 `frontend/tests/hints.test.mjs`、`backend/tests/test_review.py`。
- **实战变化校验**　实战行的 `POST /api/hint/variation` 附带 `played:true`，`moves` 仍传 N。`main.py` 验证 `file`、谱尾及 `pv[0]` 与原谱下一手是否相符，过期返回 `variation.stale`。仅此模式允许首手为 null。首手颜色取自原谱，后续为 AI 主线，不能泄露原谱未来着手。回归覆盖白先提子、停一手、错误来源和越过谱尾。

- **推荐开启反馈与在途共享**：对局按钮用`aria-pressed`反映开关，开启后同步显示计算中或等待玩家回合；`hint-sec`的`aria-busy`跟随请求/搜索状态，错误、空候选和语言重建不得停留在“开启下方按钮后显示”。同一完整推荐缓存键的HTTP请求共享`_running`中的一项`_HintSearch`，新订阅者立即取得已有进度，每个订阅者独立容量1队列接收广播，避免单GPU长搜索重复排队。仅最后一个订阅者断开才停止共享查询；棋局变化/引擎切换仍主动取消整项搜索。测试覆盖共享结果、断开隔离和全局取消；浏览器验证延迟首批、失败、语言切换与连续开关。

- **推荐取消/预算/缓存**：前端`api.streamHint`使用AbortController，首批32秒网络兜底，之后仅在visits增长时续期17秒，无固定总时限；对局请求按完整局面键去重，复盘按请求序号隔离。关闭/导航/离屏取消旧HTTP流。`HintService`登记在途搜索和局面校验函数；后端在成功落子（含AI）、停一手、悔棋、新对局、接管、点目、认输、超时等变更之后`await cancel_stale()`，先取消旧任务并写出KataGo `terminate`再广播/调度，绝不依赖客户端断开；不等待引擎终止确认，迟到回复仍按会话与完整前缀隔离。切换/重启/退出先`cancel_all()`，流另每0.25秒校验局面和引擎实例。仅正常到达visits上限的结果进入LRU缓存（最多64个），键含引擎实例、对局UUID或棋谱mtime、完整着法、行棋方、尺寸、贴目；中断/无进展/错误不入缓存，与旧JSON缓存独立。`ENGINE_MAX_VISITS`统一启动与查询上限，查询扣除`num_threads`预留并行收尾；这是应用配置上限，不是模型固有参数。`ensure_started`对创建者也shield启动任务，仅在真正结束后清除`_starting`，防取消等待者孤儿化半启动进程。回归见`tests/test_hints.py`。参考本机Just Go日志中的连续`kata-analyze`，协议遵循[KataGo Analysis Engine](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md)，未复制Just Go代码。

- **对局页的路由约束**　`applyState()` 可在后台更新对局数据，只有 `screen-play.active` 时才显示顶栏对局角标、点目侧栏和终局弹层。`deactivatePlay()` 隐藏角标，避免返回原谱或在复盘切换语言后仍显示「复盘试下」。

- **菜单恢复入口**　所有返回菜单的路径经 `showScreen("menu", focus?)` 统一回到顶部并调用 `refreshMenu`。先用内存状态显示独立的「回到对局／试下」和「回到复盘」，再从 `GET /api/state` 补齐。请求序号、当前屏幕和等待前的对局对象共同防止旧响应覆盖新 WS 状态。`state` 和 `review-loaded` 事件只刷新入口，不干扰棋谱库。对局入口仅在未终局时显示，恢复画面不调用 `/api/game/resume`（该接口只用于退出点目）。`review.ts` 用当前棋谱与游标恢复复盘，在 `sessionStorage` 的 `playgo.review` 保存文件名、双方姓名、路数、手数和总手数供同标签页刷新后恢复，禁用存储时退回内存。无游标时可从试下的 `review_source` 返回。棋手名用 `textContent`，不能拼入 HTML。

- **试下悔棋**　仅 `cfg.takeover` 时 `GameSession.undo()` 一次移除末尾所有停一手和最近一手实际落子。只剩停着时清至第 0 手，较早的停着保留，允许退入原谱前缀。用 `point is not None` 区分左上角和停一手。只重建一次盘面和劫历史，`/api/game/undo` 的 `undid` 返回实际撤销总手数，`review_source` 不变。若旧服务仍对试下尾部的停着只退 1 手，前端每次补退前校验对局 ID、状态和完整剩余前缀。只读复盘的 Ctrl+Z 通过 `beforeLastStone` 移动游标，不修改后台对局，方向键照常逐手回放。变化图预览拦截 Ctrl+Z。回归见 `tests/test_game.py`、`tests/test_review.py`。

- **复盘往返与异步隔离**：接管快照新增 `review_source: {file, moves} | null`（配置中存 `(file, moves)`），对局页与终局弹层的「返回原复盘」恢复该棋谱的接管手数；`open-review` 事件兼容文件名字符串与 `{file, moves}`。对局 ID 使用 UUID，避免同秒重复接管被当成同一盘。复盘加载用请求序号隔离，推荐同时校验请求序号、文件和手数；对局推荐/形势按对局 ID + 完整着法序列校验，后端响应手数/轮次在等待前捕获，旧查询完成不得写入新对局缓存。接管前先验证棋谱前缀，成功后再取消原 AI；AI/点目异步回复还需校验会话身份。复盘 `reapplyReview()` 必须先恢复棋盘尺寸再重放局面（包括语言切换）。回归测试见 `backend/tests/test_review.py`。

- **子进程行上限陷阱**：KataGo 单行 JSON 响应可达 135KB+（visits 越大越长），`create_subprocess_exec` 必须传 `limit=2**22`——asyncio `StreamReader` 默认 64KB 行上限会让 `readline()` 抛错**静默杀死读取任务**，表象是随机"分析超时"且引擎永久失聪（小预算不易触发，最强档大响应会触发）。查询超时按 visits/后端用 `auto_timeout` 估算，勿回退固定 60s。
- **Windows 下 uvicorn 禁用 `--reload`/`--workers`**：uvicorn 的 `Config.use_subprocess = reload or workers>1`，一旦成立，Windows 强制 `SelectorEventLoop`——asyncio 子进程直接 `NotImplementedError`，KataGo 永远起不来（表象：预热即抛 Task exception was never retrieved）。开发/调试一律单进程无 reload（`dev.bat` 同理），改后端代码就重启。
- **坐标三套体系**：内部 `point = y*size+x`（左上原点、y 向下）；KataGo `Q16`（字母跳 I、从底部数行）；SGF `pd`（a–s 不跳）。`katago.py` 与 `sgf.py` 负责各自的转换，其他文件格式的坐标在 `record_import.py` 统一换算。`ownership` 向量下标即内部坐标（行优先、y 从上）。
- **一律黑方视角（引擎侧已钉死，勿再翻转）**：官方 cfg（v1.13+）含 `reportAnalysisWinratesAs=BLACK`，引擎输出的 winrate/scoreLead/ownership（含 moveInfos）**本身就是黑方视角，与轮谁走无关**；`start()` overrides 已显式钉死该值防未来 cfg 变更。`_normalize` 只做字段映射，**绝不按 to_move 翻转**——曾误当"行棋方视角"翻转过，症状是复盘胜率曲线在 50% 上下锯齿、轮白时形势/死活判断黑白颠倒（`rootInfo.currentPlayer` 可核对行棋方，但视角不依赖它）。冒烟/校验视角要取"棋子本点"归属：2-2 点等常因预期点三三入侵被网络判给对方，符号不定，不能当断言点。复盘缓存 `*.analysis.json` 带 `"perspective":"black"` 标记，缺标记的旧文件在 `record_detail` 一律视为未分析。**推荐展示按行棋方换算**。对局和复盘的棋盘色阶、悬停及左栏胜率统一取行棋方视角（`sideWinrate` 和 `assessMove`），后端 DTO 与复盘整谱胜率曲线保留黑方视角。
- **错误协议**：后端不产出任何用户可见文案——异常（`errors.py` 的 `PlayGoError` 系）携带稳定 `code` + `params`，REST detail 与 WS error 事件下发 `{"code","args"}`，前端 `i18n.errText` 查词典组词。新增错误必须两侧同步（`errors.py` ↔ `ERR_KEY` 表 ↔ 两份词典）。
- **i18n**：`frontend/src/i18n.ts` + `locales/zh.ts`（键权威）+ `locales/en.ts`（`Record<keyof typeof zh, string>`，tsc 强制键齐全）。`t()` 只能渲染期调用；语言切换时 `main.ts` 重建三屏并 `reapplyPlay()/reapplyReview()` 重放状态。
- **段级位难度**：`settings.DIFFICULTY_PRESETS` 为20K/15K/10K/5K/1K/1D/3D/5D/7D/9D及 `max`（11档），默认快速练习 `10k`。遵循 [官方 Human SL Guide](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md#human-sl-analysis-guide)，同一引擎进程在文件存在时附加 `-human-model b18c384nbt-humanv0.bin.gz`（可选下载项 `human-model`，约95MB，不影响CPU/GPU主包安装判定/缺省推导）。人类棋风（`ai_style=human`）请求单独传 `includePolicy=true` + `overrideSettings={humanSLProfile:rank_*, ignorePreRootHistory:false}`，用64 visits主网络辅助停一手，其余按完整 `humanPolicy` 原概率采样（包含所有合法落点，排除pass、负值、非有限值，并重放本地Board过滤超级劫等非法着）；禁止截搜索候选/改温度/缺模型时静默回落最优点。`Analysis.top_is_pass` 保留搜索第一候选的pass，`best_moves`仍为不含pass的推荐列表。`max` 取主网搜索最优着并尊重pass，GPU800/CPU160 visits。推荐/形势/复盘不传human profile，不受等级影响。快速练习（默认`ai_style=rank`）由`strength.py`适配KaTrain Calibrated Rank：完整主网`policy`、1 visit、按等级/合法点比例确定均匀无放回抽样数量后取策略最高者，带关键着与pass前五/收官保护；仅提供15K/10K/5K/1K/1D/3D和max，不外推20K或5D～9D，标为估计棋力且未经本项目实战校准。KaTrain许可附于`docs/licenses/KATRAIN-LICENSE.txt`。人类棋风在 9、13、19 路均可用，`_choose` 必须按实际 `size * size + 1` 校验 humanPolicy（末项为停一手），长度不符不得降级。[小棋盘训练数据相对有限](https://github.com/lightvector/KataGo/issues/1020)，开局时提示实际棋力可能不同。
- **等级标注与协议**：等级是官方人类棋风目标，未经本项目实战校准，尤其高段可能低于目标，不对应中国考段或任一棋站等级（9D不是职业九段）。CPU/GPU共用18块384通道人类网络，主网络可选 b10c128、b18c384nbt 或 tf3-b11c768，规模与预算不等于固定段位；前端 `difficulty.ts` 统一标注，开局弹窗显示实际主模型/规模/预算，对局侧栏随引擎广播更新。`/api/engines/status`与引擎WS新增 `difficulties:[{id,strategy,visits,cpu_visits,quick}]`、`human_sl:{model,installed,loaded,size_mb}`，`engine`新增 `human_model`。旧 `easy/medium/hard` 仅兼容映射为 `15k/1d/max`（非棋力等价）；新对局请求/快照新增`ai_style:rank|human`，SGF AI名字记录模式；新对局先验证等级/模式组合、人类模式的模型再取消旧AI，失败保持原棋局。新增错误码 `game.bad_difficulty`、`engine.human_model_required|human_policy_missing`。另有`game.quick_rank_unavailable`、`engine.policy_missing`。回归见 `tests/test_difficulty.py`与`tests/test_strength.py`。
- **下载线程回调**　`DownloadManager` 在 `asyncio.to_thread` 执行下载，进度通过主循环 `loop.call_soon_threadsafe` 创建 WS 广播任务。成功后重启引擎以加载新文件。刚落盘但完成钩子未重启时，段级位查询会检查已加载模型并补重启。GPU 就绪可能晚于推荐首报时限，对局与复盘收到引擎就绪事件后，仅为当前仍开启且没有结果和在途请求的局面补发推荐。收到 `engine_restarted` 清除旧实时归属与推荐，保留棋谱与整谱分析。
- **死活判定**复用 analysis 的 `ownership` 向量（对方地盘上的己方棋子超阈值判死），玩家可点击改判。胜负结果只传 `reason/winner/margin` 枚举数值，文案前端组合。
- **停一手与点目**　普通对局连续两次 `/api/game/pass` 会进入 `scoring`。试下时 `GameSession.pass_move()` 根据 `cfg.takeover` 跳过自动点目，保留每次停一手的记录、轮转和悔棋能力，包括原谱末手为停一手的情况。两种模式都可主动调用 `/api/game/score`，进入点目后共用 `auto_scoring()`。引擎异步返回时须复查会话身份和 `status == scoring`，避免把已恢复的对局拉回点目。「确认结果」走 `/api/game/confirm-score` 终局。「继续对弈」走 `/api/game/resume`，不撤手数，时钟重新起算。悔棋只在 `playing` 有效。
- **复盘点击试下**　棋谱详情的 `takeover_with_move: true` 表示支持首手落子。旧服务会忽略未知字段，缺此标记时仅保留按钮接管。`board.ts` 对复盘和对局复用空点检测与悬停预览。`review.ts` 用 `takeoverPending` 防重复提交，点击空点发送 `POST /api/review/takeover {file, moves, point}`，按钮省略 `point`。后端先在临时会话上 `seed_moves()` 重放前缀，再对非空 `point`（含 0）调用 `g.play(g.to_play, point)`。全部成功后才取消原 AI、替换对局并广播。前端直接用响应快照进入对局页，不再追加落子请求。`review_source.moves` 始终指向首手试下之前。接管会替换当前对局，沿用原谱贴目、尺寸和姓名，双方由玩家执子，不限时，终局 `finalize_game` 跳过存谱。回归见 `backend/tests/test_review.py`。
- **复盘推荐**　`GET /api/review/hint?file&moves` 对棋谱第 N 手后的局面实时分析，响应同 `/api/game/hint`，`to_play` 为该局面行棋方。前端按 `move_count === curIdx` 丢弃过期响应。所有 `engine.analyze/pick_move` 调用**必须显式传 `size` 与 `komi`**（对局来自 `g.board.size`/`g.cfg.komi`，棋谱来自 `sgf.size`/`sgf.komi`）。默认值是 19 路 + 7.5 贴目，接管小棋盘或非标准贴目时漏传会分析错局面，ownership 长度还会越界。
- **引擎不入库**：`backend/engines/` 下的 exe/模型/choice.json 均 git 忽略，运行时从官方源按需下载；打包发行时必须随附许可文本（`docs/licenses/`），`package.bat`仅白名单收集`bundled/eigen-v1.19.0`和`g170e-b10c128.bin.gz`，不复制 GPU 引擎、NVIDIA 运行库、GPU 或 Human SL 模型、日志或打包机的`choice.json`；不因打包机已下载大模型而增大发行包。CPU包缺失时打包明确失败。OpenCL新增模型调优缓存`**/KataGoData/`忽略入库。

- **自动整谱复盘与实时推荐独立**：进入棋谱时前端自动 `POST /api/review/analyze {file,force:false}`，手动按钮传`force:true`可重算/重试。后端先登记同谱任务再异步启动引擎，重复请求返回`already_running/progress/analysis`恢复完整进展。`settings.review_visits(is_gpu=...)`直接读取最高难度预算（GPU800/CPU160），从起始局面到终局逐个分析N+1个棋谱前缀；整轮绑定同一引擎实例，切换/退出则报错，不混用模型。`review_progress`新增`visits/position`，每局面完成先更新任务progress再广播，前端逐点补曲线并显示进度/预算；部分曲线横轴仍按整谱总手数固定，尚未分析的手数不可假冒最后一个已分析点。完成后原子替换`*.analysis.json`，`review_done`触发重载；失败保留旧完整文件，按钮解除禁用可重试。缓存除`perspective:black`外记录`model/backend/record_mtime_ns/visits`，只有同模型/后端/棋谱mtime、完整N+1点且预算足够才复用；旧64visits及缺元数据文件自动升级，低预算旧曲线可暂时展示。`review.ts:drawCurve()`横轴为`position.n`，纵轴固定黑方胜率（上100%/中50%/下0%），相邻点直线连接、不平滑、不按行棋方翻转。分析允许后台继续，完成/失败后释放任务内局面数据；当前局面的连续推荐不会回写整谱曲线。后端回归见`tests/test_review.py`（CPU/GPU预算、前缀/贴目/尺寸、增量进度、缓存升级/强制重算、同谱去重、切换/失败不覆盖）。

- **复盘曲线尺寸与点击坐标**：`#rv-curve`必须用CSS约束到侧栏实际宽度，不能让536px固有宽度被`.panel{overflow:hidden}`截掉右半段。`drawCurve()`按`getBoundingClientRect()`的CSS尺寸作图，像素缓冲按DPR放大并`setTransform`，点击换算同样使用CSS像素和8px边距；`ResizeObserver`在尺寸变化后重绘，语言重建前断开旧observer。曲线区不收缩，逐手分析区`min-height:0;overflow-y:auto`，横轴始终按整谱总手数，显示起点/当前/末手标签。棋谱库面板禁止flex收缩，短窗口通过外层滚动保留导入按钮。浏览器回归使用420手、1365/1024/900px窗口、DPR2，确认末端坐标及首尾点击。

- **本地棋谱导入**　棋谱库和复盘页复用 `record-import.ts`。向 `POST /api/records/import?filename=...` 提交原始字节（SGF 用 `application/x-go-sgf`，其他格式用 `application/octet-stream`）。后端按 `RECORD_IMPORT_MAX_BYTES=2MiB` 逐块限流，文件名只取扩展名。成功后写独立的 `records/imported/<UUID>.sgf`，前端收到 `{file}` 再触发 `open-review` 和自动分析。导入本身不改对局、不调引擎，失败不落盘。外部字段进 HTML 模板前用 `escapeHtml`，姓名优先用 `textContent`。沿用 `record.bad_extension|too_large|invalid_sgf|unsupported_sgf` 协议及双语词典。
- **格式转换**　`record_import.py` 支持 SGF 和 GIB、NGF、UGF/UGI 的实战主线。后四种先转换基础元数据、初始棋子和着手，不合入讲解或变例，不补本地对局日期/用时/版权。GIB、NGF 按格式固定摆子，NGF 的 GI 头和普通头黑白顺序相反，UGF 只有 `CoordinateType=IGS` 翻转纵坐标。用 [Sabaki 测试数据](https://github.com/SabakiHQ/Sabaki/tree/master/test) 交叉检查。转换后与原生 SGF 共用合法性校验。
- **SGF 兼容性**　上传、棋谱列表和详情均按字节读取。优先 BOM，然后探测首盘根 CA，缺省 UTF-8 再 GB18030。保留原 SGF 的注释和分支，仅按真实根属性位置更新副本的 CA 和需要转换的 KM。重复 AP、注释和列表属性可读，B/W、尺寸、贴目等单值属性重复须拒绝。仅在根 AP 含 foxwq 时转换野狐贴目（375/750→7.5、325/650→6.5、让子且为 0→0.5），避免误改普通 SGF。[野狐贴目示例](https://github.com/SabakiHQ/sgf/issues/11)。校验完整树，取第一盘的第一条主变，限定 GM=1、2～19 路方盘、有限贴目，支持空串、tt 和 pass 停一手。
- **第 0 手与接管**　首手前的 AB/AW/AE（含矩形范围）、PL 与 HA 共同确定 `initial_stones` 和 `initial_player`。SGF 让两子及以上要求实际黑子数与 HA 相符，不猜坐标。拒绝中途改盘或覆盖行棋方。详情返回 `initial_stones: [{color, point}]` 和 `initial_player`，前端重放前先摆子。Board 以该局面初始化劫历史，GameConfig 在接管、悔棋时复用它。整谱、单次和流式推荐、接管后的形势判断通过 [KataGo initialStones 和 initialPlayer](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md) 传入，摆子不计手数。回归见 `tests/test_record_import.py`、`test_review.py` 和 `test_hints.py`。

- **复盘缓存与升级**　野狐、让子、有开局摆子或白先的棋谱在 `*.analysis.json` 记录 `opening`（贴目、先手、摆子）。缺失或不符时不展示旧曲线，打开后重算。普通黑先对局沿用以前的缓存，兼容 Windows 路径分隔符。旧服务缺少初始局面字段时，前端按空盘和首手颜色重放。

- **形势判断与推荐并行**　CPU 和 GPU 均用同一 KataGo 进程的 `numAnalysisThreads=2`，避免长推荐占满所有分析位置。两个 NDJSON 推荐流都携带按黑方视角保留三位小数的 `ownership`。对局优先复用当前完整局面的归属，没有结果时独立请求 `/api/game/territory`，迟到的快速请求不能覆盖实时结果。形势与推荐分别管理开关和请求取消，悔棋由 WS 新局面刷新。复盘优先展示整谱当前手的归属，未到该手时暂用实时结果，换手换谱时清除，不改曲线。棋盘上正值黑地、负值白地，空点绝对值低于 0.12 隐藏，推荐点不叠色。`board.ts` 在棋子上层绘制死子方块，阈值与 `AppState.auto_scoring()` 一致，黑子归属低于 −0.25 画白方块，白子高于 0.25 画黑方块，最近落子带编号时死子方块移到右下角。形势预览不改 `dead_stones`，点目保留人工改判和叉号。回归见 `tests/test_hints.py` 和 `tests/test_katago.py`。

## 代码风格

- 后端 ruff `select=["ALL"]` + pyproject 中按项豁免；行长 100，target py311。全角标点合法（RUF001-3 已忽略），注释/文案用中文。
- 提交信息：中文 conventional commits（`fix:`/`feat:`/`docs:`/`chore:`/`ui:` 等）。
