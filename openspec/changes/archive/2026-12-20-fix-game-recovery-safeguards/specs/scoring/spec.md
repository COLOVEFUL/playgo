# Spec Delta

## ADDED Requirements

### Requirement: 确认已审查的点目版本

服务 SHALL 只允许确认当前版本已就绪的点目结果。

#### Scenario: 未提供版本或改判后才收到确认
- **WHEN** 确认点目未携带版本，或另一页已改判使原版本过期
- **THEN** 返回冲突，保持改判与恢复文件不变，当前版本确认才可终局
