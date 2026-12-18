# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""SQLite database layer — tables, CRUD, init."""

import json
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent / "data" / "vlm_autolabel.db"

# Annotation status (matches design doc §4.1)
STATUS_PENDING_LABEL = 0
STATUS_AUTO_LABELED = 1
STATUS_AUTO_PASSED = 2
STATUS_AUTO_REJECTED = 3
STATUS_PENDING_HUMAN = 4
STATUS_HUMAN_PASSED = 5
STATUS_HUMAN_REJECTED = 6
STATUS_HUMAN_MODIFIED = 7

# Project status
PROJ_CREATED = 0
PROJ_LABELING = 1
PROJ_REVIEWING = 2
PROJ_COMPLETED = 3
PROJ_FAILED = 4


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def retry_on_locked(fn, retries: int = 3, base_delay: float = 0.5):
    """WAL 单写者: 写锁超时 (database is locked / busy) 时指数退避重试整个事务。

    040-M3: 导入大项目(长事务)与管道批写入/批量保存并发时避免直接报错。
    fn 应为幂等的整个事务体 (BEGIN...COMMIT 块), 回滚后重试安全。
    """
    for i in range(retries + 1):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            msg = str(e).lower()
            if ("locked" in msg or "busy" in msg) and i < retries:
                time.sleep(base_delay * (2 ** i))
                continue
            raise


def init_db():
    with get_conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                data_root_path TEXT NOT NULL,
                classes TEXT NOT NULL,           -- JSON array
                prompt_overrides TEXT,           -- JSON dict or NULL
                status INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                file_name TEXT NOT NULL,
                width INTEGER,
                height INTEGER,
                processed INTEGER DEFAULT 0,
                UNIQUE(project_id, file_name)
            );
            CREATE TABLE IF NOT EXISTS annotations (
                id TEXT PRIMARY KEY,
                image_id TEXT NOT NULL REFERENCES images(id) ON DELETE CASCADE,
                class_name TEXT NOT NULL,
                x1 REAL NOT NULL,
                y1 REAL NOT NULL,
                x2 REAL NOT NULL,
                y2 REAL NOT NULL,
                confidence REAL,
                judge_score REAL,
                status INTEGER DEFAULT 0,
                source INTEGER DEFAULT 0,
                modified_from TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_images_project ON images(project_id);
            CREATE INDEX IF NOT EXISTS idx_images_project_file ON images(project_id, file_name);
            CREATE INDEX IF NOT EXISTS idx_annotations_image ON annotations(image_id);
            CREATE INDEX IF NOT EXISTS idx_annotations_review ON annotations(image_id, status, judge_score);
        """)
        # ── Migrate: add label_status / review_status columns (breakpoint resume) ──
        _migrate_add_column(c, "images", "label_status", "INTEGER DEFAULT 0")
        _migrate_add_column(c, "images", "review_status", "INTEGER DEFAULT 0")
        # ── Migrate: annotations.judge_detail — 审核判定明细 JSON (035) ──
        _migrate_add_column(c, "annotations", "judge_detail", "TEXT")


def like_folder_pattern(folder: str) -> str:
    """构造文件夹前缀 LIKE 模式, 转义 SQL LIKE 通配符 (% _ 与转义符本身)。

    文件夹名含 % 或 _ 时 (如 'ind_1'), 不转义会错误匹配其它文件夹
    (_ 匹配任意单字符)。配合查询里的 ESCAPE '\\' 使用。
    """
    escaped = folder.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return escaped + "/%"


def _migrate_add_column(conn, table: str, col: str, col_def: str):
    """Add column if it doesn't exist (safe for repeated init_db calls)."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


# ── Project CRUD ──────────────────────────────────────────────────────────

def create_project(name: str, data_root_path: str, classes: list[str],
                   prompt_overrides: str = "{}") -> dict:
    pid = str(uuid.uuid4())
    with get_conn() as c:
        c.execute(
            "INSERT INTO projects (id, name, data_root_path, classes, prompt_overrides) VALUES (?, ?, ?, ?, ?)",
            (pid, name, data_root_path, json.dumps(classes), prompt_overrides),
        )
    return get_project(pid)


def get_project(pid: str) -> Optional[dict]:
    with get_conn() as c:
        row = c.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["classes"] = json.loads(d["classes"])
    if d.get("prompt_overrides"):
        d["prompt_overrides"] = json.loads(d["prompt_overrides"])
    return d


def list_projects() -> list[dict]:
    with get_conn() as c:
        rows = c.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["classes"] = json.loads(d["classes"])
        if d.get("prompt_overrides"):
            d["prompt_overrides"] = json.loads(d["prompt_overrides"])
        result.append(d)
    return result


def update_project_status(pid: str, status: int):
    with get_conn() as c:
        c.execute("UPDATE projects SET status=? WHERE id=?", (status, pid))


# ── Image CRUD ────────────────────────────────────────────────────────────

def import_image(project_id: str, file_name: str, width: int = 0, height: int = 0) -> str | None:
    iid = str(uuid.uuid4())
    with get_conn() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO images (id, project_id, file_name, width, height) VALUES (?,?,?,?,?)",
            (iid, project_id, file_name, width, height),
        )
        return iid if cur.rowcount > 0 else None


def bulk_import_images(project_id: str, files: list[tuple[str, int, int]]) -> int:
    """Import multiple image records in a single transaction. Returns count inserted.

    040-M3: 整事务包 retry_on_locked (写锁竞争时退避重试, INSERT OR IGNORE 幂等)。
    """
    def _do():
        with get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.executemany(
                "INSERT OR IGNORE INTO images (id, project_id, file_name, width, height) VALUES (?,?,?,?,?)",
                [(str(uuid.uuid4()), project_id, f[0], f[1], f[2]) for f in files],
            )
            conn.execute("COMMIT")
            return cur.rowcount
    return retry_on_locked(_do)


def get_project_images(project_id: str) -> list[dict]:
    with get_conn() as c:
        rows = c.execute(
            "SELECT * FROM images WHERE project_id=? ORDER BY file_name",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_image(image_id: str) -> Optional[dict]:
    with get_conn() as c:
        row = c.execute("SELECT * FROM images WHERE id=?", (image_id,)).fetchone()
    return dict(row) if row else None


def count_processed(project_id: str) -> int:
    with get_conn() as c:
        return c.execute(
            "SELECT COUNT(*) FROM images WHERE project_id=? AND processed=1", (project_id,)
        ).fetchone()[0]


def count_total_images(project_id: str) -> int:
    with get_conn() as c:
        return c.execute(
            "SELECT COUNT(*) FROM images WHERE project_id=?", (project_id,)
        ).fetchone()[0]


# ── Annotation CRUD ───────────────────────────────────────────────────────

def create_annotation(
    image_id: str, class_name: str, x1: float, y1: float, x2: float, y2: float,
    confidence: float = None, status: int = STATUS_AUTO_LABELED,
) -> str:
    aid = str(uuid.uuid4())
    with get_conn() as c:
        c.execute(
            "INSERT INTO annotations (id, image_id, class_name, x1, y1, x2, y2, confidence, status) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (aid, image_id, class_name, x1, y1, x2, y2, confidence, status),
        )
    return aid


def get_image_annotations(image_id: str) -> list[dict]:
    with get_conn() as c:
        rows = c.execute(
            "SELECT * FROM annotations WHERE image_id=? ORDER BY class_name", (image_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_project_annotations(project_id: str) -> list[dict]:
    with get_conn() as c:
        rows = c.execute("""
            SELECT a.* FROM annotations a
            JOIN images i ON a.image_id = i.id
            WHERE i.project_id = ?
            ORDER BY i.file_name, a.class_name
        """, (project_id,)).fetchall()
    return [dict(r) for r in rows]


def update_annotation_status(aid: str, status: int, judge_score: float = None,
                             judge_detail: dict = None):
    """Update annotation status. judge_detail (dict) is stored as JSON text —
    审核判定明细 (source=geo/conf/qwen + 细节), 供队列筛选/工作台展示拒绝原因。"""
    with get_conn() as c:
        # ponytail: auto-review never overwrites human decisions, but human can re-decide
        cur_stat = c.execute("SELECT status FROM annotations WHERE id=?", (aid,)).fetchone()
        if cur_stat and cur_stat[0] >= STATUS_HUMAN_PASSED and status < STATUS_HUMAN_PASSED:
            return  # auto-review (status 2/3/4) blocked by human decision (5/6/7)
        sets, params = ["status=?"], [status]
        if judge_score is not None:
            sets.append("judge_score=?")
            params.append(judge_score)
        if judge_detail is not None:
            sets.append("judge_detail=?")
            params.append(json.dumps(judge_detail, ensure_ascii=False))
        params.append(aid)
        c.execute(f"UPDATE annotations SET {','.join(sets)} WHERE id=?", params)


def update_annotation_box(aid: str, x1: float, y1: float, x2: float, y2: float):
    """Human modification — save old coords to modified_from, update."""
    with get_conn() as c:
        old = c.execute("SELECT x1,y1,x2,y2 FROM annotations WHERE id=?", (aid,)).fetchone()
        if not old:
            raise ValueError(f"Annotation not found: {aid}")
        orig = json.dumps({"x1": old[0], "y1": old[1], "x2": old[2], "y2": old[3]})
        c.execute(
            "UPDATE annotations SET x1=?,y1=?,x2=?,y2=?,status=?,modified_from=? WHERE id=?",
            (x1, y1, x2, y2, STATUS_HUMAN_MODIFIED, orig, aid),
        )


def get_folder_stats(project_id: str) -> list[dict]:
    """Return per-folder stats: image-level counts (not annotation-level).

    Image status = worst annotation status on that image:
      pending = any annotation has status=4 (pending_human)
      rejected = any annotation has status 3 or 6 (no pending)
      passed = all annotations have status 2,5,7
      unreviewed = still has status=1 annotations
    """
    with get_conn() as c:
        rows = c.execute("""
            SELECT
                i.file_name,
                i.label_status,
                i.review_status,
                COUNT(a.id) as total_anns,
                SUM(CASE WHEN a.status = 4 THEN 1 ELSE 0 END) as pending_boxes,
                SUM(CASE WHEN a.status IN (3,6) THEN 1 ELSE 0 END) as rejected_boxes,
                SUM(CASE WHEN a.status IN (2,5,7) THEN 1 ELSE 0 END) as passed_boxes,
                SUM(CASE WHEN a.status = 1 THEN 1 ELSE 0 END) as unreviewed_boxes
            FROM images i
            LEFT JOIN annotations a ON a.image_id = i.id
            WHERE i.project_id = ?
            GROUP BY i.id
            ORDER BY i.file_name
        """, (project_id,)).fetchall()

    from collections import defaultdict
    folders = defaultdict(lambda: {
        "images": 0, "labeled": 0, "reviewed": 0,
        "anns": 0, "passed": 0, "rejected": 0, "pending": 0,
    })
    for r in rows:
        fn = r["file_name"]
        folder = Path(fn).parent.name if Path(fn).parent != Path(".") else "__root__"
        f = folders[folder]
        f["images"] += 1
        f["anns"] += r["total_anns"] or 0

        # Image-level status: worst wins
        if r["pending_boxes"] > 0:
            f["pending"] += 1
        elif r["rejected_boxes"] > 0 and r["passed_boxes"] > 0:
            # Mixed: has both rejected and passed → count as rejected (needs attention)
            f["rejected"] += 1
        elif r["rejected_boxes"] > 0:
            f["rejected"] += 1
        elif r["passed_boxes"] > 0 and r["total_anns"] > 0:
            f["passed"] += 1
        # else: no annotations or unreviewed → not counted in any category

        if r["label_status"] == 2:
            f["labeled"] += 1
        if r["review_status"] == 2:
            f["reviewed"] += 1

    result = []
    for name, stats in folders.items():
        stats["name"] = name
        result.append(stats)
    result.sort(key=lambda x: (-x["pending"], x["name"]))
    return result


def get_folder_images(project_id: str, folder: str, limit: int = 0, offset: int = 0) -> list[dict]:
    """Return images in a specific parent folder with annotation counts. Folder filter in SQL."""
    query = """
        SELECT i.*,
               COUNT(a.id) as ann_count,
               SUM(CASE WHEN a.status = 4 THEN 1 ELSE 0 END) as pending_count,
               SUM(CASE WHEN a.status IN (2,5,7) THEN 1 ELSE 0 END) as passed_count,
               SUM(CASE WHEN a.status IN (3,6) THEN 1 ELSE 0 END) as rejected_count
        FROM images i
        LEFT JOIN annotations a ON a.image_id = i.id
        WHERE i.project_id = ? AND i.file_name LIKE ? ESCAPE '\\'
        GROUP BY i.id
        ORDER BY i.file_name
    """
    params = [project_id, like_folder_pattern(folder)]
    if limit > 0:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])
    with get_conn() as c:
        rows = c.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_review_queue(project_id: str, sort: str = "score",
                     folder: str = "", limit: int = 200,
                     status_filter: str = "pending") -> list[dict]:
    """Return images with annotations, filterable by review status.

    status_filter: "pending" (status=4), "reviewed" (5/6/7), "all" (4/5/6/7),
                   "auto_rejected" (status=3), "auto_passed" (status=2)
    """
    params = [project_id]
    if status_filter == "reviewed":
        where = "WHERE i.project_id = ? AND a.status IN (5,6,7)"
    elif status_filter == "all":
        where = "WHERE i.project_id = ? AND a.status IN (4,5,6,7)"
    elif status_filter == "auto_rejected":
        where = "WHERE i.project_id = ? AND a.status = 3"
    elif status_filter == "auto_passed":
        where = "WHERE i.project_id = ? AND a.status = 2"
    else:
        where = "WHERE i.project_id = ? AND a.status = 4"

    if status_filter in ("auto_rejected", "auto_passed"):
        # 自动状态框的 judge_score 离散且同质(0.0/0.9), 分数排序无意义 → 文件名;
        # 但"待审数"排序仍有意义 (该状态框数 DESC), 保留 (038); 平手按文件名定序
        if sort == "pending":
            order = "ORDER BY pending_count DESC, i.file_name"
        else:
            order = "ORDER BY i.file_name"
    else:
        order = "ORDER BY min_score ASC NULLS LAST" if sort == "score" else "ORDER BY i.file_name"
        if sort == "pending":
            order = "ORDER BY pending_count DESC, i.file_name"

    if folder:
        where += " AND i.file_name LIKE ? ESCAPE '\\'"
        params.append(like_folder_pattern(folder))

    status_col = "COUNT(a.id) as pending_count"
    if status_filter == "reviewed":
        status_col = """SUM(CASE WHEN a.status IN (5,7) THEN 1 ELSE 0 END) as passed_count,
               SUM(CASE WHEN a.status = 6 THEN 1 ELSE 0 END) as rejected_count"""
    elif status_filter == "all":
        status_col = """SUM(CASE WHEN a.status = 4 THEN 1 ELSE 0 END) as pending_count,
               SUM(CASE WHEN a.status IN (5,7) THEN 1 ELSE 0 END) as passed_count,
               SUM(CASE WHEN a.status = 6 THEN 1 ELSE 0 END) as rejected_count"""
    elif status_filter == "auto_rejected":
        status_col = """SUM(CASE WHEN a.status = 3 THEN 1 ELSE 0 END) as rejected_count,
               COUNT(a.id) as pending_count"""
    elif status_filter == "auto_passed":
        status_col = """SUM(CASE WHEN a.status = 2 THEN 1 ELSE 0 END) as passed_count,
               COUNT(a.id) as pending_count"""

    query = f"""
        SELECT i.id, i.file_name, i.label_status, i.review_status,
               {status_col},
               MIN(a.judge_score) as min_score
        FROM images i
        JOIN annotations a ON a.image_id = i.id
        {where}
        GROUP BY i.id
        {order}
        LIMIT ?
    """
    params.append(limit)
    with get_conn() as c:
        rows = c.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_queue_filter_counts(project_id: str) -> dict:
    """Each status filter 对应的图片数 (队列页筛选按钮角标)。单条聚合查询。"""
    with get_conn() as c:
        row = c.execute("""
            SELECT
                COUNT(DISTINCT CASE WHEN a.status = 4 THEN i.id END) AS pending,
                COUNT(DISTINCT CASE WHEN a.status IN (5,6,7) THEN i.id END) AS reviewed,
                COUNT(DISTINCT CASE WHEN a.status IN (4,5,6,7) THEN i.id END) AS all_,
                COUNT(DISTINCT CASE WHEN a.status = 3 THEN i.id END) AS auto_rejected,
                COUNT(DISTINCT CASE WHEN a.status = 2 THEN i.id END) AS auto_passed
            FROM images i JOIN annotations a ON a.image_id = i.id
            WHERE i.project_id = ?
        """, (project_id,)).fetchone()
    return {"pending": row["pending"], "reviewed": row["reviewed"], "all": row["all_"],
            "auto_rejected": row["auto_rejected"], "auto_passed": row["auto_passed"]}


def annotation_counts_by_image(project_id: str) -> dict:
    """Return {image_id: {total, passed, rejected, pending}} counts."""
    with get_conn() as c:
        rows = c.execute("""
            SELECT a.image_id,
                   COUNT(*) as total,
                   SUM(CASE WHEN a.status IN (2,5,7) THEN 1 ELSE 0 END) as passed,
                   SUM(CASE WHEN a.status IN (3,6) THEN 1 ELSE 0 END) as rejected,
                   SUM(CASE WHEN a.status IN (1,4) THEN 1 ELSE 0 END) as pending
            FROM annotations a
            JOIN images i ON a.image_id = i.id
            WHERE i.project_id = ?
            GROUP BY a.image_id
        """, (project_id,)).fetchall()
    return {r["image_id"]: dict(r) for r in rows}
