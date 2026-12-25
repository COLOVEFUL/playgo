# Spec Delta

## ADDED Requirements

### Requirement: 本机浏览器操作来源

系统 SHALL 限制写操作和 WebSocket 只接受受信本机来源。

#### Scenario: 跨来源请求
- **WHEN** 外站请求更改状态、建立 WS，或伪造非本机 Host
- **THEN** 拒绝请求且没有副作用。正常本机页面和 Vite 代理可用
