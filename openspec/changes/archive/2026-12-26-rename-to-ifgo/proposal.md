# Proposal

## Why

旧英文名与其他围棋站点重名。统一使用「如弈 · IfGo」，让棋手从图标、棋桌、仓库和发行包识别同一款本地围棋程序，升级后仍能继续原来的棋。

## What Changes

- 制作围棋黑白子标志与字标，应用于标签页、双语导航、退出提示、离线原型和双语 README。
- **BREAKING** 将 Python 模块与命令改为 `ifgo`，同步前端包、启动和发行脚本、工具、测试、文档。服务标识改为 IfGo，使用协议 4 和 `X-IfGo-Build`。
- 新安装使用 IfGo 数据路径，旧数据、偏好、棋谱和同目录互斥跨版本兼容。更新本地出谱标记。
- 原地更名 GitHub 仓库为 `COLOVEFUL/IfGo`，更新简介和 origin，保留历史与可见性。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `interface-navigation` 统一名称、标志与双语退出体验，接续旧偏好。
- `engine-packages` 统一服务身份、启动交付与数据根选择。
- `game-records` 兼容旧本地 SGF 的人类执色，新谱写入新标识。
- `ai-engine` 更新退出主体，保持本机安全退出约束。
- `move-grading` 统一评级表中的产品署名，阈值保持不变。

## Impact

涉及前后端和生成契约、Windows 工具链、项目入口与 GitHub。保持原有棋规和分析行为，不重写用户棋谱、原始测量、历史归档及验收证据。
