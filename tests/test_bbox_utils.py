# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Unit tests for bbox_utils (pure stdlib, no GPU)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bbox_utils import nms, geo_filter, convert_bbox, best_per_class


# ── NMS ──────────────────────────────────────────────────────────────────

def test_nms_keeps_highest_confidence_of_overlapping_pair():
    a = {"bbox": [0.1, 0.1, 0.5, 0.5], "confidence": 0.9}
    b = {"bbox": [0.12, 0.12, 0.52, 0.52], "confidence": 0.4}
    kept = nms([b, a], iou_threshold=0.5)
    assert len(kept) == 1
    assert kept[0]["confidence"] == 0.9


def test_nms_keeps_disjoint_boxes():
    a = {"bbox": [0.05, 0.05, 0.2, 0.2], "confidence": 0.8}
    b = {"bbox": [0.8, 0.8, 0.95, 0.95], "confidence": 0.7}
    kept = nms([a, b], iou_threshold=0.5)
    assert len(kept) == 2


def test_nms_empty_input():
    assert nms([]) == []


# ── geometric filter ─────────────────────────────────────────────────────

def test_geo_filter_passes_typical_face_box():
    assert geo_filter({"bbox": [0.3, 0.2, 0.7, 0.8]}) == ""


def test_geo_filter_rejects_degenerate_box():
    assert geo_filter({"bbox": [0.3, 0.2, 0.3, 0.8]}) == "reject"
    assert geo_filter({"bbox": [0.3, 0.2, 0.2, 0.8]}) == "reject"


def test_geo_filter_rejects_extreme_aspect():
    assert geo_filter({"bbox": [0.1, 0.4, 0.95, 0.5]}) == "reject"   # very wide
    assert geo_filter({"bbox": [0.45, 0.1, 0.5, 0.95]}) == "reject"  # very tall


def test_geo_filter_rejects_edge_box():
    assert geo_filter({"bbox": [0.005, 0.3, 0.5, 0.8]}) == "reject"
    assert geo_filter({"bbox": [0.3, 0.3, 0.99, 0.8]}) == "reject"


# ── format conversion ────────────────────────────────────────────────────

def test_convert_xyxy_to_coco_and_back():
    xyxy = [10.0, 20.0, 50.0, 80.0]
    coco = convert_bbox(xyxy, "xyxy", "coco_xywh")
    assert coco == [10.0, 20.0, 40.0, 60.0]
    assert convert_bbox(coco, "coco_xywh", "xyxy") == xyxy


def test_convert_yolo_roundtrip():
    yolo = [0.5, 0.5, 0.2, 0.4]  # cx, cy, w, h (normalized)
    xyxy = convert_bbox(yolo, "yolo", "xyxy", 100, 200)
    assert xyxy == [40.0, 60.0, 60.0, 140.0]
    assert convert_bbox(xyxy, "xyxy", "yolo", 100, 200) == yolo


def test_convert_label_studio_roundtrip():
    ls = [20.0, 10.0, 30.0, 40.0]  # x, y, w, h in percent
    xyxy = convert_bbox(ls, "label_studio", "xyxy", 100, 100)
    assert xyxy == [20.0, 10.0, 50.0, 50.0]


def test_convert_unknown_format_raises():
    import pytest
    with pytest.raises(ValueError):
        convert_bbox([0, 0, 1, 1], "nope", "xyxy")


# ── best_per_class ───────────────────────────────────────────────────────

def test_best_per_class_dedupes():
    boxes = [
        {"class_name": "head", "bbox": [0, 0, 0.1, 0.1]},
        {"class_name": "head", "bbox": [0.5, 0.5, 0.6, 0.6]},
        {"class_name": "body", "bbox": [0, 0, 0.9, 0.9]},
    ]
    out = best_per_class(boxes)
    assert [b["class_name"] for b in out] == ["head", "body"]


# ── geo_filter_detail (035: reject-reason detail) ─────────────────────────

def test_geo_filter_detail_pass_returns_none():
    from bbox_utils import geo_filter_detail
    assert geo_filter_detail({"bbox": [0.3, 0.3, 0.6, 0.6]}) is None


def test_geo_filter_detail_aspect_with_value():
    from bbox_utils import geo_filter_detail
    d = geo_filter_detail({"bbox": [0.1, 0.1, 0.9, 0.15]})
    assert d == {"rule": "aspect", "value": 16.0}


def test_geo_filter_detail_edge_and_degenerate():
    from bbox_utils import geo_filter_detail
    assert geo_filter_detail({"bbox": [0.0, 0.3, 0.3, 0.6]}) == {"rule": "edge"}
    assert geo_filter_detail({"bbox": [0.3, 0.3, 0.3, 0.6]}) == {"rule": "degenerate"}


def test_geo_filter_wrapper_consistent_with_detail():
    from bbox_utils import geo_filter, geo_filter_detail
    for box in ([0.3, 0.3, 0.6, 0.6], [0.1, 0.1, 0.9, 0.15], [0.0, 0.3, 0.3, 0.6]):
        expect_reject = geo_filter_detail({"bbox": box}) is not None
        assert (geo_filter({"bbox": box}) == "reject") == expect_reject
