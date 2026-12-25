# Proposal

## Why

M17。复盘任务和关键手已使用 Vue，其余区域依赖字符串拼接、重复挂载监听和命令式更新。需要把桌面、棋谱库、引擎、复盘、对局、弹窗统一到可单独验证的组件上。

## What Changes

- 迁移六组界面到 Vue 3 单文件组件。明确页面控制器、浅层状态和 Canvas 的生命周期，用户数据按文本渲染。
- 保留浏览器多窗口、键盘、语言、窄屏和菜单返回。更新依赖检查，补组件反复切换、焦点与单次操作回归。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `interface-navigation` 页面更新与资源的一致生命周期

## Impact

仅界面组织、操作适配与验证。沿用真实本机 API、现有业务控制器、围棋规则、Canvas 和关键手练习。不引入跨谱复练、桌面壳或第二套长期渲染实现。
