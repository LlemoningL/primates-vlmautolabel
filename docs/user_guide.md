# VlmAutoLabel 用户指南 / User Guide

界面总览与安装见 [README](../README.md)；变更历史见 [changelog](changelog/INDEX.md)。
Overview and installation: see [README](../README.md); change history: [changelog](changelog/INDEX.md).

---

## 1. 项目管理 / Project Management

### 创建项目 / Creating a project

1. 项目列表页 → **新建项目**。
2. 选择根文件夹：**子文件夹名即类别标签**（如 `root/species_a/001.jpg`），类别自动检测。
3. 创建后后台批量导入，导入期间即可启动标注。
4. 文件夹选择：原生系统对话框（zenity）或页内目录浏览器。

> 1. Project list page → **New project**.
> 2. Pick a root folder: **subfolder names are the class labels** (e.g. `root/species_a/001.jpg`); classes are detected automatically.
> 3. Import runs in the background; annotation can start during import.
> 4. Folder selection: native system dialog (zenity) or the in-page directory browser.

### 项目页 / Project page

- **统计卡片**：总计 / 未标注 / 已标注 / 已审核 / 通过框 / 拒绝框 / 通过图 / 拒绝图。
- **文件夹卡片**：封面图、标注进度、通过/拒绝/待审计数；支持搜索、排序（待审数/名称/进度）、分页跳转。
- **参数编辑**（⚙ 编辑）：基础参数与提示词两页，见 §3。
- **模型路径**：项目页顶部设置标注/审核模型目录（运行时生效，无需重启）。
- **删除项目**：级联删除图片与标注记录，导出产物一并清理。

> - **Stat cards**: total / unlabeled / labeled / reviewed / passed boxes / rejected boxes / passed images / rejected images.
> - **Folder cards**: cover image, annotation progress, passed/rejected/pending counts; search, sort (pending count / name / progress), pagination.
> - **Parameter editing** (⚙ Edit): basic parameters and prompts, two tabs — see §3.
> - **Model paths**: set detection/review model directories at the top of the project page (effective at runtime, no restart).
> - **Delete project**: cascades over images and annotation records; export artifacts are cleaned up.

## 2. 管道（标注 + 审核）/ Pipeline (labeling + review)

- **启动方式**：项目页主按钮下拉 —— 管道模式（auto / serial / concurrent）、仅标注、仅审核。
  `auto`：GPU 显存 ≥16 GB 时标注与审核并发，否则串行；`serial`：先标完一批再审；`concurrent`：两阶段同时运行。
- **进度面板**：标注/审核双进度条、阶段指示、速率与 ETA。
- **取消**：任务在批次边界退出；未处理图片保持待标状态，下次启动自动续传（失败图可经 reset 重试）。
- **参数**：标注批大小（≤16）、审核批大小（1-6）、切片大小 chunk_size（单轮处理量，0=不限）、裁剪尺寸（224/448/640）。
- **熔断**：连续 5 批检测/写入失败时本轮自动中止；任一批成功即恢复计数。
- **日志**：`data/log/vlm_YYYYMMDD_HHMM.log`（分钟级切分，启动时清理 7 天前文件）。
- **并发行为**：同一项目同时只运行一个任务；导入线程独立；页面刷新不中断后台任务。

> - **Starting**: the main button dropdown on the project page — pipeline mode (auto / serial / concurrent), label-only, review-only.
>   `auto`: detection and review run concurrently on GPUs with ≥16 GB, otherwise serially; `serial`: label a batch fully before reviewing; `concurrent`: both stages at once.
> - **Progress panel**: dual progress bars (label / review), stage indicator, rate and ETA.
> - **Cancel**: tasks exit at batch boundaries; untouched images stay pending and resume on the next run (failed images can be retried via reset).
> - **Parameters**: label batch size (≤16), review batch size (1-6), chunk_size (images per round, 0 = unlimited), crop size (224/448/640).
> - **Circuit breaker**: a round aborts after 5 consecutive failed batches; any successful batch resets the counter.
> - **Logs**: `data/log/vlm_YYYYMMDD_HHMM.log` (minute-level rotation; files older than 7 days are cleaned at startup).
> - **Concurrency**: one task per project at a time; the import thread is independent; page refreshes never interrupt background tasks.

## 3. 提示词与模型设置 / Prompts & Model Settings

### 检测指令（LA-3B，英文）/ Detection instruction (LA-3B, English)

指令模板三选一，检测目标单独输入；最终提示词 = 指令模板 + 目标，界面实时预览。

| 模板 | 内容 |
|------|------|
| 默认指令 / Default | `Detect the` |
| LA-3B 官方 / LA-3B official | `Locate all the instances that matches the following description:` |
| 自定义 / Custom | 选定后仍可编辑 / editable after selection |

示例（目标 `head`）：最终提示词 `Detect the head.`
LA-3B 的检测指令使用英文。

> Three instruction templates, with the detection target entered separately; final prompt = template + target, previewed live.
> Example (target `head`): final prompt `Detect the head.`
> LA-3B detection instructions are in English.

### 审核提示词（Qwen3-VL，建议中文）/ Review prompt (Qwen3-VL, Chinese recommended)

审核提示词按项目可定制；空串恢复默认模板。**建议使用中文**（默认模板即中文）。默认提示词全文：

```
判断裁剪后的图片（红框内为目标）。回答 3 个问题：

1. 灵长类头部？(yes/no/unsure)
   'yes' = 清晰可见的猴子/猿/狐猴头部
   'no' = 人体、狗、猫、后脑勺、躯干、空背景
   'unsure' = 确实无法判断

2. 个体识别信息？(yes/partial/no)
   'yes' = 至少一只眼睛、鼻子、或独特面部毛色/花纹可见
   'partial' = 只有一只眼可见、或脸部部分遮挡但有识别特征
   'no' = 后脑勺、太远、完全被遮挡

3. 训练质量？(yes/no)
   'yes' = 可用于训练，允许轻微模糊、遮挡、运动模糊
   'no' = 极模糊、严重噪点、过暗、完全不可用

示例：
- 侧脸+一只眼+鼻子+肩膀 → q1:yes, q2:yes, q3:yes
- 正脸半藏在叶后，一只眼可见 → q1:yes, q2:partial, q3:yes
- 清晰后脑勺，无面部 → q1:no, q2:no, q3:yes
- 模糊棕色斑块，无特征 → q1:unsure, q2:no, q3:no

只返回单个框(id=0)的 JSON：
[{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]
```

英文对照（仅供理解，实际下发为中文原文）：

> Judge the cropped image (the red box marks the target). Answer 3 questions:
> 1. Primate head? (yes/no/unsure) — yes = a clearly visible monkey/ape/lemur head; no = human, dog, cat, back of head, torso, empty background; unsure = genuinely cannot judge.
> 2. Individual-ID information? (yes/partial/no) — yes = at least one eye, nose, or distinctive facial coat/pattern visible; partial = only one eye visible, or face partly occluded but ID features present; no = back of head, too far, fully occluded.
> 3. Training quality? (yes/no) — yes = usable for training; slight blur, occlusion, motion blur tolerated; no = extremely blurry, heavy noise, too dark, unusable.
> Examples: side face + one eye + nose + shoulder → q1:yes, q2:yes, q3:yes; frontal face half hidden by leaves, one eye visible → q1:yes, q2:partial, q3:yes; clear back of head, no face → q1:no, q2:no, q3:yes; blurry brown patch, no features → q1:unsure, q2:no, q3:no.
> Return JSON for the single box (id=0): [{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]

### 模型路径 / Model paths

`LA_MODEL_PATH` / `QWEN_MODEL_PATH` 环境变量，或项目页运行时设置（目录需完整 —— LA-3B 目录自带推理引擎代码）。

> `LA_MODEL_PATH` / `QWEN_MODEL_PATH` environment variables, or set at runtime on the project page (full directories — the LA-3B directory carries its own inference-engine code).

## 4. 审核队列 / Review Queue

- **状态筛选**（含数量角标）：待审核 / 已审核 / 全部 / **自动拒绝** / **自动通过**。后两者用于审计模型自身判定：可浏览被模型拒绝/通过的图并人工改判（救回误拒）。
- **文件夹筛选**与**搜索**；排序：最低分优先 / 待审数 / 文件名。
- 点击卡片进入审核工作台；导航跟随当前筛选上下文。

> - **Status filters** (with counts): pending / reviewed / all / **auto-rejected** / **auto-passed**. The latter two audit the model's own decisions: browse model-rejected or model-passed images and override by hand (rescue false rejects).
> - **Folder filter** and **search**; sort: lowest score first / pending count / filename.
> - Click a card to open the workbench; navigation follows the current filter context.

## 5. 审核工作台 / Review Workbench

- **画布**：框颜色 = 状态（绿=通过类、红=拒绝类、橙=待人工、紫=人工修改）；框标签显示状态与判定原因（几何规则命中项，或审核三问回答）。
- **操作**：通过 / 拒绝 / 删除单框；拖拽框手柄修改坐标；**添加框**（画矩形 + 选类别）；多框修改暂存后一次性保存（Save / Discard）。
- **快捷键**：`A` 通过、`D` 拒绝、`S` 标记不确定、`R` 重置待审、`←`/`→` 导航、`Enter` 保存。
- **断点续审**：记忆上次浏览位置，重开页面提示继续。
- **判定明细**：每框的判定来源与明细（几何规则命中 / 审核三问回答）随状态入库，可审计；人工改判后自动原因不再显示，但明细保留。

> - **Canvas**: box color = status (green = passed-type, red = rejected-type, orange = pending-human, purple = human-modified); box labels show status and verdict reason (geometric rule hit, or reviewer answers).
> - **Actions**: pass / reject / delete a box; drag box handles to fix coordinates; **add box** (draw rectangle + pick class); stage multiple edits and save once (Save / Discard).
> - **Shortcuts**: `A` pass, `D` reject, `S` mark unsure, `R` reset to pending, `←`/`→` navigate, `Enter` save.
> - **Resume**: the last browsing position is remembered; reopening the page offers to continue.
> - **Verdict records**: per-box verdict source and detail (geometric rule hit / reviewer answers) are stored with the status and remain auditable; after a human override the automatic reason is no longer shown, but the record is kept.

## 6. 导出 / Export

- 项目页 **COCO 导出**：zip 内含 `annotations.json`。
- 仅导出审核通过状态（自动通过 / 人工通过 / 人工修改）的框；归一化坐标 × 图像尺寸 = 像素坐标。
- 无通过框的图片不进入导出文件。

> - **COCO export** on the project page: zip containing `annotations.json`.
> - Only approved boxes are exported (auto-passed / human-passed / human-modified); normalized coordinates × image size = pixel coordinates.
> - Images without approved boxes are not included.

## 7. 界面 / Interface

- 中英双语切换（界面即时切换）；深色 / 浅色主题（持久化记忆）。
- 前端为原生 JS + Jinja2 模板，无构建步骤。

> - Chinese/English switching (instant); dark / light themes (persisted).
> - Frontend is vanilla JS + Jinja2 templates; no build step.

## 8. API 参考 / API Reference

### 项目管理 / Project management

| 接口 / Endpoint | 说明 / Description |
|------|------|
| `POST /api/projects` | 创建项目（name / data_path / target），后台批量导入 / create project, background import |
| `POST /api/projects/{pid}/delete` | 级联删除 / cascading delete |
| `POST /api/projects/{pid}/prompt` | 更新项目参数（target / batch_size / review_batch_size / chunk_size / crop_size / la_prompt / review_prompt） / update project parameters |
| `GET /api/model-paths` / `POST` | 读 / 写模型路径 / read / write model paths |
| `GET /api/projects/{pid}/status` | 统计与运行状态（轮询用） / stats and run status (for polling) |
| `GET /api/projects/{pid}/running` | 是否运行中 / 导入中 / running / importing flags |
| `GET /api/projects/{pid}/export` | COCO zip 导出 / COCO zip export |

### 任务控制 / Task control

| 接口 / Endpoint | 说明 / Description |
|------|------|
| `POST /api/projects/{pid}/annotate` | 仅标注（单阶段） / label-only stage |
| `POST /api/projects/{pid}/review` | 仅审核（单阶段） / review-only stage |
| `POST /api/projects/{pid}/pipeline?mode=auto\|serial\|concurrent` | 全管道 / full pipeline |
| `POST /api/projects/{pid}/cancel` | 取消（批次边界退出） / cancel (exits at batch boundary) |
| `POST /api/projects/{pid}/reset-label` / `reset-review` | 重试失败图 / retry failed images |
| `POST /api/projects/{pid}/scan` | 重新扫描导入新图片 / rescan for new images |

### 标注操作 / Annotation actions

| 接口 / Endpoint | 说明 / Description |
|------|------|
| `POST /api/annotations/{aid}/pass` / `reject` | 人工通过 / 拒绝（自动结果不可覆盖人工判定） / human pass / reject (human decisions are never overwritten by auto results) |
| `POST /api/annotations/{aid}/modify` | 修改坐标（x1,y1,x2,y2 归一化） / modify coordinates (normalized) |
| `POST /api/annotations/{aid}/delete` | 删除框 / delete box |
| `POST /api/annotations/{image_id}/create` | 手动添加框 / add box manually |
| `POST /api/annotations/{aid}/set-status` | 设置状态（0-7） / set status (0-7) |
| `POST /api/annotations/batch-save` | 批量保存（pass/reject/delete/modify） / batch save |

### 浏览与队列 / Browsing & queue

| 接口 / Endpoint | 说明 / Description |
|------|------|
| `GET /project/{pid}/review-queue?folder=&sort=&status=` | 审核队列页（status：pending/reviewed/all/auto_rejected/auto_passed） / review queue page |
| `GET /api/folder-images/{pid}?folder=&offset=&limit=` | 文件夹图片分页 / folder image pagination |
| `GET /api/folder-covers/{pid}` | 各文件夹首图 ID / first image id per folder |
| `GET /api/images/{image_id}/file?max_size=` | 图片服务（max_size>0 时缩放） / image serving (resized when max_size>0) |
| `GET /api/pick-folder?starting=` / `GET /api/browse?path=` | 文件夹选择 / 目录浏览 / folder picker / directory browse |

## 9. 状态码 / Status Codes

### images

| 字段 / Field | 值 → 含义 / Value → meaning |
|------|-----------|
| label_status | 0 待标注 pending / 1 标注中 labeling / 2 已完成 done / 3 失败 failed |
| review_status | 0 待审核 pending / 1 审核中 reviewing / 2 已完成 done / 3 失败 failed |

### annotations.status

| 值 / Value | 含义 / Meaning | 来源 / Source |
|----|------|------|
| 0 | 待标注 / pending | — |
| 1 | 已标注（待审） / labeled, awaiting review | LA-3B |
| 2 | 自动通过 / auto-passed | 置信门或审核判定 / confidence gate or review |
| 3 | 自动拒绝 / auto-rejected | 几何规则 / 置信门 / 审核判定 / geometric rule / confidence gate / review |
| 4 | 待人工审核 / pending human | 审核不确定 / reviewer unsure |
| 5 | 人工通过 / human-passed | 人工 / human |
| 6 | 人工拒绝 / human-rejected | 人工 / human |
| 7 | 人工修改 / human-modified | 人工拖拽 / human drag |

`annotations.judge_detail`（JSON）记录判定明细：几何规则命中项或审核三问回答。
`annotations.judge_detail` (JSON) stores the verdict detail: geometric rule hit or reviewer answers.

### project.status

| 值 / Value | 含义 / Meaning |
|----|------|
| 0 | 已创建 / created |
| 1 | 标注中 / labeling |
| 2 | 审核中 / reviewing |
| 3 | 已完成 / done |
| 4 | 失败 / failed |

## 10. 启动 / Startup

```bash
./run.sh                          # 自动建 venv 并启动 / creates venv if needed and starts
# 或 / or
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
```

模型路径经 `LA_MODEL_PATH` / `QWEN_MODEL_PATH` 环境变量或界面设置（见 README）。
Model paths come from `LA_MODEL_PATH` / `QWEN_MODEL_PATH` or the web UI (see README).