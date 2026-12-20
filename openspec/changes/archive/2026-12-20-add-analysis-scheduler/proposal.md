# Proposal

## Why

P1-2 让整谱分析可中断、后台让出搜索资源，同时保留已算出的局面。

## What Changes

- 提供暂停、继续、只看当前手、排队状态和有足够样本后的预计余时。
- 完整缓存和可续算前缀分开，单进程串行整谱，优先处理实战与前台查询。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-review` — 可控、可续算的后台整谱。
- `ai-engine` — 引擎候选任务优先级。

## Impact

涉及引擎请求优先级、后台作业、缓存与复盘界面。
