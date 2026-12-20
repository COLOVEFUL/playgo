# Proposal

## Why

棋手需要区分未分析和真实均势，确认实时数字所属局面与胜负单位。

## What Changes

- P0-2 清除换手后的旧估计，按实际手数绘制不跨空缺的趋势。
- 标明行棋方、曲线视角和比较基准，点目及终局展示双方占点、贴目和胜差。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-session` — 当前分析与历史有效性。
- `move-grading` — 说明手数、视角和变化基准。
- `scoring` — 预览和结果的单位。

## Impact

涉及对局、复盘、双语词典和前端测试，沿用后端黑方数据。
