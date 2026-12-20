# Spec Delta

## ADDED Requirements

### Requirement: 实战优先的搜索调度

已排队但尚未开始的查询 SHALL 按实战应答、前台局面与推演、后台复盘的顺序处理，同档保持引擎原有队列顺序。

#### Scenario: 背景整谱与前台同时请求
- **WHEN** 整谱推进期间请求推荐或者 AI 应手
- **THEN** 实战优先，推荐和变化优先于下一次后台搜索，保留推荐流进展与取消语义
