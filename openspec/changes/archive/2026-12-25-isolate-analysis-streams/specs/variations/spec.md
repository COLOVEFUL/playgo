# Spec Delta

## ADDED Requirements

### Requirement: 推演绑定打开时的棋谱

系统 SHALL 在原谱的候选和实战变化图入口校验内容版本，续算逐帧复查来源。

#### Scenario: 启动前与续算期间替换
- **WHEN** 棋谱被替换或删除、引擎被切换
- **THEN** 拒绝启动或中止后续推演，不污染既有棋局、整谱与新预览。已验证的只读前缀可保留
