# Proposal

## Why

P0-3 避免每次打开棋谱库都在对局事件循环上遍历和重放全部棋谱。

## What Changes

- 默认按最近查看、导入或保存顺序显示 30 份，支持分页和从上次查看的手数继续。
- 本机后台增量索引，展示扫描状态、无效文件和分析进度，详情与接管仍重新验证源文件。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `game-records` — 增量元数据、外部变化和分页。
- `interface-navigation` — 最近棋谱与索引反馈。

## Impact

涉及本机元数据缓存、列表和游标协议、首页、棋谱库及性能测试。
