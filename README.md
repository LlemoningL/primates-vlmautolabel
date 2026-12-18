# VlmAutoLabel

**Repository: [LlemoningL/primates-vlmautolabel](https://github.com/LlemoningL/primates-vlmautolabel)** · **English** | [中文文档](README.zh.md)

**VLM-based automatic labeling + semantic review for wildlife (primate) face images — single GPU, single user, full web UI.**

VlmAutoLabel turns a folder of raw field photos into a reviewable, COCO-format
face-detection dataset with almost no manual work:

```
raw photos (subfolder = species label)
   │
   ▼
┌─────────────    ┌──────────────────┐    ┌───────────────────┐
│ LA-3B detect │ →  │ geo + confidence │ →  │ Qwen3-VL-4B crop  │
│  (boxes)     │    │ pre-filters      │    │ semantic review   │
└─────────────    └──────────────────┘    └──────────────────┘
                                                     │
                    valid → auto-pass                 │
                    reject → auto-reject              │
                    partial / unsure → human queue ───┘
                                                     ▼
                                    drag-to-fix / pass / reject
                                                     ▼
                              COCO export (only approved boxes)
```

## Example run — real field photos

Ten field photos (5 × [Lemur catta](#), 5 × Rhinopithecus roxellana — the
showcase project "Showcase"; photos re-saved without EXIF metadata):

![Example input photos: 5 ring-tailed lemurs + 5 golden snub-nosed monkeys](docs/assets/showcase_input.jpg)

The pipeline ran on real GPU (LA-3B detection + Qwen3-VL-4B review): 9 head
boxes detected across 8 images, all auto-passed with full verdict records
(`q1=yes, q2=yes, q3=yes`), 0 false rejects in this set.

![Project dashboard with real run results](docs/assets/screenshots/project_en.png)

![Review queue — auto-passed filter showing real verdicts](docs/assets/screenshots/queue_en.png)

![Review workbench — real detection boxes with Qwen verdicts (two snub-nosed monkeys, two boxes)](docs/assets/screenshots/workbench_real_en.png)

![Prompt settings: instruction templates + live preview](docs/assets/screenshots/prompts_en.png)

![Audit-trail example (synthetic sample data): pending box with review reason and actions](docs/assets/screenshots/workbench_en.png)

## Features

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
  auditable and ablatable. The review queue also offers **auto-rejected /
  auto-passed** filters so you can audit the model's own decisions and rescue
  false rejects.
* **COCO export:** only approved boxes, normalized → pixel coordinates, ready
  for downstream training.

In the accompanying study, the pipeline processed 266k raw images (488
species) in ~19 h of active GPU time (~3.8 images/s): 332k candidate boxes →
~22.7% rejected by filters/review → 233k approved boxes, of which 99.95 %
were approved automatically. A controlled ablation (train with vs. without
the review stage) showed the review gate materially improves downstream
individual-recognition accuracy — the review stage is not optional plumbing,
it is a data-quality gate.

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
git clone https://github.com/LlemoningL/primates-vlmautolabel.git && cd primates-vlmautolabel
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
3. Open the **review queue** — five status filters (pending / reviewed / all /
   auto-rejected / auto-passed), folder filter, lowest judge score first.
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
docs/                architecture, user guide, changelog, screenshots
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

Developed for the [PrimateID] individual-recognition workflow. Built on
[LocateAnything](https://github.com/NVlabs/Eagle) (NVIDIA) and
[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) (Alibaba).