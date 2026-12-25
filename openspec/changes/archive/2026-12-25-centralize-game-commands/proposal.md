# Proposal

## Why

M13。应用入口仍直接改变活动棋、计时和 AI 状态，协议、调度和落盘耦合。多页并发时旧写请求必须统一拒绝。

## What Changes

- **BREAKING** 活动棋局落子、停着、悔棋、点目和改判等 HTTP 写请求统一核对用户看到的会话版本。
- 按职责拆路由与用例，会话协调器统一驱动人工、AI、时钟、点目、存盘及交接；加入 Python AST 依赖检查。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-session` 活动棋局操作的统一版本保护

## Impact

重组单进程本地服务，保留现有路径、恢复和 SGF 格式、棋规与预算。接口层不直接写局，领域不依赖 FastAPI、持久化和引擎。
