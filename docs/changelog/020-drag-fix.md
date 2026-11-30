# 020 — 审核拖拽框乱飞修复 + 放弃修改恢复

**日期**: 2026-07-08
**文件**: `templates/review.html`

## 问题

1. **整体拖动标注框时框乱飞（加速度漂移）**：移动模式用累计位移 `nc - drag.startX`，每次 mousemove 都把这个累计位移加到已被修改过的 `sel.bbox` 上。位移逐帧叠加，框越拖越快。
2. **"放弃修改"无法恢复原始坐标**：每次 mousemove/mouseup 都把 `dirtyBoxes[id]` 覆盖为当前值，丢失了原始坐标，`discardAllModify` 变成空操作。

## 修复

### 1. 移动模式改用增量位移（L391）

```javascript
// 修复前：累计位移 → 加速度
var dx = nc[0] - drag.startX, dy = nc[1] - drag.startY;
// 修复后：每次 mousemove 后更新参考点
var dx = nc[0] - drag.startX, dy = nc[1] - drag.startY;
drag.startX = nc[0]; drag.startY = nc[1];  // 增量位移
```

### 2. dirtyBoxes 存原始坐标不复写（L404-405, L422-423, L426-427）

- mousemove/mouseup/mouseleave 中移除 `dirtyBoxes[sel.id] = sel.bbox.slice()`
- `dirtyBoxes[id]` 仅在 mousedown 时保存原始坐标，用于 `discardAllModify` 恢复

### 3. saveAllModify 从 annotations 读当前坐标（L434-438）

保存时从 `annotations[].bbox` 读当前值（已随拖拽实时更新），不再从 `dirtyBoxes` 读。
