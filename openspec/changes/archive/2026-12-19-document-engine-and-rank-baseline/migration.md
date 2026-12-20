# 引擎与棋力迁移对照表

2026-12-19 从第二批归档后的工作区开始，基线为 UTF-8、CRLF、18,588 字节。下表专题章节位于 `docs/engineering/katago-runtime.md`，校准方法与既有样本位于 `docs/rank-calibration.md`。

按迁移前根文件的行号和标题检索。下表关联本批增量，后续修改以根文件索引中的正式规格为准。

| 原行与标题 | 行为归属 | 技术专题与核对依据 |
| --- | --- | --- |
| 65 一个 KataGo 进程服务全部功能 | [ai-engine](specs/ai-engine/spec.md) | 包与组件、子进程与重启。`engine_packages()`、`KataGoEngine.is_gpu`、`main.py` 的预热和 `test_catalog_consistency` |
| 66 引擎选择和回落 | [ai-engine](specs/ai-engine/spec.md) | 选择与回落、子进程与重启。`test_default_choice`、`test_restart_after_download_and_fallback_preserve_choice`、`test_interrupted_query_does_not_restart_new_engine` |
| 67 版本与下载 | [engine-packages](specs/engine-packages/spec.md) | 包与组件、下载与发行。`downloader.py` 的 `_verify_download`、`_install_archive`、`test_verified_download_only_publishes_complete_engine` |
| 68 Windows GPU 运行库 | [engine-packages](specs/engine-packages/spec.md) | 包与组件、子进程与重启。`settings.nvidia_dirs()`、`KataGoEngine.start`、`test_shared_weights_and_distinct_active_package`、`smoke_engine.py` |
| 77 CPU 模型升级 | [engine-packages](specs/engine-packages/spec.md) | 包与组件。`runtime_exe`、`runtime_model`、`test_cpu_upgrade_keeps_offline_install_usable`、`test_legacy_exe_is_usable_until_versioned_upgrade` |
| 85 段级位难度 | [ai-difficulty](specs/ai-difficulty/spec.md) | 对局棋力与标注。`test_human_samples_full_policy_without_temperature_or_pass`、`test_engine_best_pass_is_honored`、`test_human_query_has_per_request_settings_and_does_not_bias_hint` |
| 86 快速档位评估 | [ai-difficulty](specs/ai-difficulty/spec.md) | 对局棋力与标注。`quick_weights`、`test_calibration_by_weights_not_backend`、`test_rank_uses_full_legal_policy_not_search_candidates` |
| 87 检查档位 | [ai-difficulty](specs/ai-difficulty/spec.md) | 对局棋力与标注、既有棋力校准专题和 `check_ranks.py`。试探只读另见棋规与 `test_legality_probes_leave_board_and_history_untouched` |
| 88 等级标注与协议 | [ai-difficulty](specs/ai-difficulty/spec.md) | 对局棋力与标注。`difficulty.ts`、`test_rank_source_decided_once_at_game_start`、`test_new_game_alias_normalizes_snapshot_and_sgf` 及前端 `hints.test.mjs` |
| 89 下载线程回调 | [engine-packages](specs/engine-packages/spec.md) | 下载与发行、子进程与重启。`test_download_progress_from_worker_thread`、`EngineManager.pick_move`、`play.ts` 与 `review.ts` 的引擎事件 |
| 90 引擎不入库 | [engine-packages](specs/engine-packages/spec.md) | 下载与发行。逐项对照 `.gitignore`、`package.bat` 的程序和模型预检、复制清单及 `docs/licenses/` |

## 跨模块与差异

- 第 9、15–29 行的文件目标与索引已更新，三项能力独立可读。第 31–33 行产品提案、原型与隔离要求保留。第 35–60 行常用命令、批处理换行和启动行为保留，突出调试脚本会停止旧进程，以及打包会重建发行目录。
- 第 64、69–72 行的单实例、对局职责、异步、缓存和前端入口保留。第 76、79–84 行保留棋局边界、4 MiB 子进程读取上限、Windows 事件循环、坐标、视角、错误协议及双语要求。代码风格和提交约定仍在根文件。
- 规格按工作区实现描述。快速模式先校验整个策略的长度、有限性和正权重，之后才筛合法点。停着并列最高也会停着。已安装的模型与已加载的模型分开，SGF 将等级和模式写入 AI 方姓名。
- 旧文中的长度校验依赖可用的 Content-Length。SHA-256 仍须核验，组件的发布按单项执行，失败时不承诺撤销已完成的其他下载。引擎回落不改写用户偏好。

## 验收依据

根指引从 18,588 字节减至 10,010 字节。相对首次整理前 40,951 字节减少约 75.6%。第二批与第三批共迁出 30 段，另有首批 15 段。体积按本机 UTF-8 和 CRLF 计算。

- 后端在 `backend/` 使用 `uv run --no-sync pytest -q`。引擎和安装包 31 项、档位与棋规 73 项通过。全量 316 项通过，4 条 FastAPI 生命周期弃用告警。分组用例包含在全量内。
- 前端 `npm test` 11 项及本地 `tsc --noEmit` 通过。Vite 以 `write:false` 构建到内存，已生成首页和静态资源，未覆盖服务使用的文件。
- 此次只核对已实现的行为。未下载模型、重启引擎、切换实际硬件、执行打包或重新校准棋力。
