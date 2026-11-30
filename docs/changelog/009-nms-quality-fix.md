# 009 — NMS 排序 + 极端框过滤 + 数据清理

**Date**: 2026-07-08
**Commit**: `3145f93`

## 问题
标注几万张后模型性能崩塌——LA-3B 乱标框，Qwen 乱审核，全图框 [0,0,1,1] 被打 0.85-0.95 高分自动通过。

## 根因（3 层）

1. **NMS 未按置信度排序**: `bbox_utils.nms()` 直接遍历 boxes，低质量框先到就抑制后面高质量框。LA-3B 不输出 `<conf>` 标签（全部 NULL），NMS 完全随机保留。

2. **极端框未过滤**: LA-3B 产生面积 0.000001（1-2px 宽）的微尘框和 [0,0,1,1] 全图框。

3. **Qwen 误判全图框**: 全图框 judge_score=0.85-0.95 → 自动通过，未进入人工审核。

## 修复

### bbox_utils.py L29 — NMS 排序
```python
ordered = sorted(boxes, key=lambda b: b.get("confidence") or 0, reverse=True)
```

### inference.py L116 — 极端框过滤
```python
if w * h >= 0.0001 and w * h <= 0.8 and w <= 0.95 and h <= 0.95:
```

### DB 清理（手动执行）
删除已污染的微尘框、全图框、细长条框，重置受影响图片的 label_status。

## 影响
- 新标注不再产生垃圾框
- 117k 已标注框中有部分需清理
