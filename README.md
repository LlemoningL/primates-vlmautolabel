# VlmAutoLabel

Repository: [LlemoningL/primates-vlmautolabel](https://github.com/LlemoningL/primates-vlmautolabel) · **English** | [中文](README.zh.md)

VlmAutoLabel is a single-GPU, single-user web labeling tool: it takes wildlife photos organized in per-label folders, runs them through two VLMs for detection and semantic review, and produces a human-reviewed COCO-format dataset.

![Interface: project dashboard / review queue / workbench / prompt settings](docs/assets/screenshots/interface_en.png)

Flow: folder photos → LA-3B head detection → geometric pre-filter → Qwen3-VL-4B per-box review → pass/reject decided automatically, uncertain boxes go to the human queue → human fixes → COCO export.

## Features

- **Detection**: LA-3B. Instruction template in three choices (default `Detect the …` / LA-3B official / custom-editable), target term entered separately, final prompt previewed live.
- **Pre-filters**: geometric rules (aspect ratio, edge-touching, degenerate boxes). The confidence gate is implemented; when the current model emits no confidence the UI marks it inactive.
- **Review**: Qwen3-VL-4B per-box crop review. Default rubric: three questions (primate head? individual-ID features? training quality?); prompt customizable per project; every verdict stored per box.
- **Human queue**: 8-state provenance machine per box; queue filters by auto-rejected / auto-passed for auditing, false rejects recoverable.
- **Export**: approved boxes only, COCO format.

## Example run

Input — 14 field photos (EXIF stripped): 5 × Rhinopithecus roxellana, 5 × Lemur catta, plus 4 occluded lemur frames:

![Example input photos](docs/assets/showcase_input.jpg)

Output — 12 images with detected head boxes (13 boxes), all auto-passed with stored verdicts:

![Output: detected boxes with verdicts](docs/assets/showcase_output.png)

Not-passed examples (production run): a geometric-rule reject and a reviewer reject — review crop plus the recorded reason:

![Reject examples](docs/assets/showcase_rejects.png)

## Installation

One-click (auto-detects GPU, creates `.venv`, installs deps, runs tests):

```bash
bash scripts/setup_env.sh        # or --cpu for CPU-only torch
```

Manual:

```bash
git clone https://github.com/LlemoningL/primates-vlmautolabel.git && cd primates-vlmautolabel
python3 -m venv venv && source venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # or CUDA build
pip install -r requirements.txt
```

Models run locally and are not redistributed with the repo:

```bash
hf download nvidia/LocateAnything-3B
hf download Qwen/Qwen3-VL-4B-Instruct
export LA_MODEL_PATH=<model dir> QWEN_MODEL_PATH=<model dir>   # or set in the web UI
```

Hardware: 1 × NVIDIA GPU ≥16 GB (concurrent mode needs ≥16 GB), CUDA 12.x / torch ≥2.6, Python 3.10–3.12, ~20 GB disk.

## Usage

1. New project → pick a root folder (subfolder names are labels).
2. Start the pipeline (auto: serial on small GPUs, concurrent on ≥16 GB).
3. Review queue (five status filters; rejected boxes show the reason).
4. Export COCO.

Without your own photos: `python3 scripts/make_sample_data.py --out data/sample` generates 60 synthetic images to exercise the flow.

## Repository layout

```
app.py               FastAPI routing, pipeline orchestration, import
database.py          SQLite schema, CRUD, status machine
inference.py         LA-3B detection + Qwen3-VL review (lazy GPU load)
bbox_utils.py        box conversion, NMS, geometric filter
tools/dedup.py       MD5 + dHash dedup CLI
static/ templates/   frontend (vanilla JS, i18n, themes)
docs/                architecture, user guide, changelog, screenshots
scripts/             one-click setup + sample-data generator
tests/               unit + API smoke tests (no GPU required)
```

## Tests

```bash
pip install pytest httpx && pytest tests/ -q
```

CI runs the same suite plus a secret/machine-path scan (`.github/workflows/ci.yml`).

## License

CC BY-NC 4.0 — free for academic and non-commercial research; commercial use requires separate permission (see [LICENSE](LICENSE)). The two models carry their own licenses (LA-3B: NVIDIA; Qwen3-VL: Apache-2.0), see [ATTRIBUTION.md](ATTRIBUTION.md); models are not redistributed with the repo.

## Acknowledgements

Developed for the PrimateID individual-recognition workflow; built on [LocateAnything](https://github.com/NVlabs/Eagle) (NVIDIA) and [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) (Alibaba).