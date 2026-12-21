# VlmAutoLabel User Guide

**English** | [中文](user_guide.md)

Overview and installation: see [README](../README.md); change history: [changelog](changelog/INDEX.md).

---

## 1. Project Management

### Creating a project

1. Project list page → **New project**.
2. Pick a root folder: **subfolder names are the class labels** (e.g. `root/species_a/001.jpg`); classes are detected automatically.
3. Import runs in the background; annotation can start during import.
4. Folder selection: native system dialog (zenity) or the in-page directory browser.

### Project page

- **Stat cards**: total / unlabeled / labeled / reviewed / passed boxes / rejected boxes / passed images / rejected images.
- **Folder cards**: cover image, annotation progress, passed/rejected/pending counts; search, sort (pending count / name / progress), pagination.
- **Parameter editing** (⚙ Edit): basic parameters and prompts, two tabs — see §3.
- **Model paths**: set detection/review model directories at the top of the project page (effective at runtime, no restart).
- **Delete project**: cascades over images and annotation records; export artifacts are cleaned up.

## 2. Pipeline (labeling + review)

- **Starting**: the main button dropdown on the project page — pipeline mode (auto / serial / concurrent), label-only, review-only.
  `auto`: detection and review run concurrently on GPUs with ≥16 GB, otherwise serially; `serial`: label a batch fully before reviewing; `concurrent`: both stages at once.
- **Progress panel**: dual progress bars (label / review), stage indicator, rate and ETA.
- **Cancel**: tasks exit at batch boundaries; untouched images stay pending and resume on the next run (failed images can be retried via reset).
- **Parameters**: label batch size (≤16), review batch size (1-6), chunk_size (images per round, 0 = unlimited), crop size (224/448/640).
- **Circuit breaker**: a round aborts after 5 consecutive failed batches; any successful batch resets the counter.
- **Logs**: `data/log/vlm_YYYYMMDD_HHMM.log` (minute-level rotation; files older than 7 days are cleaned at startup).
- **Concurrency**: one task per project at a time; the import thread is independent; page refreshes never interrupt background tasks.

## 3. Prompts & Model Settings

### Detection instruction (LA-3B, English)

Three instruction templates, with the detection target entered separately; the final prompt = template + target, previewed live.

| Template | Content |
|------|------|
| Default | `Detect the` |
| LA-3B official | `Locate all the instances that matches the following description:` |
| Custom | editable after selection |

Example (target `head`): final prompt `Detect the head.`
LA-3B detection instructions are in English.

### Review prompt (Qwen3-VL, Chinese recommended)

The review prompt is customizable per project; an empty string restores the default template. **Chinese is recommended** (the default template is Chinese). The default prompt is printed by `python -c "import inference; print(inference.DEFAULT_REVIEW_PROMPT)"`; its English reference translation:

```
Judge the cropped image (the red box marks the target). Answer 3 questions:

1. Primate head? (yes/no/unsure)
   yes = a clearly visible monkey/ape/lemur head
   no = human, dog, cat, back of head, torso, empty background
   unsure = genuinely cannot judge

2. Individual-ID information? (yes/partial/no)
   yes = at least one eye, nose, or distinctive facial coat/pattern visible
   partial = only one eye visible, or face partly occluded but ID features present
   no = back of head, too far, fully occluded

3. Training quality? (yes/no)
   yes = usable for training; slight blur, occlusion, motion blur tolerated
   no = extremely blurry, heavy noise, too dark, unusable

Examples:
- side face + one eye + nose + shoulder -> q1:yes, q2:yes, q3:yes
- frontal face half hidden by leaves, one eye visible -> q1:yes, q2:partial, q3:yes
- clear back of head, no face -> q1:no, q2:no, q3:yes
- blurry brown patch, no features -> q1:unsure, q2:no, q3:no

Return JSON for the single box (id=0):
[{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]
```

The string actually sent to the model is the Chinese original (see the Chinese guide for the verbatim text).

### Model paths

`LA_MODEL_PATH` / `QWEN_MODEL_PATH` environment variables, or set at runtime on the project page (full directories — the LA-3B directory carries its own inference-engine code).

## 4. Review Queue

- **Status filters** (with counts): pending / reviewed / all / **auto-rejected** / **auto-passed**. The latter two audit the model's own decisions: browse model-rejected or model-passed images and override by hand (rescue false rejects).
- **Folder filter** and **search**; sort: lowest score first / pending count / filename.
- Click a card to open the workbench; navigation follows the current filter context.

## 5. Review Workbench

- **Canvas**: box color = status (green = passed-type, red = rejected-type, orange = pending-human, purple = human-modified); box labels show status and verdict reason (geometric rule hit, or reviewer answers).
- **Actions**: pass / reject / delete a box; drag box handles to fix coordinates; **add box** (draw rectangle + pick class); stage multiple edits and save once (Save / Discard).
- **Shortcuts**: `A` pass, `D` reject, `S` mark unsure, `R` reset to pending, `←`/`→` navigate, `Enter` save.
- **Resume**: the last browsing position is remembered; reopening the page offers to continue.
- **Verdict records**: per-box verdict source and detail (geometric rule hit / reviewer answers) are stored with the status and remain auditable; after a human override the automatic reason is no longer shown, but the record is kept.

## 6. Export

- **COCO export** on the project page: zip containing `annotations.json`.
- Only approved boxes are exported (auto-passed / human-passed / human-modified); normalized coordinates × image size = pixel coordinates.
- Images without approved boxes are not included.

## 7. Interface

- Chinese/English switching (instant); dark / light themes (persisted).
- Frontend is vanilla JS + Jinja2 templates; no build step.

## 8. API Reference

### Project management

| Endpoint | Description |
|------|------|
| `POST /api/projects` | create project (name / data_path / target), background import |
| `POST /api/projects/{pid}/delete` | cascading delete |
| `POST /api/projects/{pid}/prompt` | update project parameters (target / batch_size / review_batch_size / chunk_size / crop_size / la_prompt / review_prompt) |
| `GET /api/model-paths` / `POST` | read / write model paths |
| `GET /api/projects/{pid}/status` | stats and run status (for polling) |
| `GET /api/projects/{pid}/running` | running / importing flags |
| `GET /api/projects/{pid}/export` | COCO zip export |

### Task control

| Endpoint | Description |
|------|------|
| `POST /api/projects/{pid}/annotate` | label-only stage |
| `POST /api/projects/{pid}/review` | review-only stage |
| `POST /api/projects/{pid}/pipeline?mode=auto\|serial\|concurrent` | full pipeline |
| `POST /api/projects/{pid}/cancel` | cancel (exits at batch boundary) |
| `POST /api/projects/{pid}/reset-label` / `reset-review` | retry failed images |
| `POST /api/projects/{pid}/scan` | rescan for new images |

### Annotation actions

| Endpoint | Description |
|------|------|
| `POST /api/annotations/{aid}/pass` / `reject` | human pass / reject (human decisions are never overwritten by auto results) |
| `POST /api/annotations/{aid}/modify` | modify coordinates (normalized x1,y1,x2,y2) |
| `POST /api/annotations/{aid}/delete` | delete box |
| `POST /api/annotations/{image_id}/create` | add box manually |
| `POST /api/annotations/{aid}/set-status` | set status (0-7) |
| `POST /api/annotations/batch-save` | batch save (pass/reject/delete/modify) |

### Browsing & queue

| Endpoint | Description |
|------|------|
| `GET /project/{pid}/review-queue?folder=&sort=&status=` | review queue page (status: pending/reviewed/all/auto_rejected/auto_passed) |
| `GET /api/folder-images/{pid}?folder=&offset=&limit=` | folder image pagination |
| `GET /api/folder-covers/{pid}` | first image id per folder |
| `GET /api/images/{image_id}/file?max_size=` | image serving (resized when max_size>0) |
| `GET /api/pick-folder?starting=` / `GET /api/browse?path=` | folder picker / directory browse |

## 9. Status Codes

### images

| Field | Value → meaning |
|------|-----------|
| label_status | 0 pending / 1 labeling / 2 done / 3 failed |
| review_status | 0 pending / 1 reviewing / 2 done / 3 failed |

### annotations.status

| Value | Meaning | Source |
|----|------|------|
| 0 | pending | — |
| 1 | labeled, awaiting review | LA-3B |
| 2 | auto-passed | review verdict |
| 3 | auto-rejected | geometric rule / review verdict |
| 4 | pending human | reviewer unsure |
| 5 | human-passed | human |
| 6 | human-rejected | human |
| 7 | human-modified | human drag |

`annotations.judge_detail` (JSON) stores the verdict detail: geometric rule hit or reviewer answers.

### project.status

| Value | Meaning |
|----|------|
| 0 | created |
| 1 | labeling |
| 2 | reviewing |
| 3 | done |
| 4 | failed |

## 10. Startup

```bash
./run.sh                          # creates venv if needed and starts
# or
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Model paths come from `LA_MODEL_PATH` / `QWEN_MODEL_PATH` or the web UI (see README).