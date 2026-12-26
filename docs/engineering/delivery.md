# Windows 构建、验证和回退

## 首次准备与常用命令

根目录使用 Windows x64、Python 3.12、uv、npm、Git、OpenSpec CLI。CI 参考 [.github/workflows/windows.yml](../../.github/workflows/windows.yml)。项目固定 `.node-version` 中的 24.22.1。若 PATH 中有较旧的 Node，Python 工具通过现有 npm 获取指定 Windows x64 发行文件，核对 SHA-512 后仅在当前进程 PATH 前加 `%LOCALAPPDATA%\IfGo\tools\24.22.1`。直接在 frontend 运行 npm 脚本需要相同的 Node。首次安装依赖及 Chromium 可联网。

| 仓库根命令 | 可观察结果 |
| --- | --- |
| `python tools/check.py` | 临时复制两端源码、工具、契约与规格。依次执行发行演练进程测试、锁定安装、Ruff、ty 源码检查、pytest、npm ci、协议比对、Node 测试、vue-tsc、Vite、Chromium 回归和严格 OpenSpec 验证。失败时保留控制台上的目录名与命令。CI 同入口 |
| `python tools/build_info.py` | 输出实际工具版本和两份锁摘要。引擎、棋谱、模型不作为检查输入 |
| `$env:IFGO_GRAPH="$env:TEMP\ifgo-graph.json"` 后在 frontend 运行 `npm test` | 输出运行时导入图。检查器解析 TS 和 SFC 脚本，排除纯类型边。初始基线的 9 个入口反引已清除，禁止新增环和业务模块反引装配层 |
| `python tools/rehearse.py --cold` | 新建两个中文带空格的目录，独立构建，清空起点的 uv 包缓存，启动真实 CPU 引擎。首次解释器下载由 uv 处理超时及重试，演练等待准备命令完成。需要本地已安装指定 CPU 包和轻量模型。只在临时目录写入演练数据 |
| `package.bat` | 创建 `dist-app\IfGo-<构建号>`。有未提交改动时使用 `candidate-` 前缀，只做本地验证。不会覆盖既有目录 |

`tools/check.py` 在临时副本运行服务和测试。`frontend/tests/fixtures/` 固定样本与产品原型独立。若修改契约，在 frontend 执行 `npm run contracts` 并审阅生成差异。若修改右栏，见 [M7 对照](../architecture/pilot.md)。`dev.bat` 先校验 Node 24.22.1，匹配源码服务时携带当前会话版本请求正常退出，再重建前端。端口冲突、存盘失败均中止。回归入口不会调用开发脚本。演练需要保留故障现场时追加 `--keep-on-failure`，按控制台给出的临时路径查看日志和合成数据。

## 发行边界

图标和字标原件见 [品牌资源](../../frontend/src/brand/)。两个 SVG 都在发行白名单中，标签页与顶栏由 Vite 引用，发行包的 README 也可在本地加载图标。

1. 在干净版本上执行检查并准备 CPU 资产。`tools/package_app.py` 在同卷临时目录只复制指定配置、TS、Vue、CSS、Python 运行源码、脚本、许可和双语说明。CPU 白名单含 `eigen-v1.19.0` 的程序、配置、所需 DLL 与 `g170e-b10c128.bin.gz`。核对可执行文件和模型的固定摘要。不复用 `frontend/dist`，npm ci 后全新构建。
2. `release.json` 与 JS 嵌入同一构建号，协议为 4。`manifest.json` 记录基准提交、工作树标记、格式版本、工具、输入与除清单自身外的发行文件摘要。比对静态入口、构建标识、文件集合和摘要后才重命名。校验用于发现误混和损坏，不提供发行者签名。
3. 解压到普通用户可写的新目录，`start.bat --verify` 检查文件，`start.bat --prepare` 使用 uv 准备 Python 3.12 和锁定运行依赖。虚拟环境属于安装目录，复制或迁移安装目录后应重新准备。首次直接双击也可联网准备。之后 `start.bat --offline` 直接运行本包解释器。只在手动准备或首次运行时同步依赖。离线安装前不能省略首次准备。
4. 可运行 `start.bat --port 8910 --no-browser`。默认 8900。`GET /api/build` 检查 app、build 和 protocol，端口有冲突时保留占用进程。页面在核对后才装配功能，发行版 POST 还须携带 `X-IfGo-Build: <build>/4`。旧页请求返回 409。不要使用新页面向旧进程发送退出操作。
5. 试用包共享 `%LOCALAPPDATA%\IfGo\records`、`engines\downloaded`、显式选择与日志，可设置 `IFGO_HOME`。源码开发仍用项目目录。更换版本前正常退出并备份整个数据根，切换时使用新的程序目录，旧包连同已准备的运行时一起保留。失败后退出新版，启动保留的旧版。需从备份恢复时先把现存数据另存到新目录，用空的 `IFGO_HOME` 恢复并核对，再决定是否使用。不要覆盖更新后产生的原始棋谱。同一数据根仅开一个服务。 相对 `IFGO_HOME` 从启动脚本目录解析。跨版本共用数据建议选择版本目录外的绝对路径。

### 从旧版升级

启动器和后端共用 [数据目录选择](../../backend/src/ifgo/data_home.py)。显式设置依次采用 `IFGO_HOME` 和旧版 `PLAYGO_HOME`，启动器把相对路径解析为绝对路径再交给子进程。默认优先选择 `%LOCALAPPDATA%\IfGo`。如果只有旧目录 `%LOCALAPPDATA%\PlayGo` 有棋谱、存档、引擎选择或已下载的引擎文件，则原地沿用。两边都有数据时选择新根，不合并。单独的准备标记、空目录、目录锁、棋谱索引、工具或备份不影响选择。备份始终落在实际数据根的 `backups` 下。

源码启动器发现旧入口会要求重新构建。服务标识为 `IfGo`，旧版构建头即便发到源码服务也会被拒绝。棋谱目录锁的文件名保持兼容，以免两个版本各自获得不同的锁。

## 本地演练边界

Windows 普通权限，以空的程序目录、数据根和 uv 包缓存准备两份包。离线阶段指定 `UV_OFFLINE=1`、禁止 Python 下载和 pip 索引、外部 HTTP 代理指向本地不可用端口。覆盖同版重复启动、跨版端口冲突和错版写入、真实 9 路 CPU 应手、认输生成唯一 SGF、整谱完成、正式棋和试下保护、升级恢复、损坏页面检测及回退保留新落点。模型目录以哨兵文件检查保留，不验证 GPU 加载。日志输出构建号与测试进程号。

这一演练复用本机已安装的系统运行库和 uv 工具。正式扩大分发前仍需干净 Windows 新账户、物理断网冷启动、磁盘耗尽及安装中断测试。远程 Windows CI 的运行结果需实际推送后查看。

## 数据锁、备份及验证

`local_access.exclusive` 从服务启动到关闭持有 `records/.playgo.lock` 的独占字节锁。进程退出自动释放，文件仍可存在，不能以文件存在判断实例存活。初始化前检验写盘和 8 MiB 最低余量。写请求及 WS 握手只接受回环客户端、受信 Host、精确同源 Origin，Vite 代理保留 Host。CLI 请求还须带当前构建头。首次升级旧进程不识别目录锁，请正常退出再更新。

`start.bat --backup` 使用同一把锁，生成独立目录及 SHA-256 清单。`--check-backup <目录>` 核对全量文件，`--restore <备份> --target <不存在的新目录> [--only records saves settings]` 先校验、暂存，再按选择恢复。禁止回写原目录。记录、续看文件、正式和试下恢复文件、待处理结果、引擎选择分开保存。备份包含棋谱原文，请妥善保管。拷贝到另一块磁盘后可再次核对。发行包用 `IFGO_HOME` 选择恢复后的目录。`tools/rehearse.py` 以两个发行目录演练备份与选择性恢复。
