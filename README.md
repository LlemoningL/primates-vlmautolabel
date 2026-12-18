# VlmAutoLabel

**VLM-based automatic labeling + semantic review for wildlife (primate) face images — single GPU, single user, full web UI.**

VlmAutoLabel turns a folder of raw field photos into a reviewable, COCO-format
face-detection dataset with almost no manual work:

```
raw photos (subfolder = species label)
   │
   ▼
┌─────────────┐    ┌──────────────────┐    ┌───────────────────┐
│ LA-3B detect │ →  │ geo + confidence │ →  │ Qwen3-VL-4B crop  │
│  (boxes)     │    │ pre-filters      │    │ semantic review   │
└─────────────┘    └──────────────────┘    └─────────┬─────────┘
                                                     │
                    valid → auto-pass                 │
                    reject → auto-reject              │
                    partial / unsure → human queue ───┘
                                                     ▼
                                    drag-to-fix / pass / reject
                                                     ▼
                              COCO export (only approved boxes)
```

* **Detection:** [nvidia/LocateAnything-3B](https://huggingface.co/nvidia/LocateAnything-3B)
  (LA-3B) proposes face/head boxes per image (NMS dedup, extreme-box filter,
  80-box cap). The detection instruction is a fixed template (default
  `Detect the …`, or the LA-3B official template, or custom — editable) with
  the target term entered separately; the final prompt is previewed live.
* **Pre-filters (zero GPU cost):** geometric rules (aspect ratio, edge-touching,
  degenerate boxes). A confidence gate (`≥0.97` auto-pass / `≤0.5` auto-reject)
  is implemented, but the current LA-3B release emits no per-box confidence —
  the UI marks those thresholds inactive in that case and every box goes
  through the semantic reviewer.
* **Semantic review (the core):** every remaining candidate box is cropped
  (448 px, +20 % expansion, red target border) and judged by
  [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct)
  with a structured rubric (default: three questions — primate head?
  individual-ID features? training quality?) mapped to `valid / unsure /
  reject`; the review prompt is fully customizable per project. The judge is
  asked about *annotation quality only*, deliberately **not** species identity,
  so species priors cannot bias the review. Every verdict is stored
  (`judge_detail`: which rule fired, which answers came back) — fully auditable.
* **Minimal human touch:** only `partial` / `unsure` samples enter the human
  queue (a few percent in our deployments). Reviewers drag boxes to fix
  coordinates or pass/reject; every box keeps an 8-state provenance record
  (auto-labeled → auto-passed / auto-rejected / pending-human →
  human-passed / human-rejected / human-modified), so data quality is fully
  auditable and ablatable.
* **COCO export:** only approved boxes, normalized → pixel coordinates, ready
  for downstream training.

In the accompanying study, the pipeline processed 266k raw images (488
species) in ~19 h of active GPU time (~3.8 images/s): 332k candidate boxes →
~22.7% rejected by filters/review → 233k approved boxes, of which 99.95 %
were approved automatically. A controlled ablation (train with vs. without
the review stage) showed the review gate materially improves downstream
individual-recognition accuracy — the review stage is not optional plumbing,
it is a data-quality gate.

## 简介

VlmAutoLabel 是一个单 GPU、单用户的 Web 化 VLM 自动标注 + 语义审核系统，
面向野生动物（灵长类）面部图像：文件夹分类导入（子文件夹名 = 标签）→
LA-3B 自动检测（指令模板可选：默认 / 官方 / 自定义，检测目标单独输入，
最终提示词实时预览）→ 几何过滤（置信度预过滤已实现；当前 LA-3B 版本不输出
框置信度时界面会自动提示其未生效）→ Qwen3-VL-4B 逐框裁剪语义审核
（默认三问判定：是头部？有个体识别信息？训练质量可用？映射为
通过 / 待审 / 拒绝，审核提示词可按项目定制，判定明细逐框入库）→ 少量
不确定样本进入人工队列（拖拽修正/通过/拒绝；队列提供自动拒绝/自动通过
筛选，可审计模型判定并救回误拒）→ 仅导出审核通过的 COCO 标注。
每个标注框带 8 态来源状态机，全流程可审计、可消融。
中英双语界面，深色/浅色主题。

## Requirements

| Item | Minimum | Notes |
|------|---------|-------|
| GPU | 1 × NVIDIA, 16 GB | ≥16 GB runs detection and review concurrently |
| CUDA / PyTorch | CUDA 12.x / torch ≥ 2.6 | bf16 inference |
| Python | 3.10–3.12 | |
| Disk | ~20 GB | LA-3B (~6 GB) + Qwen3-VL-4B (~9 GB) + data |

Both models run **locally** — no cloud APIs, no keys.

## Installation

**One-click (recommended)** — auto-detects GPU, creates `.venv`, installs
everything and runs the test suite:

```bash
bash scripts/setup_env.sh          # auto: CUDA torch if NVIDIA GPU, else CPU
bash scripts/setup_env.sh --cpu    # force CPU-only torch
```

**Manual:**

```bash
git clone https://github.com/primatid/vlm-autolabel.git && cd vlm-autolabel
python3 -m venv venv && source venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu  # or CUDA build
pip install -r requirements.txt
# optional: pip install flash-attn  (source build; speeds up LA-3B vision encoding)
```

### Download the models

```bash
pip install -U "huggingface_hub[cli]"
hf download nvidia/LocateAnything-3B
hf download Qwen/Qwen3-VL-4B-Instruct
```

Point the app at the downloaded directories (full directories — the LA-3B
directory contains its own inference-engine code):

```bash
export LA_MODEL_PATH=$HOME/models/LocateAnything-3B
export QWEN_MODEL_PATH=$HOME/models/Qwen3-VL-4B-Instruct
```

(Alternatively set both paths at runtime: Web UI → project → *Model settings*.)

## Quick start

```bash
./run.sh                # creates venv if needed, serves http://127.0.0.1:8000
```

1. Open http://127.0.0.1:8000 → **New project** → pick a root folder whose
   **subfolders are species names** (e.g. `root/Semnopithecus_hestor/001.jpg`).
2. Start the **pipeline** (auto mode: serial on small GPUs, concurrent on
   ≥16 GB). Watch the dual progress bars (label + review).
3. Open the **review queue** — it lists images needing human attention
   (lowest judge scores first, folder filter, and five status filters:
   pending / reviewed / all / **auto-rejected** / **auto-passed** — the latter
   two let you audit the model's own decisions and rescue false rejects).
   Rejected boxes show *why* they were rejected (geometric rule or reviewer
   answers).
4. Fix / pass / reject boxes, then **export COCO** from the project page.

### Try it without your own photos

```bash
python3 scripts/make_sample_data.py --out data/sample
```

generates ~60 synthetic "face" images in two species subfolders — enough to
drive the import → (manual or model) annotation → review → export flow on
CPU only (the synthetic images will produce junk detections; the point is the
UI/IO round-trip).

## Repository layout

```
app.py               FastAPI app: routing, pipeline orchestration, import
database.py          SQLite schema + CRUD + status machine
inference.py         LA-3B detection + Qwen3-VL crop review (lazy GPU load)
bbox_utils.py        box format conversion, NMS, geometric filter
tools/dedup.py       standalone MD5 + dHash dedup CLI
static/  templates/  frontend (vanilla JS, i18n, themes) — no build step
docs/architecture.md architecture, state machine, API reference
docs/user_guide.md   feature list + API details + status codes
docs/changelog/      full change history + code map
scripts/             one-click env setup + sample-data generator
tests/               unit + API smoke tests (no GPU required)
```

## Tests & CI

```bash
pip install pytest httpx
pytest tests/ -q
```

GitHub Actions runs the same suite plus a secret/machine-path scan on every
PR (see `.github/workflows/ci.yml`).

## License

**CC BY-NC 4.0** — free for academic and non-commercial research; commercial
use requires separate permission (see [LICENSE](LICENSE)).
The two VLMs are under their own licenses (NVIDIA license for LA-3B,
Apache-2.0 for Qwen3-VL) — see [ATTRIBUTION.md](ATTRIBUTION.md).
Do not redistribute the models with this repository.

## Citation

If you use VlmAutoLabel in your research, please cite the accompanying paper
(in preparation):

```
<PLACEHOLDER — paper citation to be filled at publication>
```

## Acknowledgements

Developed for the [PrimateID](https://github.com/primatid/primatid) individual-recognition workflow. Built on
[LocateAnything](https://github.com/NVlabs/Eagle) (NVIDIA) and
[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) (Alibaba).
