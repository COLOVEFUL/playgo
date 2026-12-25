# Spec Delta

## ADDED Requirements

### Requirement: 形势报告的来源一致性

系统 SHALL 仅保存并使用与当前会话、完整前缀和实际引擎一致的形势。

#### Scenario: 等候时改变来源
- **WHEN** 独立形势查询中悔棋另下或切换引擎
- **THEN** 迟到结果不进入新局面缓存和显示，仍能重新请求
