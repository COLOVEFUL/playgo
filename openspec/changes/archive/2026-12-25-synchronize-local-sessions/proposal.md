# Proposal

## Why

M11。当前广播串行等待所有页面，慢连接可能拖慢对局和整谱发布。仅有 revision 不能排序同一回合的时钟。

## What Changes

- 逐连接单写入、队列有界、合并连续时钟、溢出重连。
- 为对局 HTTP 和 WS 共享实例及状态序号，缺口读取权威快照，统一追踪后台任务。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-session` 状态同步与慢连接隔离

## Impact

主服务、应用生命周期、TS 传输层、会话与菜单。保留整谱已有任务序号，不自动重发写命令。
