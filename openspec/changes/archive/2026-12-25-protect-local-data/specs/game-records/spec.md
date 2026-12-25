# Spec Delta

## ADDED Requirements

### Requirement: 独立保留复盘游标

系统 SHALL 将已确认的续看位置独立持久化，按路径和摘要恢复，索引可重建。

#### Scenario: 更新与重建
- **WHEN** 已有旧索引的棋友首次启动，之后重建索引或替换原谱
- **THEN** 迁移有效游标，同版重建后仍可续看，换谱从头开始。持久化失败不伪报成功
