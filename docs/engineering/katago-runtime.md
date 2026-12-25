# KataGo 运行、安装包与棋力

源码仓库按需求查 [引擎运行](../../openspec/specs/ai-engine/spec.md)、[安装与发行](../../openspec/specs/engine-packages/spec.md) 或 [棋力档位](../../openspec/specs/ai-difficulty/spec.md)。实时推荐的首报时限、共享与取消见 [AI 分析开发与排错](ai-analysis.md)。以下目录相对 `backend/engines/`，配置以 [settings.py](../../backend/src/playgo/settings.py) 为准。

界面用 [model-label.ts](../../frontend/src/model-label.ts) 解释 TF3、B18、B10、旧版 B6 和 Human SL。只在渲染时转换，未知型号显示中性名称。整谱与练习读取该次分析的模型和预算，首页和开局读取实际引擎。切换检测、整谱缓存、档位选择和练习请求均使用原始模型标识。

## 包与组件

[KataGo v1.19.0](https://github.com/lightvector/KataGo/releases/tag/v1.19.0) 的 Windows 程序与权重可独立更新。`engine_packages()` 注册包，`downloaded/` 存放权重。

| 包 ID | 程序目录 | 模型和附加项 |
| --- | --- | --- |
| `cpu` | `bundled/eigen-v1.19.0` | [g170e-b10c128](https://katagoarchive.org/g170/neuralnets/index.html)，文件 `g170e-b10c128.bin.gz` 约 11 MB |
| `gpu` | `downloaded/opencl-v1.19.0` | 经典 B18，`kata1-b18c384nbt.bin.gz` |
| `transformer` | 共用上述 OpenCL 程序 | TF3，`kata1-tf3-b11c768-s12802M-d6703M.bin.gz` |
| `tensorrt` | `downloaded/tensorrt-v1.19.0` | 共用 TF3，另需 CUDA Runtime 13.2.86 和 TensorRT 10.16.1.11 |

- `EnginePackage.runtime_exe` 仅让旧 CPU 与经典 GPU 在新程序未安装时沿用未带版本的目录。CPU 的 `runtime_model` 还可沿用 [lionffen b6c64](https://katagotraining.org/extra_networks/) 的 `lionffen_b6c64.txt.gz`。旧网面向 19 路，历史小盘实测出现过归属全零。可启动时仍需给出新网更新入口。
- TensorRT 使用官方 Windows x64 wheel，解压到 `downloaded/` 下各自版本目录，保留许可证。仅为该子进程的 PATH 前置 `settings.nvidia_dirs()` 中的两个目录。标志文件为 `nvinfer_10.dll`、`cudart64_13.dll`，不把运行库装进项目 Python 环境。
- `package_installed` 检查可运行的程序与模型，TensorRT 还检查所有依赖。下载项的 `installed` 按目标或解压标志文件判断。旧包可同时满足 `installed=true`、`active=true` 和 `missing` 非空。Human SL 单列，不参与主包优先级。

## 选择与回落

[引擎接口](../../backend/src/playgo/api/engine.py) 的 `POST /api/engines/select` 只允许已安装的 ID。未知或未安装分别报 `engine.bad_package` 和 `engine.package_not_installed`。`GET /api/engines/status` 与引擎 WS 事件提供以下判断依据。

| 字段 | 应如何解释 |
| --- | --- |
| `selected` | 显式偏好或当前推导的默认 ID。显式选择保存在 `choice.json`，缺失或损坏时按已安装包推导 |
| `available / starting` | 是否就绪、是否正在启动。GPU 首次调优可能持续几分钟 |
| `engine.version` | 从运行进程的日志识别，旧程序可能与下载目录的版本不同 |
| `packages[].active` | 同时比对后端与实际模型路径。单看 GPU 标志、后端或权重名均不够 |
| `packages[].missing / size_mb` | 缺失组件及其体积总和。共享项安装后两处都应刷新 |

先尝试显式选择，再按 `ENGINE_PRIORITY` 的 TensorRT → Transformer OpenCL → 经典 GPU → CPU 顺序尝试其他可运行包。回落不改写偏好。无已安装包时默认入口为 CPU，实际启动仍报缺包。显式切换或下载完成后重新读取偏好并推导默认值。

## 子进程与重启

一个常驻 `katago analysis` 进程通过标准输入输出的逐行 JSON 服务行棋、推荐、形势和复盘，启动预热 5 visits。OpenCL 与 TensorRT 都属于 GPU。代码见 [katago.py](../../backend/src/playgo/katago.py)。

1. CPU 就绪上限 120 秒，GPU 600 秒。单次查询的 `auto_timeout` 以 60 秒为下限，按后端和 visits 增长。渐进推荐单独监测进展，不能把 GPU 冷启动时限套给推荐流。
2. `create_subprocess_exec` 设置 `limit=2**22`。高预算 JSON 单行曾超过 135 KB，默认 64 KB 可能令 `readline()` 异常、读取任务提前退出，之后所有查询表现为超时。Windows 开发服务使用单进程，避免 `--reload` 或多 worker 导致不支持异步子进程。
3. 启动任务 `_starting` 由所有等待者共享，创建者也用 `asyncio.shield`，结束回调才清理。`restart()` 在 `_restart_lock` 内同步显式选择并等待在途启动结束，不能直接取消半启动的进程。
4. 停止或意外退出使挂起查询收到 `engine.exited`。经管理器的普通 `analyze/pick_move` 遇到它或 `engine.analyze_timeout` 时走 `_retry_on_wedge`，只重试一次。`restart(failed=...)` 在锁中核对失败实例，已切换则复用新实例。直接调用绑定实例的实时推荐、整谱分析等自有中止规则。
5. 切换或下载成功重启前取消推荐，之后清理单次推荐、形势和复盘快搜缓存，调用 `schedule_ai()` 再广播 `engine_restarted`。两屏清旧推荐及实时归属，保留棋谱和整谱结果。若引擎就绪晚于首报，当前页仅在仍启用、无结果且无在途请求时重发。

## 退出与回收

确认退出并写好进度后，`EngineManager.begin_shutdown()` 禁止启动、回落和查询重试。正在创建的进程先取得句柄，再从就绪检查返回并由管理器回收。关闭与切换使用同一把锁。等待子进程退出时保留管道读取，最后收回读取任务。只操作本实例创建的进程，不按名称结束其他 KataGo。

## 下载与发行

[downloader.py](../../backend/src/playgo/downloader.py) 的下载批次按项执行。工作线程由 `asyncio.to_thread` 驱动，进度先经 `loop.call_soon_threadsafe` 回主循环创建 WS 广播任务。[menu.ts](../../frontend/src/screens/menu.ts) 按下载项 ID 更新所有共享进度行。已有批次返回 `download.busy`，没有有效项目返回 `download.no_items`。

先写 `.part`，有有效 Content-Length 时校验长度，始终校验 SHA-256。压缩包在临时目录解开并确认标志文件，修复残缺目录时最后发布标志文件。校验失败报 `download.integrity`，清理临时下载，保留当前进程。已完成的单项可能已落盘，整批成功后才触发重启。

- 版本升级时同步版本、发布资产与 [TF3 权重校验值](https://katagotraining.org/api/networks/kata1-tf3-b11c768-s12802M-d6703M/)、双语界面、说明和 `package.bat`。忽略本地 exe、模型、选择文件、日志和 OpenCL 的 `**/KataGoData/`。
- `package.bat` 预检版本化 CPU 可执行文件和 `g170e-b10c128.bin.gz`，仅白名单复制 CPU 目录及该模型。保留 [许可说明](../licenses/THIRD-PARTY-NOTICES.md) 和许可文件。排除 GPU、NVIDIA 运行库、Human SL、日志与打包机偏好。脚本全新构建，在 `dist-app/` 中新建版本目录。按[工程交付](delivery.md)校验、准备及回退。
- `backend/` 下用 `uv run pytest tests/test_katago.py tests/test_engine_packages.py` 核对目录、共享、回落、重试和完整性。真实硬件验证用 `uv run python scripts/smoke_engine.py`，脚本只写临时选择文件，仍会占用引擎算力。核对实际回落包、小盘有效归属、候选和策略长度，不能只判数组存在。

## 对局棋力与标注

`GET /api/engines/status` 及引擎事件提供 `difficulties`（id、strategy、visits、cpu_visits、quick）、`human_sl`（model、installed、loaded、size_mb）、`default_ai_style` 和运行实例的 `engine.human_model`。模型刚落盘与当前进程实际加载有时间差。若人类段级位查询发生在下载完成回调重启之前，管理器会检查并补重启。

- `ai_style` 省略或为 `auto` 时，按 `human_sl.installed` 选择 `human` 或 `rank`。前端 [difficulty.ts](../../frontend/src/difficulty.ts) 对旧服务按安装状态回退，缺 `default_ai_style` 时提示旧快速算法。页面记住显式选择。开局弹窗展示实际主模型、网络规模、后端和搜索预算，侧栏随引擎状态更新。
- 新局先规范旧别名 `easy → 15k`、`medium → 1d`、`hard → max`。别名只作兼容。对局保存解析后的模式和等级，SGF 在 AI 方姓名中记录两者。切换引擎不改变已定策略，但可能改变快速练习强度。未知等级或模式为 `game.bad_difficulty`，不支持的快速档为 `game.quick_rank_unavailable`，缺人类模型为 `engine.human_model_required`。
- 人类棋风用可选的 `human-model`，约 95 MB。CPU、GPU 通过 `-human-model b18c384nbt-humanv0.bin.gz` 复用同一 18 块、384 通道网络。仅该请求传 `includePolicy=true` 及 `overrideSettings={humanSLProfile:rank_*, ignorePreRootHistory:false}`。主网用 64 visits 判断是否停着。`_choose` 先校验 `humanPolicy` 长度为 `size * size + 1`，再尊重 `top_is_pass`。否则排除末尾停着、非法点与非正或非有限权重，保留原比例，不截候选或调温度。缺有效策略报 `engine.human_policy_missing`，无合法着手可停一手。[Human SL Guide](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md#human-sl-analysis-guide)
- 快速练习只取主网 1 visit 的完整 `policy`。形状错误、含非有限值或没有任何正权重报 `engine.policy_missing`。通过整体验证后，按真实历史枚举合法点，保留正权重，停着并列最高也停着。其余点按 `p ** exponent` 抽样。[strength.py](../../backend/src/playgo/strength.py) 的列序对应 `QUICK_RANKS`，以模型文件名区分 TF3、B18 和轻量网。TF3 两后端共用参数，旧 lionffen 使用轻量网系数。不要恢复按一选概率、前二合计或停着进入前五强制选点的旧规则。历史许可见 [KaTrain](../licenses/KATRAIN-LICENSE.txt)。
- 两种策略都重放本地棋盘，过滤超级劫等非法点。试探必须原地恢复棋盘且不提交提子与历史，见 [合法性与回退](game-state.md#合法性与回退)。`max` 独立取主网首选，CPU 160、GPU 800 visits。`top_is_pass` 保留第一候选为停着的事实，`best_moves` 只含实际落点。分析请求不使用人类档案。

默认 10K，完整分档表见 [棋力规格](../../openspec/specs/ai-difficulty/spec.md)。目标和估计都不对应考段或棋站认证，9D 不能当作职业九段。高段实际水平可能偏低，[小棋盘训练数据较少](https://github.com/lightvector/KataGo/issues/1020)，开局提示实际棋力可能不同。主模型规模和 visits 也不能直接换算为固定等级。

在 `backend/` 运行 `uv run pytest tests/test_strength.py tests/test_difficulty.py tests/test_rules.py`。更换主模型时，安装 Human SL 后可运行 `uv run python scripts/check_ranks.py --rank 10k --pairs 6 --plies 150 --seed 42`。沿应用 `pick_move` 路径交换黑白，在 19 路、贴 7.5 目下以 200 visits 评估截断局面。正值表示快速方领先。结合落点分布和多种子对照解释，不能推算终局胜率或认证棋力。详见 [校准方法与历史结果](../rank-calibration.md)。

同一进程的两个分析线程由 [有界排队与诊断](ai-analysis.md#分析排队与本机诊断) 统一管理。短查询的排队超时与引擎已开始工作后的超时分开。排队饱和不触发引擎切换。
