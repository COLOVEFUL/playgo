# Proposal

## Why

M12。启动期互斥不能保护整个服务周期。续看位置与可丢弃索引混存，缺少独立的备份恢复入口。退出以外的浏览器写入与 WS 还需同源核验。

## What Changes

- 独占同一可写棋谱根，启动探测写权限和剩余空间。校验本机 Host、写请求与 WebSocket 的 Origin，保留 Vite 同源代理。
- 分离续看位置，提供一键备份、准备新版本前自动备份、摘要验证及选择性恢复至新数据目录。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-recovery` 服务存储互斥与本地备份
- `game-records` 独立保留复盘游标
- `game-session` 本机浏览器操作来源

## Impact

服务、索引、浏览器与 Windows CLI。保护 SGF、恢复文件、个人偏好和续看进度。排除可重建缓存、引擎资源和浏览器私有存储，禁止将恢复内容写进已有用户目录。
