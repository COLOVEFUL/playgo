# 棋谱兼容与整谱复盘

源码仓库中的行为入口为 [棋谱](../../openspec/specs/game-records/spec.md)、[复盘](../../openspec/specs/game-review/spec.md) 和 [试下](../../openspec/specs/trial-play/spec.md)。接管与回退见 [对局状态](game-state.md#复盘接管与菜单)，实时分析另见 [AI 分析](ai-analysis.md)。发行包仅包含已构建的前端，本文的规格与源码链接面向源码仓库。

## 库内文件与导入

本机人机对局使用 `CP[IfGo]` 与 `IGHC[B]` 或 `IGHC[W]` 配对记录人类执色，旧谱仍按 `CP[PlayGo]` 与 `PGHC` 读取。无对应标记、标记混用或文件位于导入目录时，复盘不据此默认选择黑白方。旧谱无需重写。

棋谱索引见 [library.py](../../backend/src/ifgo/library.py)。启动、存谱、导入、分析完成后后台更新。按相对路径、修改时间、大小及文件状态识别增量。前台列表定期检查外部更改，显式刷新按内容摘要核对同名替换。文件读取、重放和磁盘缓存都交给工作线程。进程内按批发布，先给最近的 30 份。索引保存在 `records/.record-index.json`，续看位置保存在 `records/.record-views.json`。首次读取会迁移旧索引的 views，独立文件损坏时先隔离原件。索引损坏时重建，原谱是详情与接管的最终依据。

- `GET /api/records?offset=0&limit=30&meta=true` 返回 items、total、scanning、scanned、found、invalid、revision 和 error。省略 meta 返回数组，limit 范围 1–100。加 `refresh=true` 可请求内容复核。
- `POST /api/records/cursor` 提交 file、record_version 和 moves。只对匹配的版本记录查看时间与位置，页面换谱、离开或停止移动游标时提交。最近位置为同一台服务共用。标签页入口带版本，每次重新读取详情，版本缺失或变化从第 0 手开始，删除源谱后清除无效入口。
- 索引与详情共用 `review_cache.read_analysis` 核对视角、开局和完整局面。已结束任务的旧状态不能替代有效的缓存。扫描失败与写入失败独立记录，持久化失败后即使目录没有变化也在下次扫描重试，写入成功才清除该告警。

[sessions.py](../../backend/src/ifgo/sessions.py) 的 `SessionCoordinator.finalize` 对普通终局调用 `save_record`，写入 `records/YYYY-MM-DD/NNN-结果.sgf`，文件冲突时另取名称，随后广播 `saved`。试下跳过存谱。列表按相对文件路径提供元数据，跳过不可读或无法解析的文件。详情限制为库内已存在的 SGF。

正式终局先原子写入带校验值的 `records/.pending-result`，固定对局 ID、日期、文件名与完整 SGF。再将刷盘后的棋谱以不覆盖方式发布，核对恢复文件所属对局后清理进度，最后删除待写记录。启动优先处理待写终局，失败时保留重试入口并阻止换局。同名同内容可以继续清理，同名异内容保留原件并报错。若连待写记录也无法写入，结果暂留内存，须在退出前重试。回归见 `backend/tests/test_result_recovery.py`。

[record-import.ts](../../frontend/src/record-import.ts) 供棋谱库和复盘页复用。`POST /api/records/import?filename=…` 只用文件名后缀，直接上传原始字节，SGF 用 `application/x-go-sgf`，其他格式用 `application/octet-stream`。前端预检，后端按块累计，超出 `RECORD_IMPORT_MAX_BYTES=2 MiB` 返回 413。扩展名、结构或不支持的格式错误返回 400。错误码见棋谱规格及两份词典。

验证成功写 `records/imported/<UUID>.sgf`，返回 `{file}`，随后界面发 `open-review` 打开复盘，独立触发分析。导入接口本身不启动搜索、不改变对局。姓名优先赋给 `textContent`，外部字段进入 HTML 模板前用 `escapeHtml`。

## SGF 解析

[sgf.py](../../backend/src/ifgo/sgf.py) 负责坐标、编码、主线和副本。上传、列表、详情都按字节读取。

1. BOM 优先。否则探测首盘根节点真实的 `CA`，GB2312 与 GBK 按 GB18030 兼容读取。没有可用声明时先试 UTF-8，再退至 GB18030。多字节尾字节可能碰到右方括号或反斜杠，不能简单搜索首个同名字符串。
2. 解析器遍历整棵树，保留重复的 AP、注释与列表值。同一节点的 B、W、CA、GM、SZ、KM、HA、PL 各只允许一个值。主线节点不能同时落黑白。完整结构须可解析，落子合法性校验针对首盘第一主变。
3. 只支持围棋，`GM` 缺省为 1。尺寸限 2–19 路方盘，接受等宽高写法。贴目须有限，可读逗号小数。空串、`tt`、`pass` 为停着。副本按根属性的实际位置倒序改写 CA 和需要转换的 KM，确保注释和变例留在原处。
4. 仅首盘根 AP 的应用名为 `foxwq` 时使用野狐换算。375、750 对应 7.5，325、650 对应 6.5，让子且 KM 为 0 对应 0.5。其他来源不凭数值猜格式。[原有野狐贴目示例](https://github.com/SabakiHQ/sgf/issues/11)
5. 首手前按节点处理 AB、AW、AE 的单点和矩形范围，PL 指定先手，HA 至少为 2 时实际黑子总数必须相符。已开始后拒绝增删棋子或指定行棋方。存在首着则以其颜色为准并核对 PL，空谱按 PL 或让子默认先手。开局摆子不计入手数。

详情带 `initial_stones: [{color, point}]` 与 `initial_player`，回放先铺初始盘再重放。旧服务缺字段时按空盘和首着颜色回退。`Board` 从初始局面登记劫历史，`GameConfig` 在试下、悔棋时沿用。单次及流式推荐、形势和整谱搜索都传实际尺寸、贴目及 [KataGo 初始局面参数](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md) `initialStones`、`initialPlayer`。

## 格式转换

[record_import.py](../../backend/src/ifgo/record_import.py) 先按 UTF-8（可含 BOM）读取，失败后 UGF 系列尝试 CP932，带中国标记的 GIB 或 GI 头尝试 GB18030，其余尝试 CP949。转换结果只带基本元数据、初始棋子和主线，再走同一 SGF 校验。不导入讲解变例、用时，也不补写本机日期或版权。

| 格式 | 常见差异 |
| --- | --- |
| GIB | `STO` 落子、`SKI` 停着，贴目和分差字段按十分之一目换算 |
| NGF | 双 GI 头先黑后白，普通头先白后黑。保留可能为空的标题行。无让子且贴目是整数时加半目 |
| GIB、NGF | 让子按固定布局，支持 9、13、19 路的 2–9 子，第三子在左上。不要套用到原生 SGF |
| UGF、UGI | 只有 `CoordinateType=IGS` 翻转纵坐标，空值与 JPN 保持原方向。手数 0 的记录用于开局摆子，YA、ZZ 表示停着 |

可用 [Sabaki 样例](https://github.com/SabakiHQ/Sabaki/tree/master/test) 交叉核对。不要把临时样例放入用户的棋谱库。

## 分析与缓存

任务登记按解析后的库内路径互斥，等待旧任务与其写入线程退出后重新读取源谱。别名共享同一条任务和缓存。整谱查询打开 `strict_review`，在通用字段映射前检查引擎原始报告，避免缺失值被默认值掩盖。每手在归属取整前核验着法坐标、胜率范围、有限估值及归属向量，发布前再核对整份。异常结果返回 `review.invalid_result`，保留原完整缓存。

- 进入棋谱自动 `POST /api/review/analyze {file,record_version,force:false}`。同谱共享在途任务。可传 `action=pause|resume|current`，只看当前手暂停整谱并开启推荐。已暂停任务可用 `force:true` 重算。HTTP 返回 `idle` 或 `job`。WS `review_status` 在 `job` 中同步排队、暂停及已恢复的前缀。缺号用只读 `GET /api/review/snapshot` 按路径和版本核对，详见[跨端契约](ai-analysis.md)。估时取最近最多 12 个样本。
- 整谱用异步锁串行，暂停让当前局面收尾后释放。按 [KataGo 的 priority 字段](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md) 给实战应答 100、前台默认 0、整谱 −100。不会抢占已开始的查询。
- 每手在工作线程追加带校验值的 `*.analysis.partial.ndjson`。恢复时逐行核对连续手数、尺寸、开局、原谱摘要、修改时间和大小、模型、后端、预算及一选版本。损坏时保留已有完整结果，旧谱内容不用于新的练习。完成后再次核对来源、引擎和文件，再发布完整缓存。
- `review_visits` 从最高档读取 CPU 160／GPU 800 visits。对 N+1 个前缀使用同一引擎实例，单次查询前后都检查实例，避免拼接不同模型。每个位置先更新进度再发 `review_progress`，含 `visits/position`。离页可继续，实时推荐不会回写曲线。
- 详情读取时首先检查 `perspective:"black"` 和 `opening`。野狐、让子、摆子或白先局的 `opening` 记录 `komi/player/stones`，不符或缺失就不展示。普通空盘黑先可缺省该项。旧低预算结果若通过这两项检查，可以暂显。
- 详情、索引和整谱作业共用路径核对。旧缓存及断点中的 Windows 反斜杠按正斜杠比较。相同路径向客户端一律返回库内规范路径，磁盘文件保持原样。不同目录的同名文件不能混用。自动复用还需文件路径匹配，`model/backend/record_mtime_ns/pick_version` 匹配，`visits` 足额且 `positions` 有 N+1 项。旧 64 visits 或缺元数据的结果自动重算。完成后用临时文件原子替换 `*.analysis.json`，`review_done` 触发重载。失败发 `review_error` 并允许重试，保留旧完整文件。两种结束路径都释放任务中的局面数据。

## 曲线与回归

[review.ts](../../frontend/src/screens/review.ts) 的 `drawCurve` 按 `position.n` 和整谱长度定位横轴，纵轴固定黑胜率，上方 100%、中线 50%、底部 0%。相邻点直连，不平滑。尚未算到的位置只画游标线，不借用其他手的圆点。轴下标明起点、当前手和总手数。

`#rv-curve` 的可用宽高由右栏分配，保留最小高度。尺寸取 `getBoundingClientRect()`，缓冲按 DPR 放大再 `setTransform`，点击仍按 CSS 像素和左右 8 px 边距反算。`ResizeObserver` 在缩放时重绘，换语言重建前断开旧观察器。桌面关键手长列表独立滚动。窄屏先显示棋盘和当前工具栏，随后显示实时信息及整谱分析。

状态旁的 `#rv-analyze` 直接携带 `force:true`、原谱路径和版本。排队或运行中隐藏并禁用重算，暂停后可重算或继续，失败可直接重试。模型与预算取自当前显示的整谱结果或已收到的实际进度。

在 `backend/` 运行 `uv run pytest tests/test_record_import.py tests/test_sgf.py tests/test_review.py tests/test_hints.py tests/test_variations.py`。浏览器复测建议沿用 420 手、1365／1024／900 px 宽、DPR 2，检查首尾点击、缩放和未完成曲线，并检查白先提子、切谱时迟到的响应。

游标写入只更新续看文件，由独立的异步写入任务合并请求。保存接口等待落盘，失败返回 `record.cursor_failed`。内容摘要不匹配的手数不得用于新谱。索引、游标均有独立内容校验，复盘缓存与数据备份见[交付指南](delivery.md)。
