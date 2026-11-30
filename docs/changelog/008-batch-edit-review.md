# 008 — 审核批量修改：多框暂存+一起保存

**Date**: 2026-07-08

## 问题
审核时只能拖一次框就被 saveBar 锁死，保存/放弃后无法再选任何框。
`modifying` 状态和 `originalBbox` 残留导致后续操作失效。

## 修改
**review.html**:
1. 状态: `selectedId` + `dirtyBoxes = {aid: [x1,y1,x2,y2]}` 替代 `modifying/originalBbox`
2. 拖拽: 松手即标 dirty，不做任何阻塞
3. 多框修改: 可拖 A→拖 B→回拖 A，所有修改暂存
4. 底部保存栏: 显示 "已修改 N 个框 [保存修改] [放弃修改]"
5. 保存: 遍历 dirtyBoxes 逐个 POST `/api/annotations/{aid}/modify`
6. 放弃: 清空 dirtyBoxes，不恢复坐标（保留视觉修改）
7. 快捷键: Enter=保存全部, Esc=放弃全部, A/D=通过/拒绝（不受 dirty 影响）
8. 导航守卫: beforeunload 拦截未保存修改

## 结果
- 可连续修改任意个框
- 同一图所有改动一次性保存
- 不会再出现拖一次就卡死的 bug
