# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Database layer tests (no GPU, no network)."""
import pytest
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


# ── 035/038/040/041: judge_detail, queue filters, retry, LIKE escaping ────

def test_judge_detail_column_and_roundtrip(tmp_db):
    import json
    with db.get_conn() as c:
        cols = [r[1] for r in c.execute("PRAGMA table_info(annotations)")]
    assert "judge_detail" in cols
    proj = db.create_project("p", "/tmp", ["a"])
    pid = proj["id"]
    img_id = _add_image(pid, "a/1.jpg")
    aid = db.create_annotation(img_id, "a", 0.3, 0.3, 0.6, 0.6, status=db.STATUS_AUTO_LABELED)
    detail = {"source": "geo", "rule": "aspect", "value": 16.0}
    db.update_annotation_status(aid, db.STATUS_AUTO_REJECTED, 0.0, judge_detail=detail)
    ann = db.get_image_annotations(img_id)[0]
    assert ann["status"] == db.STATUS_AUTO_REJECTED
    assert json.loads(ann["judge_detail"]) == detail
    # human override keeps the audit trail
    db.update_annotation_status(aid, db.STATUS_HUMAN_PASSED)
    ann = db.get_image_annotations(img_id)[0]
    assert ann["status"] == db.STATUS_HUMAN_PASSED
    assert json.loads(ann["judge_detail"]) == detail


def _add_image(pid, file_name):
    import uuid
    with db.get_conn() as c:
        c.execute("INSERT INTO images (id, project_id, file_name) VALUES (?,?,?)",
                  (str(uuid.uuid4()), pid, file_name))
        row = c.execute("SELECT id FROM images WHERE project_id=? AND file_name=?",
                        (pid, file_name)).fetchone()
    return row[0]


def test_review_queue_auto_filters_and_counts(tmp_db):
    proj = db.create_project("p", "/tmp", ["a"])
    pid = proj["id"]
    i1 = _add_image(pid, "a/1.jpg")   # auto_rejected box
    i2 = _add_image(pid, "a/2.jpg")   # auto_passed box
    i3 = _add_image(pid, "a/3.jpg")   # pending box
    db.create_annotation(i1, "a", 0.3, 0.3, 0.6, 0.6, status=db.STATUS_AUTO_REJECTED)
    db.create_annotation(i2, "a", 0.3, 0.3, 0.6, 0.6, status=db.STATUS_AUTO_PASSED)
    db.create_annotation(i3, "a", 0.3, 0.3, 0.6, 0.6, status=db.STATUS_PENDING_HUMAN)
    rej = db.get_review_queue(pid, status_filter="auto_rejected")
    assert [r["id"] for r in rej] == [i1]
    pas = db.get_review_queue(pid, status_filter="auto_passed")
    assert [r["id"] for r in pas] == [i2]
    cnt = db.get_queue_filter_counts(pid)
    assert cnt["auto_rejected"] == 1 and cnt["auto_passed"] == 1
    # "all" = human-related statuses (4-7) only: just the pending image
    assert cnt["pending"] == 1 and cnt["all"] == 1 and cnt["reviewed"] == 0


def test_review_queue_pending_sort_tiebreak(tmp_db):
    # sort=pending adds file_name tiebreak — deterministic order
    proj = db.create_project("p", "/tmp", ["a"])
    pid = proj["id"]
    ids = []
    for n in ("b", "a", "c"):
        iid = _add_image(pid, f"a/{n}.jpg")
        db.create_annotation(iid, "a", 0.3, 0.3, 0.6, 0.6, status=db.STATUS_AUTO_REJECTED)
        ids.append((n, iid))
    rows = db.get_review_queue(pid, sort="pending", status_filter="auto_rejected")
    names = [r["file_name"].split("/")[-1][0] for r in rows]
    assert names == sorted(names)  # all counts equal → file_name order


def test_retry_on_locked_helper():
    import sqlite3
    from database import retry_on_locked
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise sqlite3.OperationalError("database is locked")
        return "ok"

    assert retry_on_locked(flaky, retries=3, base_delay=0.01) == "ok"
    assert len(calls) == 3

    def always_locked():
        raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError):
        retry_on_locked(always_locked, retries=2, base_delay=0.01)

    def other_error():
        raise sqlite3.OperationalError("no such table")

    with pytest.raises(sqlite3.OperationalError):
        retry_on_locked(other_error, retries=3, base_delay=0.01)


def test_like_folder_pattern_escapes_wildcards():
    from database import like_folder_pattern
    assert like_folder_pattern("ind1") == "ind1/%"
    assert like_folder_pattern("ind_1") == "ind\\_1/%"
    assert like_folder_pattern("50%off") == "50\\%off/%"
