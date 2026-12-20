# Spec Delta

## ADDED Requirements

### Requirement: 从最近棋谱继续

首页和棋谱库 SHALL 展示最近记录、分析状态及上次查看位置，支持导入和分页，并显示索引异常。

#### Scenario: 继续和翻页
- **WHEN** 棋手查看棋谱后返回首页或重新启动应用
- **THEN** 可从记录上次手数继续，支持浏览其余页面和手动刷新，首次扫描和损坏记录均有可见反馈
