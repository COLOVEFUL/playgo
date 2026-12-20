# Proposal

## Why

让刚结束一盘棋或导入棋谱的棋手，能在几分钟内选出值得重下的着手并独立尝试，不影响实战。

## What Changes

- 正式棋谱写入成功后直接打开本局，人机局默认按人类执色。
- 从已有整谱分析逐步筛出最多三手，支持查看全部、遮住答案、重下和两条独立变化。
- 在同一模型和预算条件下验证选择，缺少依据保留对照与原谱。

## Capabilities

### New Capabilities

- `key-move-practice` — 从原谱前缀练习和比较。

### Modified Capabilities

- `game-review` — 终局复盘以及选题进度。

## Impact

涉及棋谱保存、整谱元数据、复盘界面、独立棋盘与只读分析接口。
