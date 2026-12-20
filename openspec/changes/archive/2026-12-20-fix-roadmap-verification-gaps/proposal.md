# Proposal

## Why

对本轮五项产品功能独立 Verify 共复现 13 项警告。要让显示、计算依据、原谱版本和实际可执行的动作保持一致。

## What Changes

- P0-2 统一浅搜准入、重连与切换语言的报告保留。
- P1-1 绑定题面估值及一选，拒绝损坏的练习输入。P1-2 统一同谱调度与写入校验。
- P0-3 按版本恢复游标、校验已分析状态和索引写入告警。P1-3 让键盘焦点与双语重试引导可见、可用。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-session` — 推荐报告一致性
- `game-review` — 同谱任务与完整缓存
- `key-move-practice` — 题面绑定及无效输入处理
- `game-records` — 查看位置与本地索引
- `trial-play` — 从试下返回时核对原谱版本
- `interface-navigation` — 多层弹窗焦点与重试说明

## Impact

五份独立审查原件见 openspec/verification/2026-12-20-roadmap。变更覆盖 FastAPI、TypeScript、词典和自动化测试。
