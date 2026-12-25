# Spec Delta

## ADDED Requirements

### Requirement: 应用会话隔离

每个应用 SHALL 只维护自己的当前棋局、引擎生命周期、时间来源与指定棋谱库。

#### Scenario: 独立实例并存
- **WHEN** 同进程内两个实例分别使用独立目录，先后开局、走时、暂离和关闭
- **THEN** 另一实例的局面、版本、时间、存档与引擎不被改变。重开只恢复本库的记录
