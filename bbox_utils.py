# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Bounding-box utilities: format conversion, NMS filtering, validation."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any


# ── NMS / filtering ──────────────────────────────────────────────────────

def _get_xy(box: dict) -> tuple[float, float, float, float]:
    """提取框坐标，兼容两种格式: {"x1","y1","x2","y2"} 或 {"bbox":[x1,y1,x2,y2]}"""
    if "bbox" in box:
        return box["bbox"][0], box["bbox"][1], box["bbox"][2], box["bbox"][3]
    return box["x1"], box["y1"], box["x2"], box["y2"]


def _iou(a: dict, b: dict) -> float:
    """IoU between two box dicts (supports both flat and bbox-nested formats)."""
    ax1, ay1, ax2, ay2 = _get_xy(a)
    bx1, by1, bx2, by2 = _get_xy(b)
    x1 = max(ax1, bx1)
    y1 = max(ay1, by1)
    x2 = min(ax2, bx2)
    y2 = min(ay2, by2)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    return inter / (area_a + area_b - inter)


def nms(boxes: list[dict], iou_threshold: float = 0.5) -> list[dict]:
    """Greedy non-maximum suppression. Boxes sorted by confidence descending."""
    ordered = sorted(boxes, key=lambda b: b.get("confidence") or 0, reverse=True)
    kept: list[dict] = []
    for box in ordered:
        if not any(_iou(k, box) >= iou_threshold for k in kept):
            kept.append(box)
    return kept


def best_per_class(boxes: list[dict]) -> list[dict]:
    """Keep one box per class_name (first occurrence)."""
    seen: set[str] = set()
    result: list[dict] = []
    for box in boxes:
        name = box.get("class_name", "")
        if name not in seen:
            seen.add(name)
            result.append(box)
    return result


# ── Bbox format conversion ───────────────────────────────────────────

BBOX_FORMATS = ("coco_xywh", "xyxy", "voc", "yolo", "tfod", "label_studio")


def convert_bbox(
    bbox: list[float],
    from_fmt: str,
    to_fmt: str,
    img_w: float = 1.0,
    img_h: float = 1.0,
) -> list[float]:
    """Convert a single bbox between formats. Routes through XYXY pixel-space."""
    # → XYXY pixel-space
    if from_fmt == "coco_xywh":
        x, y, w, h = bbox[:4]
        xmin, ymin, xmax, ymax = x, y, x + w, y + h
    elif from_fmt in ("xyxy", "voc"):
        xmin, ymin, xmax, ymax = bbox[:4]
    elif from_fmt == "yolo":
        cx, cy, w, h = bbox[:4]
        xmin = (cx - w / 2) * img_w
        ymin = (cy - h / 2) * img_h
        xmax = (cx + w / 2) * img_w
        ymax = (cy + h / 2) * img_h
    elif from_fmt == "tfod":
        xmin = bbox[0] * img_w
        ymin = bbox[1] * img_h
        xmax = bbox[2] * img_w
        ymax = bbox[3] * img_h
    elif from_fmt == "label_studio":
        x_p, y_p, w_p, h_p = bbox[:4]
        xmin = x_p / 100.0 * img_w
        ymin = y_p / 100.0 * img_h
        xmax = (x_p + w_p) / 100.0 * img_w
        ymax = (y_p + h_p) / 100.0 * img_h
    else:
        raise ValueError(f"Unknown source format: {from_fmt}")

    # XYXY → target
    if to_fmt in ("xyxy", "voc"):
        return [xmin, ymin, xmax, ymax]
    if to_fmt == "coco_xywh":
        return [xmin, ymin, xmax - xmin, ymax - ymin]
    if to_fmt == "yolo":
        bw, bh = xmax - xmin, ymax - ymin
        return [(xmin + bw / 2) / img_w, (ymin + bh / 2) / img_h, bw / img_w, bh / img_h]
    if to_fmt == "tfod":
        return [xmin / img_w, ymin / img_h, xmax / img_w, ymax / img_h]
    if to_fmt == "label_studio":
        return [
            xmin / img_w * 100, ymin / img_h * 100,
            (xmax - xmin) / img_w * 100, (ymax - ymin) / img_h * 100,
        ]
    raise ValueError(f"Unknown target format: {to_fmt}")


# ── Validation ────────────────────────────────────────────────────────

def validate_annotations(
    annotations: list[dict],
    bbox_format: str = "coco_xywh",
    img_w: float | None = None,
    img_h: float | None = None,
    bbox_key: str = "bbox",
    tolerance: float = 0.5,
) -> list[dict]:
    """Validate a list of annotation dicts. Returns issue dicts with level/code/message."""
    issues: list[dict] = []

    for i, ann in enumerate(annotations):
        bbox = ann.get(bbox_key)
        if bbox is None or len(bbox) < 4:
            issues.append({"level": "error", "code": "E002",
                           "message": f"Invalid bbox: {bbox}", "index": i})
            continue
        if not all(math.isfinite(v) for v in bbox[:4]):
            issues.append({"level": "error", "code": "E003",
                           "message": f"Non-finite coords: {bbox}", "index": i})
            continue

        w_c = img_w if img_w else 1.0
        h_c = img_h if img_h else 1.0
        xmin, ymin, xmax, ymax = convert_bbox(bbox[:4], bbox_format, "xyxy", w_c, h_c)

        if xmin > xmax:
            issues.append({"level": "error", "code": "E004",
                           "message": f"xmin ({xmin}) > xmax ({xmax})", "index": i})
        if ymin > ymax:
            issues.append({"level": "error", "code": "E005",
                           "message": f"ymin ({ymin}) > ymax ({ymax})", "index": i})
        area = (xmax - xmin) * (ymax - ymin)
        if area <= 0:
            issues.append({"level": "warning", "code": "W002",
                           "message": f"Zero/negative area", "index": i})
        if img_w is not None and img_h is not None:
            if xmin < -tolerance or ymin < -tolerance:
                issues.append({"level": "warning", "code": "W003",
                               "message": f"Before origin: ({xmin:.1f}, {ymin:.1f})", "index": i})
            if xmax > img_w + tolerance or ymax > img_h + tolerance:
                issues.append({"level": "warning", "code": "W004",
                               "message": f"Beyond bounds: ({xmax:.1f}, {ymax:.1f})", "index": i})
    return issues


def compute_stats(coco: dict) -> dict:
    """Compute dataset statistics from a COCO annotation dict."""
    anns = coco.get("annotations", [])
    cat_counts: Counter = Counter()
    for ann in anns:
        cat_counts[ann.get("category_id", "?")] += 1
    return {
        "images": len(coco.get("images", [])),
        "annotations": len(anns),
        "categories": len(coco.get("categories", [])),
        "per_category": dict(cat_counts.most_common()),
    }


def geo_filter_detail(box: dict) -> dict | None:
    """Geometric rule filter with reason. Returns None (pass) or
    {"rule": "degenerate"|"aspect"|"edge", ...} describing the first violated rule.
    """
    x1, y1, x2, y2 = _get_xy(box)
    w, h = x2 - x1, y2 - y1
    if w <= 0 or h <= 0:
        return {"rule": "degenerate"}
    aspect = w / h if h > 0 else 999
    # 灵长类头部典型宽高比 0.7-1.5
    if aspect > 4 or aspect < 0.25:
        return {"rule": "aspect", "value": round(aspect, 2)}
    # 边缘框：靠近图像边界 2% 以内
    if x1 < 0.02 or y1 < 0.02 or x2 > 0.98 or y2 > 0.98:
        return {"rule": "edge"}
    return None


def geo_filter(box: dict) -> str:
    """Geometric rule filter for bounding boxes (normalized [0,1] coordinates).

    Returns 'reject' or '' (pass through).
    """
    return "reject" if geo_filter_detail(box) else ""
