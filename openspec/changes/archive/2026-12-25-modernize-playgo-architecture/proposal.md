# Proposal

## Why

复盘任务、页面和发行物共用一套缺少来源校验的状态。整谱重算、换页和换包都可能混用结果，维护者也缺少一次运行即可复核的隔离环境。按已确认的架构路线交付 M2–M9。

## What Changes

- M2/M3 统一 Windows 检查、固定样本、工具链和边界检测。
- M4/M5 **BREAKING** 同步变更整谱控制与事件协议，引入可查询的任务快照。用模型生成跨端契约，分离谱源、任务、路由。
- M6/M7 解开入口循环，分离状态与棋盘更新。按既定门槛实测 Vue 和原生方案，保留胜出的一套。
- M8 按应用隔离棋局、引擎、时钟和存储，集中交接控制。
- M9 **BREAKING** 发行包分目录构建和校验，核对前后端版本后启动，演练准备、离线和回退。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-review` 整谱任务标识、读快照与过期事件处理。
- `game-session` 不同应用实例的会话隔离。
- `engine-packages` 版本化发行、完整性、启动与恢复。

## Impact

同时交付 Python 服务、TS 客户端、OpenAPI、流帧定义、测试、Windows 启动打包脚本、CI 和运维说明。不搬迁个人棋谱或修改棋规。
