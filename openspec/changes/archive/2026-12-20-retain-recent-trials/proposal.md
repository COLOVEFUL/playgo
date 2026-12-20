# Proposal

## Why

连续比较不同走法时，每次试下都被要求确认放弃上一盘。保留相邻两盘即可随时对照走法，也能消除打断。

## What Changes

- 从复盘点击落点或按钮开始试下，自动保存已在进行的试下，直接进入新局面。
- 本机共保留当前和上一次试下。切回时两盘对换，第三盘成功建立才自动移除最早一盘。服务重启后也能找到两盘。
- 继续正式棋不再丢弃试下。正式棋仍需保护，试下不生成 SGF，不占正式恢复位。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `trial-play` — 保存、切换、恢复和清理试下，取消试下间的替换确认。
- `game-session` — 只为有风险的正式棋交接保留确认，维持会话版本保护。
- `interface-navigation` — 提供最近试下的双语入口及写入失败反馈。

## Impact

涉及 FastAPI 会话切换与本机存储、TypeScript 菜单和试下控件、双语词典、工程说明、README 与回归验证。无需迁移正式棋存档。
