# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Database layer tests (no GPU, no network)."""
import database as db


def test_status_constants_match_state_machine():
    assert (db.STATUS_PENDING_LABEL, db.STATUS_AUTO_LABELED, db.STATUS_AUTO_PASSED,
            db.STATUS_AUTO_REJECTED, db.STATUS_PENDING_HUMAN, db.STATUS_HUMAN_PASSED,
            db.STATUS_HUMAN_REJECTED, db.STATUS_HUMAN_MODIFIED) == (0, 1, 2, 3, 4, 5, 6, 7)


def test_project_lifecycle(tmp_db):
    p = db.create_project("t", "/tmp/data", ["species_a", "species_b"])
    pid = p["id"]
    assert p["name"] == "t"
    assert sorted(p["classes"]) == ["species_a", "species_b"]

    n = db.bulk_import_images(pid, [("species_a/001.jpg", 100, 200),
                                    ("species_b/002.jpg", 10, 10)])
    assert n == 2
    images = db.get_project_images(pid)
    assert len(images) == 2

    # idempotent re-import
    n2 = db.bulk_import_images(pid, [("species_a/001.jpg", 100, 200)])
    assert n2 == 0
    assert len(db.get_project_images(pid)) == 2


def test_annotation_crud_and_status(tmp_db):
    p = db.create_project("t2", "/tmp/data", ["head"])
    pid = p["id"]
    db.bulk_import_images(pid, [("a.jpg", 50, 50)])
    img = db.get_project_images(pid)[0]

    aid = db.create_annotation(img["id"], "head", 0.1, 0.1, 0.5, 0.5,
                               confidence=0.8, status=db.STATUS_AUTO_LABELED)
    a = next(x for x in db.get_image_annotations(img["id"]) if x["id"] == aid)
    assert a["status"] == db.STATUS_AUTO_LABELED

    db.update_annotation_status(aid, db.STATUS_AUTO_PASSED, judge_score=0.9)
    a = next(x for x in db.get_image_annotations(img["id"]) if x["id"] == aid)
    assert a["status"] == db.STATUS_AUTO_PASSED
    assert a["judge_score"] == 0.9


def test_get_project_annotations_filters_by_project(tmp_db):
    p1 = db.create_project("p1", "/tmp/d1", ["head"])
    p2 = db.create_project("p2", "/tmp/d2", ["head"])
    db.bulk_import_images(p1["id"], [("a.jpg", 5, 5)])
    db.bulk_import_images(p2["id"], [("b.jpg", 5, 5)])
    img1 = db.get_project_images(p1["id"])[0]
    img2 = db.get_project_images(p2["id"])[0]
    db.create_annotation(img1["id"], "head", 0, 0, 1, 1, status=db.STATUS_AUTO_PASSED)
    db.create_annotation(img2["id"], "head", 0, 0, 1, 1, status=db.STATUS_AUTO_PASSED)
    assert len(db.get_project_annotations(p1["id"])) == 1
    assert len(db.get_project_annotations(p2["id"])) == 1
