# Proposal

## Why

M10。复盘推荐按路径与时间戳共享，变化图不能证明内容版本。相同手数、同名换谱或换引擎可能沿用旧依据。

## What Changes

- **BREAKING** 原谱推荐流、候选及实战变化图绑定详情版本与游标，服务端和页面都拒收错源。
- 统一快搜、推荐、形势、变化和整谱的在途校验，保留共享及合法缓存。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `ai-hints` 实时推荐的来源隔离
- `variations` 推演绑定打开时的棋谱
- `territory-estimation` 形势报告的来源一致性

## Impact

覆盖 Python 分析、TS 接纳、跨端样例与双语说明。保留单引擎、现有搜索强度和用户数据，练习只保护既有推演。
