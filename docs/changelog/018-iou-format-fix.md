# 018 — NMS `_iou` 格式不兼容导致标注保存失败

**日期**: 2026-07-08
**提交**: `ec40d91`

## 问题
日志出现大量 `标注保存失败 image=X: 'x1'` (KeyError)。
每个批次的第一张图都可能触发，导致该批次图片全部被标记为 label_status=3（失败）。

## 根因
`_iou` 函数期待 flat 格式 `{"x1": ..., "y1": ..., "x2": ..., "y2": ...}`，
但 `_parse_boxes` 返回的是 nested 格式 `{"bbox": [x1, y1, x2, y2], ...}`。

`nms()` 调用 `_iou(k, box)` 时传入 nested 格式的 box，
`_iou` 访问 `a["x1"]` 时抛 KeyError。

## 修复
- 新增 `_get_xy(box)` 兼容两种格式
- `_iou` 通过 `_get_xy` 提取坐标

## 同时修复
- 抑制 LA-3B 模型自带日志（processing_locateanything/batch_utils/hybrid_runtime）
