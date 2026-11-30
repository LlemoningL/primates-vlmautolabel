# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""API smoke test: project -> import -> annotate -> COCO export round-trip.

Requires torch + fastapi + httpx (skipped in minimal environments).
No GPU access: only the web layer and the DB are exercised.
"""
import io
import json
import zipfile

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("torch")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402
import database as db  # noqa: E402


@pytest.fixture()
def client(tmp_db, tmp_path, monkeypatch):
    # Keep export artifacts out of the repository tree.
    monkeypatch.setattr(app_module, "HERE", tmp_path)
    (tmp_path / "data").mkdir(exist_ok=True)
    with TestClient(app_module.app) as c:
        yield c


def test_health_and_project_lifecycle(client, tmp_path):
    # create a tiny sample dataset
    root = tmp_path / "photos"
    for sp in ("species_a", "species_b"):
        (root / sp).mkdir(parents=True)
    from PIL import Image
    for sp in ("species_a", "species_b"):
        for i in range(3):
            Image.new("RGB", (64, 64), (120, 120, 120)).save(root / sp / f"{i}.jpg")

    r = client.post("/api/projects",
                    data={"name": "smoke", "data_path": str(root), "target": "head"})
    # endpoint redirects (303) to /project/<pid>; TestClient follows it
    assert r.status_code == 200, r.text
    pid = str(r.url).rstrip("/").split("/")[-1]
    assert db.get_project(pid)["name"] == "smoke"

    # background import may still be running; poll until 6 images are in the DB
    import time
    for _ in range(50):
        if db.count_total_images(pid) == 6:
            break
        time.sleep(0.2)
    assert db.count_total_images(pid) == 6

    # import stores 0x0; annotation fills in real sizes — simulate that
    with db.get_conn() as c:
        c.execute("UPDATE images SET width=64, height=64 WHERE project_id=?", (pid,))

    # annotate: one approved box per species, one rejected box
    imgs = db.get_project_images(pid)
    by_folder = {}
    for im in imgs:
        by_folder.setdefault(im["file_name"].split("/")[0], []).append(im)
    a_img = by_folder["species_a"][0]
    b_img = by_folder["species_b"][0]
    db.create_annotation(a_img["id"], "species_a", 0.2, 0.2, 0.8, 0.8,
                         status=db.STATUS_AUTO_PASSED)
    db.create_annotation(b_img["id"], "species_b", 0.1, 0.1, 0.9, 0.9,
                         status=db.STATUS_AUTO_REJECTED)

    # export -> zip -> COCO json
    r = client.get(f"/api/projects/{pid}/export")
    assert r.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    coco = json.loads(zf.read("annotations.json"))

    assert len(coco["annotations"]) == 1  # rejected box must be excluded
    assert len(coco["images"]) == 1
    assert [c["name"] for c in coco["categories"]] == ["species_a", "species_b"]
    ann = coco["annotations"][0]
    # 0.2..0.8 of 64 px -> [12.8, 12.8, 38.4, 38.4] -> rounded
    assert ann["bbox"][0] == 13 and ann["bbox"][2] == 38


def test_export_missing_project_404(client):
    assert client.get("/api/projects/nope/export").status_code == 404
