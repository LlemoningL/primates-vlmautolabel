# 007 — NMS 过滤 + 80 框上限 + Canvas 拖拽 rAF 节流

**Date**: 2026-07-08
**Commits**: `01e1502`

## 问题
1. LA-3B 标注 26 万+图片后，部分图片出现 600+ 个错误检测框（全部错误）
2. 待审核界面 600+ 框时 Canvas 拖拽完全失控，框体乱飞

## 根因
1. `_parse_boxes` 返回 LA-3B 全部检测结果，无 NMS 过滤、无数量上限
2. `mousemove` 每事件调用 `drawBoxes()` 全量重绘 600+ 个框 → 数百毫秒延迟 → 坐标错乱

## 修改

### app.py L20-22 — 导入 bbox_utils.nms + 定义上限
```python
from bbox_utils import nms
MAX_BOXES_PER_IMAGE = 80
```

### app.py L716-723 — 检测后过滤
```python
boxes = all_results[im_idx]
if len(boxes) > 0:
    boxes = nms(boxes, iou_threshold=0.5)
    boxes = boxes[:MAX_BOXES_PER_IMAGE]
for box in boxes:
```

### review.html L360-385 — rAF 节流
`drawBoxes()` → `scheduleDraw()`: 用 `requestAnimationFrame` 合并连续 mousemove 事件的重绘，最多 60fps 一帧，同一帧内多次调用只排队一次。

## 结果
- 单图最多 80 个框，NMS 去重
- Canvas 拖拽恢复到正常响应速度
