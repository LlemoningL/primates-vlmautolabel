# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""VlmAutoLabel — FastAPI web application.

Single-user, browser-based VLM labeling + review workflow.
"""

import json
import logging
import os
import shutil
import subprocess
import threading
import uuid
from collections import OrderedDict
from pathlib import Path
from queue import Queue, Empty

# 日志：文件（data/log/分钟级时间戳） + 控制台双输出
LOG_DIR = Path(__file__).parent / "data" / "log"
LOG_DIR.mkdir(parents=True, exist_ok=True)

class _MinuteRotatingHandler(logging.FileHandler):
    """按分钟旋转：同一分钟内的日志追加到同一个文件，新分钟创建新文件。
    文件名格式: vlm_YYYYMMDD_HHMM.log (如 vlm_20260708_1532.log)
    多线程安全：emit 加锁（管道/审核/HTTP 线程并发写日志时防止轮转竞争）。
    """
    def __init__(self):
        self._current_slot = None
        self._rotate_lock = threading.Lock()
        super().__init__(str(self._log_path()), encoding="utf-8")

    @staticmethod
    def _log_path():
        ts = __import__("time").strftime("%Y%m%d_%H%M")
        return LOG_DIR / f"vlm_{ts}.log"

    def emit(self, record):
        with self._rotate_lock:
            slot = _MinuteRotatingHandler._log_path()
            if slot != self._current_slot:
                self._current_slot = slot
                self.close()
                self.baseFilename = str(slot)
                self._open()
            super().emit(record)

LOG_FMT = "%(asctime)s.%(msecs)03d [%(levelname)-5s] %(filename)s:%(lineno)d %(funcName)s | %(message)s"
logging.basicConfig(
    level=logging.INFO,
    format=LOG_FMT,
    datefmt="%m-%d %H:%M:%S",
    handlers=[
        _MinuteRotatingHandler(),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("vlm")
# 抑制第三方库冗余日志
for noisy in ["transformers", "torch", "PIL", "processing_locateanything",
              "image_processing_locateanything", "batch_utils", "hybrid_runtime"]:
    logging.getLogger(noisy).setLevel(logging.WARNING)

from fastapi import FastAPI, Request, Form, Query, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import uvicorn

from database import *
from PIL import Image
import torch
from inference import (la_detect, qwen_review, qwen_review_batch, unload_la, unload_qwen,
                       PROMPT_PREFIX, LA_OFFICIAL_PROMPT, get_gpu_memory_gb,
                       get_la_model_path, set_la_model_path,
                       get_qwen_model_path, set_qwen_model_path,
                       crop_head, draw_target_box, CROP_SIZE, CROP_EXPAND, SCORE_MAP,
                       _build_review_message, SYSTEM_MSG, save_hard_sample,
                       DEFAULT_REVIEW_PROMPT)
from bbox_utils import geo_filter, geo_filter_detail
from bbox_utils import nms

MAX_BOXES_PER_IMAGE = 80

app = FastAPI(title="VlmAutoLabel")
_running_tasks: set[str] = set()
_importing: set[str] = set()          # pids with import still running
_import_totals: dict[str, int] = {}   # pid → expected total after rglob scan
_cancel_events: dict[str, threading.Event] = {}  # pid → cancel signal
_task_lock = threading.Lock()
# 042 熔断: 连续批失败计数 — 模型损坏/缺失时避免无限重试循环
# (事故: 导入顺序回归导致每批失败, 管道以 3次/秒 空转 25+ 分钟刷日志 churn 状态)
_consec_fails: dict[str, int] = {}
_MAX_CONSEC_BATCH_FAILS = 5

# Templates & static
HERE = Path(__file__).parent
templates = Jinja2Templates(directory=str(HERE / "templates"))
templates.env.globals["STATUS_NAMES"] = {0: "待标注", 1: "已标注", 2: "通过", 3: "拒绝", 4: "待审", 5: "人工过", 6: "人工拒", 7: "已修改"}
templates.env.globals["PROJECT_STATUS"] = {0: "已创建", 1: "标注中", 2: "审核中", 3: "已完成", 4: "失败"}
STATIC_DIR = HERE / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ── Helper: auto-detect classes from subfolder names ────────────────────

def _detect_classes_from_folders(data_path: str) -> list[str]:
    """Return sorted subfolder names if any exist, otherwise empty list."""
    root = Path(data_path)
    if not root.is_dir():
        return []
    dirs = sorted(
        d.name for d in root.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    )
    return dirs


# ── Pages ────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    projects = list_projects()
    return templates.TemplateResponse(request, "index.html", {"projects": projects})


@app.get("/project/{pid}", response_class=HTMLResponse)
async def project_detail(request: Request, pid: str):
    project = get_project(pid)
    if not project:
        raise HTTPException(404, "Project not found")
    folders = get_folder_stats(pid)
    # 040-M5: 统计合并 — images 3 查询→1, annotations 5 查询→1 (rejected_images 保留原样)
    with get_conn() as c:
        r = c.execute(
            "SELECT COUNT(*), SUM(label_status=2), SUM(review_status=2) FROM images WHERE project_id=?",
            (pid,)).fetchone()
        total, labeled, reviewed = r[0], r[1] or 0, r[2] or 0
        a = c.execute(
            "SELECT SUM(a.status=4), SUM(a.status IN (2,5,7)), SUM(a.status IN (3,6)),"
            " COUNT(DISTINCT CASE WHEN a.status IN (2,5,7) THEN i.id END),"
            " SUM(CASE WHEN a.confidence IS NOT NULL THEN 1 ELSE 0 END), COUNT(a.id)"
            " FROM annotations a JOIN images i ON a.image_id=i.id WHERE i.project_id=?",
            (pid,)).fetchone()
        total_pending = a[0] or 0
        passed_boxes = a[1] or 0
        rejected_boxes = a[2] or 0
        passed_images = a[3] or 0
        # 图片级统计：所有框都拒绝的图（有框, 没有通过/待审, 但存在拒绝）
        rejected_images = c.execute(
            "SELECT COUNT(DISTINCT i.id) FROM images i "
            "JOIN annotations a ON a.image_id=i.id "
            "WHERE i.project_id=? AND a.status IN (3,6) "
            "AND NOT EXISTS (SELECT 1 FROM annotations a2 WHERE a2.image_id=i.id AND a2.status IN (2,5,7,4))",
            (pid,)
        ).fetchone()[0]

    with _task_lock:
        importing = pid in _importing
        expected = _import_totals.get(pid, total)
    # 置信度覆盖率 (035-P3): 模型是否输出置信度 — 0 时 UI 提示阈值暂不生效
    conf_coverage = (a[4] or 0) / a[5] if a[5] else 0.0
    # 默认标注提示词：PROMPT_PREFIX + target
    po = project.get("prompt_overrides") or {}
    det_target = po.get("target", "head") if isinstance(po, dict) else "head"
    return templates.TemplateResponse(request, "project.html", {
        "project": project,
        "folders": folders,
        "total_images": total,
        "expected_total": expected,
        "labeled": labeled,
        "reviewed": reviewed,
        "total_pending": total_pending,
        "passed_boxes": passed_boxes,
        "rejected_boxes": rejected_boxes,
        "passed_images": passed_images,
        "rejected_images": rejected_images,
        "importing": importing,
        "default_review_prompt": DEFAULT_REVIEW_PROMPT,
        "default_la_prompt": PROMPT_PREFIX + " " + det_target.strip() + ".",
        "conf_coverage": conf_coverage,
        # 标注指令模板（前端下拉选项 + 实时预览用，勿在前端写死）:
        #   la_prompt_template = 默认指令; la_official_prompt = LA-3B 官方模板(可选);
        #   la_prompt_saved = 项目当前已保存的指令(空串表示未自定义)
        "la_prompt_template": PROMPT_PREFIX,
        "la_official_prompt": LA_OFFICIAL_PROMPT,
        "la_prompt_saved": (po.get("la_prompt", "") or "").strip() if isinstance(po, dict) else "",
    })


@app.get("/project/{pid}/review/{image_id}", response_class=HTMLResponse)
async def review_image(request: Request, pid: str, image_id: str,
                        queue: str = Query(""), folder: str = Query("")):
    project = get_project(pid)
    if not project:
        raise HTTPException(404, "Project not found")
    image = get_image(image_id)
    if not image or image["project_id"] != pid:
        raise HTTPException(404, "Image not found in this project")
    annotations = get_image_annotations(image_id)

    # Build nav list — 按浏览上下文 (036): 队列页的状态筛选/文件夹筛选都会传入,
    # 工作台导航与当前上下文一致, 不再串队列。
    # queue: ""=全部图, "1"=待审, "reviewed"/"all"/"auto_rejected"/"auto_passed"=对应筛选;
    # folder 非空时与上述条件取交集。
    _STATUS_FILTER_SQL = {
        "1": "a.status = 4",
        "reviewed": "a.status IN (5,6,7)",
        "all": "a.status IN (4,5,6,7)",
        "auto_rejected": "a.status = 3",
        "auto_passed": "a.status = 2",
    }
    queue_nav_ids = []
    if queue in _STATUS_FILTER_SQL:
        sql = ("SELECT DISTINCT i.id FROM images i JOIN annotations a ON a.image_id=i.id "
               "WHERE i.project_id=? AND " + _STATUS_FILTER_SQL[queue])
        params = [pid]
        if folder:
            sql += " AND i.file_name LIKE ? ESCAPE '\\'"
            params.append(like_folder_pattern(folder))
        sql += " ORDER BY i.file_name"
        with get_conn() as c:
            queue_nav_ids = [r[0] for r in c.execute(sql, params).fetchall()]
        nav_items = [{"id": i} for i in queue_nav_ids]
    elif folder:
        # Scope navigation to images in a specific folder
        with get_conn() as c:
            rows = c.execute(
                "SELECT id FROM images WHERE project_id=? AND file_name LIKE ? ESCAPE '\\' ORDER BY file_name",
                (pid, like_folder_pattern(folder)),
            ).fetchall()
        nav_items = [{"id": r[0]} for r in rows]
    else:
        nav_items = [{"id": im["id"]} for im in get_project_images(pid)]

    idx = next((i for i, n in enumerate(nav_items) if n["id"] == image_id), -1)
    prev_id = nav_items[idx - 1]["id"] if idx > 0 else None
    next_id = nav_items[idx + 1]["id"] if idx + 1 < len(nav_items) else None

    # Build query string for prev/next links (URL 编码 folder, 036)
    import urllib.parse as _up
    if queue in _STATUS_FILTER_SQL:
        _parts = ["queue=" + ("1" if queue == "1" else queue)]
        if folder:
            _parts.append("folder=" + _up.quote(folder))
        nav_query = "&".join(_parts)
    elif folder:
        nav_query = "folder=" + _up.quote(folder)
    else:
        nav_query = ""
    # sessionStorage 导航缓存的上下文键 (不同筛选/文件夹互不污染, 036)
    if queue in _STATUS_FILTER_SQL:
        nav_context = "q:" + queue + ":" + folder
    elif folder:
        nav_context = "f:" + folder
    else:
        nav_context = "all"

    # Class label from subfolder name
    image_class = image["file_name"].split("/")[0] if "/" in image["file_name"] else ""
    with get_conn() as c:
        pending_count = c.execute(
            "SELECT COUNT(*) FROM annotations a JOIN images i ON a.image_id=i.id WHERE i.project_id=? AND a.status=4",
            (pid,),
        ).fetchone()[0]

    # 客户端用 sessionStorage 持久化导航（按上下文隔离键），所以 prev/next 改为 JS 驱动
    # 但服务端仍算一份作为兜底 — 所有队列类上下文都下发快照 (036)
    queue_nav_json = json.dumps(queue_nav_ids) if queue in _STATUS_FILTER_SQL else "[]"

    return templates.TemplateResponse(request, "review.html", {
        "project": project,
        "image": image,
        "annotations": annotations,
        "prev_id": prev_id,
        "next_id": next_id,
        "image_url": f"/api/images/{image_id}/file?max_size=1200",
        "queue_src": "queue" if queue in _STATUS_FILTER_SQL else "project",
        "img_idx": str(idx + 1) if idx >= 0 else "?",
        "img_total": str(len(nav_items)),
        "nav_query": nav_query,
        "nav_context": nav_context,
        "image_class": image_class,
        "pending_count": pending_count,
        "queue_nav_json": queue_nav_json,
    })


# ── API: Projects ────────────────────────────────────────────────────────

@app.post("/api/projects")
async def api_create_project(
    name: str = Form(...),
    data_path: str = Form(...),
    target: str = Form(""),  # detection target, e.g. "head"
):
    if not name or not data_path:
        raise HTTPException(400, "name and data_path are required")
    if not Path(data_path).is_dir():
        raise HTTPException(400, f"data_path does not exist: {data_path}")

    # Labels = subfolder names (auto-detected)
    labels = _detect_classes_from_folders(data_path)
    if not labels:
        raise HTTPException(400, "No subfolders found in data_path. Images must be organized in folders by label.")

    # Target = what to detect (e.g. "head"), stored alongside labels in prompt_overrides
    detection_target = target.strip()
    overrides = json.dumps({"target": detection_target}) if detection_target else "{}"

    project = create_project(name, data_path, labels, overrides)

    pid = project["id"]
    with _task_lock:
        _importing.add(pid)

    # All scanning + importing in background — avoid blocking HTTP response
    def _import():
        exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}
        try:
            files = [
                f for f in Path(data_path).rglob("*")
                if f.is_file() and f.suffix.lower() in exts
            ]
            logger.info(f"项目 {pid[:8]} 导入开始: {len(files)} 张图片")
            with _task_lock:
                _import_totals[pid] = len(files)
            # Bulk insert in batches of 10000 (040-M3: 缩短写锁持有)
            BATCH = 10000
            for i in range(0, len(files), BATCH):
                batch = files[i:i + BATCH]
                try:
                    bulk_import_images(pid, [
                        (str(f.relative_to(data_path)), 0, 0) for f in batch
                    ])
                except Exception:
                    import traceback
                    logger.exception("异常")
        finally:
            with _task_lock:
                _importing.discard(pid)
                _import_totals.pop(pid, None)
            logger.info(f"项目 {pid[:8]} 导入完成")
    threading.Thread(target=_import, daemon=True).start()

    return RedirectResponse(f"/project/{project['id']}", status_code=303)


@app.post("/api/projects/{pid}/delete")
async def api_delete_project(pid: str):
    """Delete a project and all its images/annotations (CASCADE)."""
    project = get_project(pid)
    if not project:
        raise HTTPException(404)
    with get_conn() as c:
        c.execute("DELETE FROM projects WHERE id=?", (pid,))
    # 040-L4: 清理导出产物 (目录 + zip), 避免孤儿文件堆积
    shutil.rmtree(HERE / "data" / f"export_{pid}", ignore_errors=True)
    try:
        (HERE / "data" / f"export_{pid}.zip").unlink(missing_ok=True)
    except OSError:
        pass
    return RedirectResponse("/", status_code=303)


@app.post("/api/projects/{pid}/reset-label")
async def api_reset_label_status(pid: str):
    """Reset label_status so annotation can retry failed/skipped images."""
    with get_conn() as c:
        c.execute("UPDATE images SET label_status=0 WHERE project_id=? AND label_status=3", (pid,))
    return {"status": "ok"}


@app.post("/api/projects/{pid}/reset-review")
async def api_reset_review_status(pid: str):
    """Reset review_status so review can retry failed images."""
    with get_conn() as c:
        c.execute("UPDATE images SET review_status=0 WHERE project_id=? AND review_status=3", (pid,))
    return {"status": "ok"}


@app.post("/api/projects/{pid}/cancel")
async def api_cancel_task(pid: str):
    """Cancel running annotation or review task. Thread exits at next batch boundary."""
    with _task_lock:
        evt = _cancel_events.get(pid)
        if evt:
            evt.set()
        # Don't discard from _running_tasks — let the thread finish gracefully.
        # The thread will clean itself up at the next batch boundary (~3s).
    return {"status": "ok"}


@app.get("/api/projects/{pid}/running")
async def api_is_running(pid: str):
    """Check if a task is currently running for this project."""
    with _task_lock:
        return {"running": pid in _running_tasks, "importing": pid in _importing}


@app.get("/api/projects/{pid}/confidence-stats")
async def api_confidence_stats(pid: str):
    """Return LA-3B confidence distribution for the project."""
    with get_conn() as c:
        rows = c.execute("""
            SELECT CAST(confidence * 10 AS INTEGER) * 10 AS bucket,
                   COUNT(*) as count
            FROM annotations a
            JOIN images i ON a.image_id = i.id
            WHERE i.project_id = ? AND a.confidence IS NOT NULL
            GROUP BY bucket ORDER BY bucket
        """, (pid,)).fetchall()
    total = sum(r["count"] for r in rows)
    # Also get review status counts
    with get_conn() as c:
        above_pass = c.execute("""
            SELECT COUNT(*) FROM annotations a JOIN images i ON a.image_id=i.id
            WHERE i.project_id=? AND a.confidence IS NOT NULL AND a.confidence >= 0.97
        """, (pid,)).fetchone()[0]
        below_reject = c.execute("""
            SELECT COUNT(*) FROM annotations a JOIN images i ON a.image_id=i.id
            WHERE i.project_id=? AND a.confidence IS NOT NULL AND a.confidence <= 0.5
        """, (pid,)).fetchone()[0]
    return {
        "buckets": [{"range": f"{r['bucket']/10:.1f}-{(r['bucket']+10)/10:.1f}", "count": r["count"]} for r in rows],
        "total": total,
        "above_pass": above_pass,
        "below_reject": below_reject,
    }


@app.post("/api/projects/{pid}/prompt")
async def api_update_prompt(pid: str, target: str = Form(...),
                             batch_size: int = Form(4),
                             review_batch_size: int = Form(2),
                             pass_threshold: float = Form(0.7),
                             reject_threshold: float = Form(0.4),
                             chunk_size: int = Form(5000),
                             crop_size: int = Form(448),
                             conf_pass: float = Form(0.97),
                             conf_reject: float = Form(0.5),
                             la_prompt: str = Form(""),
                             review_prompt: str = Form("")):
    """Update detection target, batch sizes, review thresholds, prompts, and crop config."""
    project = get_project(pid)
    if not project:
        raise HTTPException(404)
    overrides = project.get("prompt_overrides") or {}
    if isinstance(overrides, str):
        overrides = json.loads(overrides)
    overrides["target"] = target.strip()
    overrides["batch_size"] = batch_size
    overrides["review_batch_size"] = max(1, min(6, review_batch_size))
    overrides["pass_threshold"] = round(max(0.3, min(0.95, pass_threshold)), 2)
    overrides["reject_threshold"] = round(max(0.05, min(0.7, reject_threshold)), 2)
    overrides["chunk_size"] = max(0, chunk_size)
    overrides["crop_size"] = max(224, min(640, crop_size))
    overrides["conf_pass"] = round(max(0.8, min(0.99, conf_pass)), 2)
    overrides["conf_reject"] = round(max(0.1, min(0.6, conf_reject)), 2)
    overrides["la_prompt"] = la_prompt.strip()
    overrides["review_prompt"] = review_prompt.strip()
    with get_conn() as c:
        c.execute(
            "UPDATE projects SET prompt_overrides=? WHERE id=?",
            (json.dumps(overrides), pid),
        )
    return {"status": "ok"}


# ── API: Native file picker (zenity) ──────────────────────────────────────

@app.get("/api/pick-folder")
async def api_pick_folder(starting: str = Query("")):
    """Open the system native folder picker and return the selected path.

    ``starting`` is used as the initial directory if the path exists.
    """
    import os
    env = os.environ.copy()
    for k in list(env):
        if k.endswith("_PROXY") or k.endswith("_proxy"):
            del env[k]
    cmd = ["zenity", "--file-selection", "--directory", "--title=选择图片文件夹"]
    if starting and Path(starting).is_dir():
        cmd += ["--filename=" + starting + "/"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
        path = result.stdout.strip()
        if path and Path(path).is_dir():
            return {"path": path,
                    "labels": _detect_classes_from_folders(path)}
        return {"path": "", "labels": []}
    except Exception as e:
        return {"path": "", "labels": [], "error": str(e)}


# ── API: File browser (server-side for breadcrumb nav) ───────────────────

@app.get("/api/browse")
async def api_browse(path: str = Query("/")):
    """List directories for the file browser UI.
    Returns subdirectories and breadcrumbs for navigation.
    """
    p = Path(path)
    if not p.exists():
        raise HTTPException(404, f"Path not found: {path}")
    if not p.is_dir():
        raise HTTPException(404, f"Not a directory: {path}")

    dirs = []
    try:
        for entry in sorted(p.iterdir()):
            if entry.is_dir() and not entry.name.startswith("."):
                dirs.append({
                    "name": entry.name,
                    "path": str(entry),
                })
    except PermissionError:
        pass

    # Breadcrumbs
    parts = p.parts
    breadcrumbs = []
    acc = Path(parts[0])  # "/"
    for part in parts[1:]:
        acc = acc / part
        breadcrumbs.append({"name": part, "path": str(acc)})

    return {
        "path": str(p),
        "breadcrumbs": [{"name": parts[0] or "/", "path": str(Path(parts[0] or "/"))}] + breadcrumbs,
        "dirs": dirs,
        "parent": str(p.parent) if p.parent != p else None,
    }


@app.post("/api/projects/{pid}/scan")
async def api_scan_images(pid: str):
    project = get_project(pid)
    if not project:
        raise HTTPException(404)
    count = import_images_from_folder(pid, project["data_root_path"])
    return {"imported": count}


# ── API: Model paths (runtime only, not persisted) ──────────────────────

@app.get("/api/model-paths")
async def api_get_model_paths():
    return {
        "la_path": get_la_model_path(),
        "qwen_path": get_qwen_model_path(),
    }


@app.post("/api/model-paths")
async def api_set_model_paths(la_path: str = Form(""), qwen_path: str = Form("")):
    errors = {}
    if la_path:
        if not set_la_model_path(la_path):
            errors["la_path"] = f"目录不存在: {la_path}"
    if qwen_path:
        if not set_qwen_model_path(qwen_path):
            errors["qwen_path"] = f"目录不存在: {qwen_path}"
    if errors:
        raise HTTPException(400, json.dumps(errors))
    return {"status": "ok", "la_path": get_la_model_path(), "qwen_path": get_qwen_model_path()}


# ── API: Theme (server-side cookie persistence) ─────────────────────────


@app.get("/api/theme")
async def api_set_theme(theme: str = Query("light")):
    """Set theme via HTTP Set-Cookie header (most reliable persistence).
    Called by theme.js toggle() — browser sends this cookie with every request.
    """
    from fastapi.responses import JSONResponse
    resp = JSONResponse({"status": "ok", "theme": theme})
    resp.set_cookie(
        key="vlm_theme",
        value=theme,
        max_age=31536000,
        path="/",
        samesite="lax",
    )
    return resp


# ── API: Annotation ─────────────────────────────────────────────────────

@app.post("/api/projects/{pid}/annotate")
async def api_run_annotation(pid: str):
    project = get_project(pid)
    if not project:
        raise HTTPException(404)

    with _task_lock:
        if pid in _running_tasks:
            raise HTTPException(409, "Task already running for this project")
        _running_tasks.add(pid)

    # Resolve detection target + batch_size from project.prompt_overrides
    overrides = project.get("prompt_overrides") or {}
    if isinstance(overrides, str):
        overrides = json.loads(overrides)
    target = overrides.get("target", "").strip() if isinstance(overrides, dict) else ""
    batch_size = int(overrides.get("batch_size", 4)) if isinstance(overrides, dict) else 4
    batch_size = min(batch_size, 16)
    chunk_size = int(overrides.get("chunk_size", 5000)) if isinstance(overrides, dict) else 5000
    la_prompt = str(overrides.get("la_prompt", "") or "").strip() if isinstance(overrides, dict) else ""

    update_project_status(pid, PROJ_LABELING)

    cancel_evt = threading.Event()
    with _task_lock:
        _cancel_events[pid] = cancel_evt

    def task():
        try:
            _run_annotation(pid, project["classes"], target, batch_size, chunk_size, cancel_evt, la_prompt)
            update_project_status(pid, PROJ_REVIEWING)
        except Exception as e:
            import traceback
            logger.exception("异常")
            update_project_status(pid, PROJ_FAILED)
        finally:
            with _task_lock:
                _running_tasks.discard(pid)
                _cancel_events.pop(pid, None)
            _consec_fails.pop(pid, None)  # 042: 计数器生命周期随任务
            unload_la()

    threading.Thread(target=task, daemon=True).start()
    return {"status": "started"}


# ── API: Review ───────────────────────────────────────────────────────────

@app.post("/api/projects/{pid}/review")
async def api_run_review(pid: str):
    project = get_project(pid)
    if not project:
        raise HTTPException(404)

    with _task_lock:
        if pid in _running_tasks:
            raise HTTPException(409, "Task already running for this project")
        _running_tasks.add(pid)

    overrides = project.get("prompt_overrides") or {}
    if isinstance(overrides, str):
        overrides = json.loads(overrides)
    review_bs = int(overrides.get("review_batch_size", 2)) if isinstance(overrides, dict) else 2
    review_bs = max(1, min(6, review_bs))
    pass_th = float(overrides.get("pass_threshold", 0.7)) if isinstance(overrides, dict) else 0.7
    reject_th = float(overrides.get("reject_threshold", 0.4)) if isinstance(overrides, dict) else 0.4

    cancel_evt = threading.Event()
    with _task_lock:
        _cancel_events[pid] = cancel_evt

    def task():
        try:
            _run_review(pid, review_bs, pass_th, reject_th, cancel_evt)
            with _task_lock:
                importing = pid in _importing
            with get_conn() as conn:
                remaining = conn.execute(
                    "SELECT COUNT(*) FROM images WHERE project_id=? AND label_status=0",
                    (pid,),
                ).fetchone()[0]
            if remaining > 0 or pid in _importing:
                update_project_status(pid, PROJ_REVIEWING)
            else:
                update_project_status(pid, PROJ_COMPLETED)
        except Exception as e:
            import traceback
            logger.exception("异常")
            update_project_status(pid, PROJ_FAILED)
        finally:
            with _task_lock:
                _running_tasks.discard(pid)
                _cancel_events.pop(pid, None)
            unload_qwen()

    threading.Thread(target=task, daemon=True).start()
    return {"status": "started"}


# ── Review queue ─────────────────────────────────────────────────────────

@app.get("/project/{pid}/review-queue", response_class=HTMLResponse)
async def review_queue_page(request: Request, pid: str, folder: str = Query(""),
                            sort: str = Query("score"), status: str = Query("pending")):
    project = get_project(pid)
    if not project:
        raise HTTPException(404, "Project not found")
    items = get_review_queue(pid, sort=sort, folder=folder, limit=500, status_filter=status)
    folders = get_folder_stats(pid)
    counts = get_queue_filter_counts(pid)
    return templates.TemplateResponse(request, "review_queue.html", {
        "project": project,
        "items": items,
        "folders": folders,
        "filter_folder": folder,
        "sort": sort,
        "status_filter": status,
        "counts": counts,
    })


# ── API: Review actions ──────────────────────────────────────────────────

@app.post("/api/annotations/{aid}/pass")
async def api_pass_annotation(aid: str):
    update_annotation_status(aid, STATUS_HUMAN_PASSED)
    return {"status": "ok"}


@app.post("/api/annotations/{aid}/reject")
async def api_reject_annotation(aid: str):
    update_annotation_status(aid, STATUS_HUMAN_REJECTED)
    return {"status": "ok"}


@app.post("/api/annotations/{aid}/modify")
async def api_modify_annotation(aid: str, x1: float = Form(...), y1: float = Form(...),
                                 x2: float = Form(...), y2: float = Form(...)):
    update_annotation_box(aid, x1, y1, x2, y2)
    return {"status": "ok"}


@app.post("/api/annotations/batch-save")
async def api_batch_save(actions: str = Form(...)):
    """Batch save review actions. actions is a JSON array:
    [{"id":"...","action":"pass"}, {"id":"...","action":"reject"},
     {"id":"...","action":"delete"},
     {"id":"...","action":"modify","x1":0.1,"y1":0.1,"x2":0.9,"y2":0.9}]
    """
    import json as _json
    try:
        items = _json.loads(actions)
    except Exception:
        raise HTTPException(400, "Invalid JSON")
    if not isinstance(items, list):
        raise HTTPException(400, "actions must be a JSON array")
    skipped = [0]

    def _tx():  # 040-M3: 整事务 retry_on_locked (写锁竞争退避重试)
        skipped[0] = 0
        with get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for item in items:
                if not isinstance(item, dict) or "id" not in item or "action" not in item:
                    skipped[0] += 1
                    continue
                aid = item["id"]
                action = item["action"]
                if action == "pass":
                    conn.execute("UPDATE annotations SET status=? WHERE id=?", (STATUS_HUMAN_PASSED, aid))
                elif action == "reject":
                    conn.execute("UPDATE annotations SET status=? WHERE id=?", (STATUS_HUMAN_REJECTED, aid))
                elif action == "delete":
                    conn.execute("DELETE FROM annotations WHERE id=?", (aid,))
                elif action == "modify":
                    x1, y1, x2, y2 = item["x1"], item["y1"], item["x2"], item["y2"]
                    old = conn.execute("SELECT x1,y1,x2,y2 FROM annotations WHERE id=?", (aid,)).fetchone()
                    if old:
                        orig = _json.dumps({"x1": old[0], "y1": old[1], "x2": old[2], "y2": old[3]})
                        conn.execute(
                            "UPDATE annotations SET x1=?,y1=?,x2=?,y2=?,status=?,modified_from=? WHERE id=?",
                            (x1, y1, x2, y2, STATUS_HUMAN_MODIFIED, orig, aid),
                        )
            conn.execute("COMMIT")

    retry_on_locked(_tx)
    return {"status": "ok", "saved": len(items) - skipped[0], "skipped": skipped[0]}


@app.post("/api/annotations/{aid}/delete")
async def api_delete_annotation(aid: str):
    """Delete a single annotation box."""
    with get_conn() as c:
        c.execute("DELETE FROM annotations WHERE id=?", (aid,))
    return {"status": "ok"}


@app.post("/api/annotations/{image_id}/create")
async def api_create_annotation(image_id: str, class_name: str = Form(...),
                                 x1: float = Form(...), y1: float = Form(...),
                                 x2: float = Form(...), y2: float = Form(...)):
    """Create a manual annotation (for review page add-box)."""
    image = get_image(image_id)
    if not image:
        raise HTTPException(404, "Image not found")
    aid = create_annotation(
        image_id=image_id, class_name=class_name,
        x1=x1, y1=y1, x2=x2, y2=y2,
        status=STATUS_PENDING_HUMAN,
    )
    return {"status": "ok", "id": aid}


@app.post("/api/annotations/{aid}/set-status")
async def api_set_annotation_status(aid: str, status: int = Form(...)):
    """Set annotation status (for review: S=mark unsure, R=reset to pending)."""
    if status not in range(0, 8):  # 合法标注状态 0-7
        raise HTTPException(400, f"Invalid status: {status}")
    update_annotation_status(aid, status)
    return {"status": "ok"}


# ── API: Image serving ───────────────────────────────────────────────────

# 040-L7: 缩放结果 LRU 缓存 — 同一张图会被封面/队列/工作台反复请求,
# 避免重复 PIL 解码+缩放 (2400×1080 原图解码是主要 CPU 开销)。
# 键含 mtime_ns: 文件被替换自动失效。上限 200 张 (~10-20MB)。
_IMG_CACHE: "OrderedDict" = OrderedDict()
_IMG_CACHE_MAX = 200
_IMG_CACHE_LOCK = threading.Lock()


@app.get("/api/images/{image_id}/file")
async def api_image_file(image_id: str, max_size: int = Query(0)):
    with get_conn() as c:
        row = c.execute("SELECT p.data_root_path, i.file_name FROM images i "
                        "JOIN projects p ON i.project_id = p.id WHERE i.id=?",
                        (image_id,)).fetchone()
    if not row:
        raise HTTPException(404)
    img_path = Path(row[0]) / row[1]
    if not img_path.exists():
        raise HTTPException(404, f"Image file not found: {img_path}")
    if max_size > 0:
        try:
            _st = img_path.stat()
            _key = (str(img_path), _st.st_mtime_ns, max_size)
            with _IMG_CACHE_LOCK:
                _hit = _IMG_CACHE.get(_key)
                if _hit is not None:
                    _IMG_CACHE.move_to_end(_key)
                    return __import__("fastapi").responses.Response(content=_hit, media_type="image/jpeg")
            from PIL import Image
            img = Image.open(img_path)
            w, h = img.size
            if max(w, h) > max_size:
                scale = max_size / max(w, h)
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
                buf = __import__("io").BytesIO()
                img.save(buf, format="JPEG", quality=85)
                _data = buf.getvalue()
                with _IMG_CACHE_LOCK:
                    _IMG_CACHE[_key] = _data
                    while len(_IMG_CACHE) > _IMG_CACHE_MAX:
                        _IMG_CACHE.popitem(last=False)
                return __import__("fastapi").responses.Response(content=_data, media_type="image/jpeg")
        except Exception:
            pass
    return FileResponse(str(img_path))


@app.get("/api/folder-images/{pid}")
async def api_folder_images(pid: str, folder: str = Query(...),
                            offset: int = Query(0), limit: int = Query(50)):
    """Return images in a specific folder for the tree view. Supports pagination.

    分页在 SQL 层完成 (LIMIT/OFFSET), 避免大文件夹全量加载。
    """
    limit = max(1, min(limit, 500))
    with get_conn() as c:
        total = c.execute(
            "SELECT COUNT(*) FROM images WHERE project_id=? AND file_name LIKE ? ESCAPE '\\'",
            (pid, like_folder_pattern(folder)),
        ).fetchone()[0]
    page = get_folder_images(pid, folder, limit=limit, offset=offset)
    return {
        "total": total,
        "items": [{
            "id": im["id"],
            "file_name": im["file_name"],
            "ann_count": im["ann_count"] or 0,
            "pending_count": im["pending_count"] or 0,
            "passed_count": im["passed_count"] or 0,
            "rejected_count": im["rejected_count"] or 0,
        } for im in page],
    }


@app.get("/api/folder-covers/{pid}")
async def api_folder_covers(pid: str):
    """Return {folder_name: first_image_id} for all folders in a project.

    040-M4: SQL 窗口函数每文件夹取首图 — 不再全表拉行到 Python 循环
    (大规模项目 26 万+ 行实测显著降低耗时与内存峰值)。语义与旧版一致:
    文件夹 = 路径首段; 无斜杠文件以自身名为键; 同文件夹按 file_name 序取首。
    """
    with get_conn() as c:
        rows = c.execute("""
            SELECT folder, id FROM (
                SELECT (CASE WHEN instr(file_name, '/') > 0
                             THEN substr(file_name, 1, instr(file_name, '/') - 1)
                             ELSE file_name END) AS folder,
                       id,
                       row_number() OVER (
                           PARTITION BY (CASE WHEN instr(file_name, '/') > 0
                                              THEN substr(file_name, 1, instr(file_name, '/') - 1)
                                              ELSE file_name END)
                           ORDER BY file_name) AS rn
                FROM images WHERE project_id=?
            ) WHERE rn = 1
        """, (pid,)).fetchall()
    return {r["folder"]: r["id"] for r in rows}


@app.get("/api/projects/{pid}/status")
async def api_project_status(pid: str):
    project = get_project(pid)
    if not project:
        raise HTTPException(404)
    # 040-M5: 统计合并 (轮询接口, 查询数 7→3)
    with get_conn() as c:
        r = c.execute(
            "SELECT COUNT(*), SUM(label_status=2), SUM(review_status=2) FROM images WHERE project_id=?",
            (pid,)).fetchone()
        total, labeled, reviewed = r[0], r[1] or 0, r[2] or 0
        a = c.execute(
            "SELECT SUM(a.status IN (2,5,7)), SUM(a.status IN (3,6)),"
            " COUNT(DISTINCT CASE WHEN a.status IN (2,5,7) THEN i.id END)"
            " FROM annotations a JOIN images i ON a.image_id=i.id WHERE i.project_id=?",
            (pid,)).fetchone()
        passed_boxes = a[0] or 0
        rejected_boxes = a[1] or 0
        passed_images = a[2] or 0
        rejected_images = c.execute(
            "SELECT COUNT(DISTINCT i.id) FROM images i JOIN annotations a ON a.image_id=i.id "
            "WHERE i.project_id=? AND a.status IN (3,6) "
            "AND NOT EXISTS (SELECT 1 FROM annotations a2 WHERE a2.image_id=i.id AND a2.status IN (2,5,7,4))",
            (pid,)
        ).fetchone()[0]
    with _task_lock:
        importing = pid in _importing
        expected = _import_totals.get(pid, total)
    return {
        "status": project["status"],
        "total_images": total,
        "expected_total": expected,
        "processed": labeled if project["status"] == PROJ_LABELING else reviewed,
        "labeled": labeled,
        "reviewed": reviewed,
        "passed_boxes": passed_boxes,
        "rejected_boxes": rejected_boxes,
        "passed_images": passed_images,
        "rejected_images": rejected_images,
        "importing": importing,
    }


@app.get("/api/projects/{pid}/export")
async def api_export(pid: str):
    """Export COCO JSON annotations with image list (no image files)."""
    project = get_project(pid)
    if not project:
        raise HTTPException(404)

    export_dir = HERE / "data" / f"export_{pid}"
    shutil.rmtree(export_dir, ignore_errors=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    annotations = get_project_annotations(pid)
    db_images = get_project_images(pid)

    cats = {name: i + 1 for i, name in enumerate(sorted(project["classes"]))}
    img_map = {im["id"]: im for im in db_images}

    used_images: set[str] = set()
    coco_annotations = []
    ann_id = 1
    for a in annotations:
        if a["status"] not in (STATUS_AUTO_PASSED, STATUS_HUMAN_PASSED, STATUS_HUMAN_MODIFIED):
            continue
        img = img_map.get(a["image_id"])
        if not img:
            continue
        iw, ih = img["width"] or 1, img["height"] or 1
        px1, py1 = round(a["x1"] * iw), round(a["y1"] * ih)
        px2, py2 = round(a["x2"] * iw), round(a["y2"] * ih)
        bw, bh = px2 - px1, py2 - py1
        cls_id = cats.get(a["class_name"])
        if cls_id is None:
            continue
        coco_annotations.append({
            "id": ann_id,
            "image_id": a["image_id"],
            "category_id": cls_id,
            "bbox": [px1, py1, bw, bh],
            "area": bw * bh,
            "iscrowd": 0,
        })
        used_images.add(a["image_id"])
        ann_id += 1

    coco_images = [
        {"id": im["id"], "file_name": im["file_name"],
         "width": im["width"], "height": im["height"]}
        for im in db_images if im["id"] in used_images
    ]

    (export_dir / "annotations.json").write_text(
        json.dumps({
            "images": coco_images,
            "annotations": coco_annotations,
            "categories": [{"id": v, "name": k} for k, v in sorted(cats.items())],
        }, indent=2, ensure_ascii=False)
    )

    zip_path = HERE / "data" / f"export_{pid}.zip"
    shutil.make_archive(str(zip_path.with_suffix("")), "zip", export_dir)
    return FileResponse(str(zip_path), filename=f"{project['name']}.zip")


# ── Core logic ───────────────────────────────────────────────────────────

def import_images_from_folder(project_id: str, folder: str) -> int:
    """Scan folder (recursively) for images and import into DB (batched bulk insert)."""
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}
    files = [
        f for f in Path(folder).rglob("*")
        if f.is_file() and f.suffix.lower() in exts
    ]
    count = 0
    BATCH = 10000  # 040-M3
    for i in range(0, len(files), BATCH):
        batch = files[i:i + BATCH]
        count += bulk_import_images(project_id, [
            (str(f.relative_to(folder)), 0, 0) for f in batch
        ])
    return count


def _run_annotation(pid: str, labels: list[str], target: str = "",
                    batch_size: int = 4, chunk_size: int = 5000,
                    cancel_evt: threading.Event = None,
                    la_prompt: str = ""):
    """Run LA-3B on unprocessed images with breakpoint resume and batched inference.

    batch_size: images per LA-3B generate call.
    chunk_size: max images to process in this run (0 = unlimited, for large datasets).
    la_prompt: custom prompt prefix (overrides PROMPT_PREFIX).

    Async prefetch: while the GPU processes one batch via LA-3B, a background thread
    loads + resizes the next batch (CPU), overlapping I/O with inference.
    """
    project = get_project(pid)
    if not project:
        return
    root = Path(project["data_root_path"])
    detection_target = target.strip() or "object"
    MAX_PX = 1024

    def _fail_batch(iids, msg):
        """批失败: 标图片失败 + 累计计数; 连续失败达阈值抛熔断 (042)。"""
        logger.error(msg)
        for iid in iids:
            with get_conn() as c:
                c.execute("UPDATE images SET label_status=3 WHERE id=?", (iid,))
        _consec_fails[pid] = _consec_fails.get(pid, 0) + 1
        if _consec_fails[pid] >= _MAX_CONSEC_BATCH_FAILS:
            raise RuntimeError(
                f"标注熔断: pid={pid[:8]} 连续 {_consec_fails[pid]} 批失败, 中止本轮 "
                f"(请检查模型路径/GPU 状态; 任一批成功后计数自动清零)")

    # Reset stuck processing images (killed mid-task)
    with get_conn() as c:
        c.execute("UPDATE images SET label_status=0 WHERE project_id=? AND label_status=1", (pid,))
    # Fetch pending + failed
    with get_conn() as c:
        rows = c.execute(
            "SELECT * FROM images WHERE project_id=? AND label_status IN (0,3) ORDER BY file_name",
            (pid,),
        ).fetchall()
    pending = [dict(r) for r in rows]

    # ── Chunk limiting: only process N images per run (for large datasets) ──
    processed = 0
    batch_num = 0

    # ── Local helper: load & resize a batch of images ──
    def _load_one(batch_slice):
        imgs, lbls, ids = [], [], []
        for im in batch_slice:
            img_path = root / im["file_name"]
            if not img_path.exists():
                with get_conn() as c:
                    c.execute("UPDATE images SET label_status=3 WHERE id=?", (im["id"],))
                continue
            file_path = Path(im["file_name"])
            label = file_path.parent.name if file_path.parent != Path(".") else "unknown"
            with get_conn() as c:
                c.execute("UPDATE images SET label_status=1 WHERE id=?", (im["id"],))
            try:
                with Image.open(img_path) as _img:
                    pil_img = _img.convert("RGB")
                w, h = pil_img.size
                # Store real dimensions for accurate COCO export
                if im.get("width", 0) != w or im.get("height", 0) != h:
                    with get_conn() as c:
                        c.execute("UPDATE images SET width=?, height=? WHERE id=?", (w, h, im["id"],))
                if max(w, h) > MAX_PX:
                    scale = MAX_PX / max(w, h)
                    pil_img = pil_img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
            except Exception as e:
                logger.warning(f"图片加载失败 {img_path}: {e}")
                with get_conn() as c:
                    c.execute("UPDATE images SET label_status=3 WHERE id=?", (im["id"],))
                continue
            imgs.append(pil_img)
            lbls.append(label)
            ids.append(im["id"])
        return imgs, lbls, ids

    # ── Background worker: load a batch into a shared holder ──
    def _loader_worker(batch_slice, holder):
        holder.append(_load_one(batch_slice))

    # ── Batched processing with async prefetch ──
    prefetched = None       # (imgs, labels, ids) ready for the next iteration
    prefetch_thread = None

    for batch_start in range(0, len(pending), batch_size):
        batch_num += 1
        if cancel_evt and cancel_evt.is_set():
            break
        if chunk_size > 0 and processed >= chunk_size:
            break
        batch = pending[batch_start:batch_start + batch_size]

        # ── Load current batch (use prefetched data if available) ──
        if prefetched is not None:
            batch_imgs, batch_labels, batch_ids = prefetched
            prefetched = None
        else:
            batch_imgs, batch_labels, batch_ids = _load_one(batch)

        if not batch_imgs:
            continue

        # ── Start prefetching NEXT batch in background ──
        # 注意: 下一批将超出本轮 chunk 限制时不再预取, 避免白加载一批图
        next_start = batch_start + batch_size
        chunk_hit = chunk_size > 0 and next_start >= chunk_size
        if next_start < len(pending) and not chunk_hit:
            next_slice = pending[next_start:next_start + batch_size]
            pf_holder = []
            prefetch_thread = threading.Thread(
                target=_loader_worker, args=(next_slice, pf_holder), daemon=True,
            )
            prefetch_thread.start()
            pf_ref = pf_holder
        else:
            prefetch_thread = None

        # Single batched LA-3B call (GPU runs in parallel with background prefetch)
        try:
            all_results = la_detect(batch_imgs, detection_target, prompt_prefix=la_prompt)
            torch.cuda.empty_cache()
        except Exception as e:
            torch.cuda.empty_cache()
            if prefetch_thread:
                prefetch_thread.join()
            _fail_batch(batch_ids, f"LA-3B 批检测失败 (batch_size={len(batch_ids)}): {e}")
            continue

        # ── Wait for prefetch to finish ──
        if prefetch_thread:
            prefetch_thread.join()
            prefetched = pf_ref[0]

        # ── Parse and save results for this batch (single transaction) ──
        batch_ok = 0; batch_fail = 0; batch_boxes = 0
        try:
            def _tx():  # 040-M3: 写锁竞争退避重试 (回滚后重试安全, UUID 每轮重新生成)
                n_boxes = 0
                with get_conn() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    for im_idx, (iid, label) in enumerate(zip(batch_ids, batch_labels)):
                        boxes = all_results[im_idx]
                        if len(boxes) > 0:
                            boxes = nms(boxes, iou_threshold=0.5)
                            boxes = boxes[:MAX_BOXES_PER_IMAGE]
                        for box in boxes:
                            conn.execute(
                                "INSERT INTO annotations (id, image_id, class_name, x1, y1, x2, y2, confidence, status) "
                                "VALUES (?,?,?,?,?,?,?,?,?)",
                                (str(uuid.uuid4()), iid, label if label else box["class_name"],
                                 box["bbox"][0], box["bbox"][1], box["bbox"][2], box["bbox"][3],
                                 box.get("confidence"), STATUS_AUTO_LABELED)
                            )
                        conn.execute("UPDATE images SET label_status=2, processed=1 WHERE id=?", (iid,))
                        n_boxes += len(boxes)
                    conn.execute("COMMIT")
                return n_boxes
            batch_boxes = retry_on_locked(_tx)
            processed += len(batch_ids); batch_ok += len(batch_ids)
        except Exception as e:
            _fail_batch(batch_ids, f"标注批写入失败 (batch_size={len(batch_ids)}): {e}")
            continue

        _consec_fails[pid] = 0  # 批成功 → 熔断计数清零 (042)
        logger.info(f"pid={pid[:8]} 标注 batch=#{batch_num} imgs={batch_ok}/{batch_ok+batch_fail} boxes={batch_boxes}")


def _run_review(pid: str, batch_size: int = 4, pass_th: float = 0.7, reject_th: float = 0.4,
                 cancel_evt: threading.Event = None,
                 review_prompt: str = "", crop_size: int = 448,
                 conf_pass: float = 0.97, conf_reject: float = 0.5):
    """审核流程：几何过滤 → 置信度预过滤 → Crop 分类审核（异步 crop 管道 生产者-消费者）。"""
    project = get_project(pid)
    if not project:
        return
    root = Path(project["data_root_path"])

    # Reset stuck reviews
    with get_conn() as c:
        c.execute("UPDATE images SET review_status=0 WHERE project_id=? AND review_status=1", (pid,))
    # Fetch pending + failed
    with get_conn() as c:
        rows = c.execute(
            "SELECT * FROM images WHERE project_id=? AND review_status IN (0,3) AND label_status=2 ORDER BY file_name",
            (pid,),
        ).fetchall()
    all_imgs = [dict(r) for r in rows]

    # ── 异步 crop 管道 ──
    # 共享状态：生产者填充队列，消费者分批 Qwen 审核
    queue: Queue = Queue()
    fully_processed_ids: list = []
    stat_counts = {"geo": 0, "conf_pass": 0, "conf_rej": 0, "crops": 0}

    def _crop_worker():
        """生产者线程：逐图加载 → 几何/置信度过滤 → 生成 crop → 入队。"""
        try:
            for im in all_imgs:
                if cancel_evt and cancel_evt.is_set():
                    return
                annotations = get_image_annotations(im["id"])
                boxes = [a for a in annotations if a["status"] == STATUS_AUTO_LABELED]
                if not boxes:
                    with get_conn() as c:
                        c.execute("UPDATE images SET review_status=2 WHERE id=?", (im["id"],))
                    continue
                img_path = root / im["file_name"]
                if not img_path.exists():
                    # 文件丢失: 标记失败, 避免每轮审核都重复重试
                    logger.warning(f"审核图片不存在, 标记失败: {img_path}")
                    with get_conn() as c:
                        c.execute("UPDATE images SET review_status=3 WHERE id=?", (im["id"],))
                    continue

                try:
                    pil_img = Image.open(img_path).convert("RGB")
                except Exception:
                    logger.warning(f"审核图片加载失败 {img_path}")
                    with get_conn() as c:
                        c.execute("UPDATE images SET review_status=3 WHERE id=?", (im["id"],))
                    continue

                img_all_prefiltered = True
                for a in boxes:
                    if cancel_evt and cancel_evt.is_set():
                        return
                    box_data = {"bbox": [a["x1"], a["y1"], a["x2"], a["y2"]]}

                    # 几何过滤 (judge_detail 记录命中规则, 035)
                    gd = geo_filter_detail(box_data)
                    if gd:
                        update_annotation_status(a["id"], STATUS_AUTO_REJECTED, 0.0,
                                                 judge_detail={"source": "geo", **gd})
                        stat_counts["geo"] += 1
                        continue

                    # 置信度预过滤 (当前 LA-3B 不输出置信度, confidence 为 NULL 时跳过)
                    conf = a.get("confidence")
                    if conf is not None:
                        if conf >= conf_pass:
                            update_annotation_status(a["id"], STATUS_AUTO_PASSED, 0.9,
                                                     judge_detail={"source": "conf", "confidence": conf, "action": "pass"})
                            stat_counts["conf_pass"] += 1
                            continue
                        elif conf <= conf_reject:
                            update_annotation_status(a["id"], STATUS_AUTO_REJECTED, 0.0,
                                                     judge_detail={"source": "conf", "confidence": conf, "action": "reject"})
                            stat_counts["conf_rej"] += 1
                            continue

                    # Crop + 红框 → 入队
                    crop = crop_head(pil_img, {"bbox": [a["x1"], a["y1"], a["x2"], a["y2"]]}, size=crop_size)
                    crop = draw_target_box(crop)
                    queue.put((crop, a, im))
                    stat_counts["crops"] += 1
                    img_all_prefiltered = False

                if img_all_prefiltered:
                    fully_processed_ids.append(im["id"])
        finally:
            queue.put(None)  # sentinel：无论正常结束还是异常都通知消费者

    # 启动生产者线程
    worker = threading.Thread(target=_crop_worker, daemon=True)
    worker.start()

    # ── 消费者：从队列取 crop，分批 Qwen 审核 ──
    batch_items = []
    producer_alive = True

    while producer_alive or not queue.empty() or batch_items:
        if cancel_evt and cancel_evt.is_set():
            break

        try:
            item = queue.get(timeout=0.2)
            if item is None:  # 生产者线程已完成
                producer_alive = False
                worker.join()
                # 标记全部预过滤完成的图片（这些图片无需 Qwen 审核）
                for iid in fully_processed_ids:
                    with get_conn() as c:
                        c.execute("UPDATE images SET review_status=2 WHERE id=?", (iid,))
                continue
            batch_items.append(item)
        except Empty:
            pass

        # 判断是否提交当前 batch
        should_process = (
            len(batch_items) >= batch_size
            or (not producer_alive and queue.empty() and batch_items)
        )
        if not should_process:
            continue

        # ── 批量 Qwen 审核 ──
        batch_passed = 0; batch_rejected = 0; batch_pending = 0; batch_err = 0
        batch_inputs = []
        batch_anns = []

        for crop, a, im in batch_items:
            with get_conn() as c:
                c.execute("UPDATE images SET review_status=1 WHERE id=?", (im["id"],))
            bd = {"class_name": a["class_name"], "bbox": [a["x1"], a["y1"], a["x2"], a["y2"]]}
            batch_inputs.append((crop, [bd]))
            batch_anns.append((crop, a, im))

        try:
            all_reviewed = qwen_review_batch(batch_inputs, user_prompt=review_prompt)
        except Exception as e:
            logger.error(f"Qwen 批审核失败: {e}")
            for _, a, im in batch_anns:
                with get_conn() as c:
                    c.execute("UPDATE images SET review_status=3 WHERE id=?", (im["id"],))
            batch_items = []
            continue

        for (crop, a, im), reviewed in zip(batch_anns, all_reviewed):
            try:
                score = reviewed[0].get("judge_score") if reviewed else None
                if score is not None:
                    # 4 类离散分直接映射
                    if score >= SCORE_MAP.get("valid", 0.9):
                        new_status = STATUS_AUTO_PASSED; batch_passed += 1
                    elif score <= SCORE_MAP.get("reject", 0.0):
                        new_status = STATUS_AUTO_REJECTED; batch_rejected += 1
                    else:
                        new_status = STATUS_PENDING_HUMAN; batch_pending += 1
                else:
                    new_status = STATUS_PENDING_HUMAN; batch_pending += 1
                # judge_detail 记录 Qwen 三问明细 (035): 通过/拒绝/待审全链路可审计
                jd = {"source": "qwen"}
                jd.update((reviewed[0].get("judge") or {}) if reviewed else {})
                update_annotation_status(a["id"], new_status, score, judge_detail=jd)
                # 保存困难样本（pending 的 crop，非阻塞）
                if new_status == STATUS_PENDING_HUMAN:
                    species = im["file_name"].split("/")[0] if "/" in im["file_name"] else ""
                    try:
                        # 用 q2 字段区分 partial(有部分特征) 和 unsure(无法判断)
                        q2 = reviewed[0].get("judge", {}).get("q2", "")
                        hard_label = "partial" if q2 == "partial" else "unsure"
                        save_hard_sample(crop, hard_label, im["id"], a["id"], species)
                    except Exception:
                        pass  # non-blocking
                with get_conn() as c:
                    c.execute("UPDATE images SET review_status=2 WHERE id=?", (im["id"],))
            except Exception as e:
                logger.error(f"审核结果保存失败 ann={a['id']}: {e}")
                with get_conn() as c:
                    c.execute("UPDATE images SET review_status=3 WHERE id=?", (im["id"],))
                batch_err += 1

        logger.info(f"pid={pid[:8]} 审核 batch passed={batch_passed} rejected={batch_rejected} pending={batch_pending} err={batch_err}")
        batch_items = []

    logger.info(f"pid={pid[:8]} 审核过滤: 几何={stat_counts['geo']} 置信通过={stat_counts['conf_pass']} 置信拒绝={stat_counts['conf_rej']} 需Qwen={stat_counts['crops']}")


# ── Pipeline orchestrator ───────────────────────────────────────────────

def _remaining_label_count(pid: str) -> int:
    """Return count of images still needing annotation."""
    with get_conn() as c:
        return c.execute(
            "SELECT COUNT(*) FROM images WHERE project_id=? AND label_status IN (0,3)",
            (pid,),
        ).fetchone()[0]


def _parse_overrides(project: dict) -> dict:
    """Parse project.prompt_overrides into a typed dict with defaults."""
    overrides = project.get("prompt_overrides") or {}
    if isinstance(overrides, str):
        overrides = json.loads(overrides)
    if not isinstance(overrides, dict):
        overrides = {}
    return {
        "target": overrides.get("target", "").strip(),
        "la_prompt": overrides.get("la_prompt", "").strip(),
        "review_prompt": overrides.get("review_prompt", "").strip(),
        "batch_size": min(int(overrides.get("batch_size", 4)), 16),
        "chunk_size": int(overrides.get("chunk_size", 5000)),
        "review_bs": max(1, min(6, int(overrides.get("review_batch_size", 2)))),
        "pass_th": float(overrides.get("pass_threshold", 0.7)),
        "reject_th": float(overrides.get("reject_threshold", 0.4)),
        "crop_size": max(224, min(640, int(overrides.get("crop_size", 448)))),
        "conf_pass": float(overrides.get("conf_pass", 0.97)),
        "conf_reject": float(overrides.get("conf_reject", 0.5)),
    }


def _run_pipeline(pid: str, labels: list[str], target: str = "",
                  batch_size: int = 4, chunk_size: int = 5000,
                  review_bs: int = 2, pass_th: float = 0.7,
                  reject_th: float = 0.4,
                  cancel_evt: threading.Event = None,
                  mode: str = "auto",
                  la_prompt: str = "", review_prompt: str = "",
                  crop_size: int = 448, conf_pass: float = 0.97, conf_reject: float = 0.5):
    """Full annotate→review cycle.

    mode: "auto" (GPU ≥16GB→concurrent), "concurrent", "serial"
    """
    gpu_gb = get_gpu_memory_gb()
    concurrent = mode == "concurrent" or (mode == "auto" and gpu_gb >= 16.0)
    logger.info(f"管道启动 pid={pid[:8]} mode={mode} concurrent={concurrent} gpu_free={gpu_gb:.1f}GB")
    if concurrent:
        _run_pipeline_concurrent(pid, labels, target, batch_size, chunk_size,
                                 review_bs, pass_th, reject_th, cancel_evt,
                                 la_prompt, review_prompt, crop_size, conf_pass, conf_reject)
    else:
        _run_pipeline_serial(pid, labels, target, batch_size, chunk_size,
                             review_bs, pass_th, reject_th, cancel_evt,
                             la_prompt, review_prompt, crop_size, conf_pass, conf_reject)
    logger.info(f"管道结束 pid={pid[:8]}")


def _run_pipeline_serial(pid, labels, target, batch_size, chunk_size,
                         review_bs, pass_th, reject_th, cancel_evt,
                         la_prompt="", review_prompt="", crop_size=448,
                         conf_pass=0.97, conf_reject=0.5):
    """Original serial pipeline: annotate chunk → review all → repeat."""
    cycle = 0
    while True:
        if cancel_evt and cancel_evt.is_set():
            break
        cycle += 1
        update_project_status(pid, PROJ_LABELING)
        try:
            _run_annotation(pid, labels, target, batch_size, chunk_size, cancel_evt, la_prompt)
            remaining = _remaining_label_count(pid)
            logger.info(f"串行管道 第{cycle}轮标注完成 pid={pid[:8]} 剩余待标={remaining}")
        except RuntimeError as e:
            if "标注熔断" in str(e):
                logger.error(f"{e}")
                break  # 042: 熔断触发, 终止串行管道 (不再无意义循环)
            logger.exception("标注阶段异常")
        except Exception:
            logger.exception("标注阶段异常")
        finally:
            unload_la()
        if cancel_evt and cancel_evt.is_set():
            break
        update_project_status(pid, PROJ_REVIEWING)
        try:
            _run_review(pid, review_bs, pass_th, reject_th, cancel_evt,
                        review_prompt, crop_size, conf_pass, conf_reject)
        except Exception:
            logger.exception("审核阶段异常")
        finally:
            unload_qwen()
        if cancel_evt and cancel_evt.is_set():
            break
        remaining = _remaining_label_count(pid)
        with _task_lock:
            importing = pid in _importing
        if remaining == 0 and not importing:
            update_project_status(pid, PROJ_COMPLETED)
            logger.info(f"管道全部完成 pid={pid[:8]} 共{cycle}轮")
            break


def _run_pipeline_concurrent(pid, labels, target, batch_size, chunk_size,
                             review_bs, pass_th, reject_th, cancel_evt,
                             la_prompt="", review_prompt="", crop_size=448,
                             conf_pass=0.97, conf_reject=0.5):
    """Concurrent pipeline: annotation and review run simultaneously on GPU ≥ 16 GB."""
    annotate_done = threading.Event()
    worker_error = []  # shared error capture

    def annotate_worker():
        update_project_status(pid, PROJ_LABELING)
        try:
            while not (cancel_evt and cancel_evt.is_set()):
                _run_annotation(pid, labels, target, batch_size, chunk_size, cancel_evt, la_prompt)
                remaining = _remaining_label_count(pid)
                with _task_lock:
                    importing = pid in _importing
                if remaining == 0 and not importing:
                    break
        except Exception:
            import traceback
            worker_error.append(traceback.format_exc())
        finally:
            unload_la()
        annotate_done.set()

    def review_worker():
        try:
            while not (cancel_evt and cancel_evt.is_set()):
                _run_review(pid, review_bs, pass_th, reject_th, cancel_evt,
                            review_prompt, crop_size, conf_pass, conf_reject)
                with get_conn() as conn:
                    pending = conn.execute(
                        "SELECT COUNT(*) FROM images WHERE project_id=? AND label_status=2 AND review_status IN (0,3)",
                        (pid,),
                    ).fetchone()[0]
                if pending == 0:
                    if annotate_done.is_set():
                        break
                    cancel_evt.wait(timeout=5) if cancel_evt else __import__('time').sleep(5)
        except Exception:
            import traceback
            worker_error.append(traceback.format_exc())
        finally:
            unload_qwen()

    t1 = threading.Thread(target=annotate_worker, daemon=True)
    t2 = threading.Thread(target=review_worker, daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    if worker_error:
        raise RuntimeError("Pipeline worker failed:\n" + "\n".join(worker_error))

    if cancel_evt and cancel_evt.is_set():
        return
    remaining = _remaining_label_count(pid)
    with _task_lock:
        importing = pid in _importing
    if remaining == 0 and not importing:
        update_project_status(pid, PROJ_COMPLETED)


def _start_pipeline_thread(pid: str, mode: str = "auto"):
    """Start a pipeline thread for pid. No-op if already running or project missing.
    mode: "auto" (GPU check), "concurrent", "serial"
    """
    project = get_project(pid)
    if not project:
        return

    with _task_lock:
        if pid in _running_tasks:
            return
        _running_tasks.add(pid)

    cfg = _parse_overrides(project)

    cancel_evt = threading.Event()
    with _task_lock:
        _cancel_events[pid] = cancel_evt

    def task():
        try:
            _run_pipeline(pid, project["classes"], cfg["target"], cfg["batch_size"],
                         cfg["chunk_size"], cfg["review_bs"], cfg["pass_th"],
                         cfg["reject_th"], cancel_evt, mode,
                         cfg["la_prompt"], cfg["review_prompt"],
                         cfg["crop_size"], cfg["conf_pass"], cfg["conf_reject"])
        except Exception:
            import traceback
            logger.exception("异常")
            update_project_status(pid, PROJ_FAILED)
        finally:
            with _task_lock:
                _running_tasks.discard(pid)
                _cancel_events.pop(pid, None)
            _consec_fails.pop(pid, None)  # 042: 计数器生命周期随任务

    threading.Thread(target=task, daemon=True).start()


@app.post("/api/projects/{pid}/pipeline")
async def api_run_pipeline(pid: str, mode: str = Query("auto")):
    """Start the full annotate→review pipeline. mode: auto|concurrent|serial"""
    project = get_project(pid)
    if not project:
        raise HTTPException(404)
    with _task_lock:
        if pid in _running_tasks:
            raise HTTPException(409, "Task already running for this project")
    _start_pipeline_thread(pid, mode)
    return {"status": "started"}


# ── Startup ──────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    init_db()
    # 040-L2: 日志保留清理 — 分钟级日志文件增长极快 (实测 3000+ 文件/151MB),
    # 启动时删除 7 天前的旧日志
    try:
        import time as _time
        cutoff = _time.time() - 7 * 86400
        removed = 0
        for lf in LOG_DIR.glob("vlm_*.log"):
            try:
                if lf.stat().st_mtime < cutoff:
                    lf.unlink()
                    removed += 1
            except OSError:
                pass
        if removed:
            logger.info(f"日志清理: 删除 {removed} 个过期文件 (>7天)")
    except Exception:
        pass
    # Reset images stuck mid-processing from a previous crash — but don't auto-start pipeline
    with get_conn() as c:
        stuck_label = c.execute("UPDATE images SET label_status=0 WHERE label_status=1").rowcount
        stuck_review = c.execute("UPDATE images SET review_status=0 WHERE review_status=1").rowcount
    logger.info(f"服务启动完成, 重置黏连图片: label={stuck_label} review={stuck_review}")


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
