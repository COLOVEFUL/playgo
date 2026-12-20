# Spec Delta

## ADDED Requirements

### Requirement: 点目结果的单位

系统 SHALL 在预览和终局按目显示胜差，区分双方盘面、贴目和计入贴目后的总分。原谱结果保持原值。

#### Scenario: 半目胜负
- **WHEN** 黑占 184、白占 177，贴 7.5 目
- **THEN** 白方合计 184.5，预览与结果均为白胜 0.5 目，SGF 保持 W+0.5，和棋、认输和超时仍各自显示
