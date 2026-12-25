# Proposal

## Why

M14。首批生成类型没有覆盖棋谱详情、引擎下载及全部对局接口。漏字段和空值在异步消息上尤其容易造成误显示。

## What Changes

- 为核心 JSON、WS 和两类逐行流提供可执行输出模型。文档区分业务错误和请求校验失败，保留导入字节限制。
- TS 从生成模型消费传输类型，分离显示派生值，验证运行时高风险入口。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-session` 本机命令响应和消息的可校验性

## Impact

涉及本机 API、引擎消息、传输类型和文档。沿用路径、黑方视角、停着语义、双形式列表及可读旧缓存。
