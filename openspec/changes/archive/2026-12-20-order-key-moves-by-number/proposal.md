# Proposal

## Why

棋手沿棋谱回放时，希望关键手从前往后出现。直接展示失误排名会导致练习时反复跳回前面的局面。

## What Changes

保留精选三手的优先级和去重规则。精选与全部关键手统一按手数升序展示，下一题从当前手数向后查找。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `key-move-practice` — 区分选题优先级与展示、练习顺序。

## Impact

仅涉及前端选题与练习导航、回归测试和说明文档。后端、评级和整谱缓存保持兼容。
