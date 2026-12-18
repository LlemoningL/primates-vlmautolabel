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
└─────────────┘    └──────────────────┘    └──────────────────┘
                                                     │
                    valid → auto-pass                 │
                    reject → auto-reject              │
                    partial / unsure → human queue ───┘
                                                     ▼
                                    drag-to-fix / pass / reject
                                                     ▼
                              COCO export (only approved boxes)
```

![Project dashboard](docs/assets/screenshots/project_en.png)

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

![Prompt settings: instruction templates + live preview](docs/assets/screenshots/prompts_en.png)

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

## Requirements / 环境要求

| Item | Minimum | Notes |
|------|---------|-------|
| GPU | 1 × NVIDIA, 16 GB | ≥16 GB runs detection and review concurrently |
| CUDA / PyTorch | CUDA 12.x / torch ≥ 2.6 | bf16 inference |
| Python | 3.10–3.12 | |
| Disk | ~20 GB | LA-3B (~6 GB) + Qwen3-VL-4B (~9 GB) + data |

Both models run **locally** — no cloud APIs, no keys.
两个模型均**本地运行** —— 无云端 API、无密钥。

## Installation / 安装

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

## Download the models / 下载模型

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
（也可在 Web 界面运行时设置：项目页 → 模型路径。）

## Quick start / 快速上手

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

![Review queue with five status filters](docs/assets/screenshots/queue_en.png)

![Review workbench: boxes, verdicts, drag-to-fix](docs/assets/screenshots/workbench_en.png)

### Try it without your own photos / 无照片体验

```bash
python3 scripts/make_sample_data.py --out data/sample
```

generates ~60 synthetic "face" images in two species subfolders — enough to
drive the import → (manual or model) annotation → review → export flow on
CPU only (the synthetic images will produce junk detections; the point is the
UI/IO round-trip).

## Repository layout / 仓库结构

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

## Tests & CI / 测试与持续集成

```bash
pip install pytest httpx
pytest tests/ -q
```

GitHub Actions runs the same suite plus a secret/machine-path scan on every
PR (see `.github/workflows/ci.yml`).

## License / 许可

**CC BY-NC 4.0** — free for academic and non-commercial research; commercial
use requires separate permission (see [LICENSE](LICENSE)).
The two VLMs are under their own licenses (NVIDIA license for LA-3B,
Apache-2.0 for Qwen3-VL) — see [ATTRIBUTION.md](ATTRIBUTION.md).
Do not redistribute the models with this repository.

## Citation / 引用

If you use VlmAutoLabel in your research, please cite the accompanying paper
(in preparation):

```
<PLACEHOLDER — paper citation to be filled at publication>
```

## Acknowledgements / 致谢

Developed for the [PrimateID] individual-recognition workflow. Built on
[LocateAnything](https://github.com/NVlabs/Eagle) (NVIDIA) and
[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL) (Alibaba).

---

# 中文文档

![项目仪表盘](docs/assets/screenshots/project_zh.png)

## 功能概览

* **检测（LA-3B）**：对每张图提出头部/面部候选框（NMS 去重、极端框过滤、
  单图 80 框上限）。检测指令为固定模板（默认 `Detect the …`、LA-3B 官方模板、
  或自定义可编辑），检测目标词单独输入，最终提示词实时预览。
* **免费预过滤**：几何规则（宽高比、贴边、退化框）。置信度门（≥0.97 自动通过 /
  ≤0.5 自动拒绝）已实现，但当前 LA-3B 版本不输出框置信度 —— 界面会标注阈值
  未生效，所有框进入语义审核。
* **语义审核（核心）**：每个剩余候选框裁剪（448 px、外扩 20%、红框标注目标）
  后由 Qwen3-VL-4B 按结构化 rubric 判定（默认三问：是灵长类头部？有个体识别
  特征？训练质量可用？），映射为 通过 / 待审 / 拒绝；审核提示词可按项目定制。
  审核只问**标注质量**、刻意不问物种身份，避免物种先验偏置。每个判定明细
  入库（`judge_detail`：命中哪条规则、回答了哪几问）—— 完全可审计。
* **极少人工**：只有 partial / unsure 样本进人工队列（我们部署中占百分之几）。
  审核员可拖拽修正坐标或通过/拒绝；每个框保留 8 态来源状态机
  （自动标注 → 自动通过/自动拒绝/待人工 → 人工通过/人工拒绝/人工修改），
  数据质量完全可审计、可消融。
* **COCO 导出**：仅含审核通过的框，归一化坐标 → 像素坐标，可直接用于下游训练。

![提示词设置：指令模板 + 实时预览](docs/assets/screenshots/prompts_zh.png)

## 环境要求

| 项目 | 最低 | 说明 |
|------|------|------|
| GPU | 1 × NVIDIA，16 GB | ≥16 GB 可检测与审核并发 |
| CUDA / PyTorch | CUDA 12.x / torch ≥ 2.6 | bf16 推理 |
| Python | 3.10–3.12 | |
| 磁盘 | ~20 GB | LA-3B (~6 GB) + Qwen3-VL-4B (~9 GB) + 数据 |

两个模型均本地运行 —— 无云端 API、无密钥。

## 安装

**一键（推荐）** —— 自动检测 GPU、创建 `.venv`、安装全部依赖并运行测试：

```bash
bash scripts/setup_env.sh          # 自动：有 NVIDIA GPU 装 CUDA 版 torch，否则 CPU 版
bash scripts/setup_env.sh --cpu    # 强制 CPU 版 torch
```

**手动：**

```bash
git clone https://github.com/LlemoningL/primates-vlmautolabel.git && cd primates-vlmautolabel
python3 -m venv venv && source venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu  # 或 CUDA 版
pip install -r requirements.txt
# 可选：pip install flash-attn（源码编译，加速 LA-3B 视觉编码）
```

## 下载模型

```bash
pip install -U "huggingface_hub[cli]"
hf download nvidia/LocateAnything-3B
hf download Qwen/Qwen3-VL-4B-Instruct
```

将应用指向下载目录（需完整目录 —— LA-3B 目录自带推理引擎代码）：

```bash
export LA_MODEL_PATH=$HOME/models/LocateAnything-3B
export QWEN_MODEL_PATH=$HOME/models/Qwen3-VL-4B-Instruct
```

（也可在 Web 界面运行时设置：项目页 → 模型路径。）

## 快速上手

```bash
./run.sh                # 需要时自动建 venv，服务 http://127.0.0.1:8000
```

1. 打开 http://127.0.0.1:8000 → **新建项目** → 选择根文件夹，其**子文件夹名
   即标签**（如 `root/Semnopithecus_hestor/001.jpg`）。
2. 启动**管道**（auto 模式：小显卡串行、≥16 GB 并发）。观察双进度条
   （标注 + 审核）。
3. 打开**审核队列** —— 列出需要人工关注的图片（最低判定分优先、文件夹筛选、
   五种状态筛选：待审 / 已审 / 全部 / **自动拒绝** / **自动通过** —— 后两者
   可审计模型自身判定并救回误拒）。被拒框会显示**拒绝原因**（几何规则或
   审核回答）。
4. 修正 / 通过 / 拒绝框，然后在项目页**导出 COCO**。

![审核队列：五种状态筛选](docs/assets/screenshots/queue_zh.png)

![审核工作台：框、判定、拖拽修正](docs/assets/screenshots/workbench_zh.png)

### 无照片体验

```bash
python3 scripts/make_sample_data.py --out data/sample
```

生成约 60 张合成"面部"图片（两个子文件夹）—— 足以在纯 CPU 下驱动
导入 →（手动或模型）标注 → 审核 → 导出全流程（合成图会产生无意义检测；
目的是走通 UI/IO 链路）。

## 仓库结构

```
app.py               FastAPI 应用：路由、管道编排、导入
database.py          SQLite 模式 + CRUD + 状态机
inference.py         LA-3B 检测 + Qwen3-VL 裁剪审核（GPU 懒加载）
bbox_utils.py        框格式转换、NMS、几何过滤
tools/dedup.py       独立 MD5 + dHash 去重 CLI
static/  templates/  前端（原生 JS、i18n、主题）—— 无构建步骤
docs/                架构、用户指南、变更记录、截图
scripts/             一键环境安装 + 示例数据生成
tests/               单元 + API 冒烟测试（无需 GPU）
```

## 测试与持续集成

```bash
pip install pytest httpx
pytest tests/ -q
```

GitHub Actions 在每个 PR 上运行同一测试套件 + 敏感信息/机器路径扫描
（见 `.github/workflows/ci.yml`）。

## 许可

**CC BY-NC 4.0** —— 学术与非商业研究免费；商业使用需另行授权
（见 [LICENSE](LICENSE)）。两个 VLM 各自持许可（LA-3B 为 NVIDIA 许可，
Qwen3-VL 为 Apache-2.0）—— 见 [ATTRIBUTION.md](ATTRIBUTION.md)。
请勿随本仓库再分发模型。

## 引用

如在研究中使用 VlmAutoLabel，请引用配套论文（准备中）：

```
<PLACEHOLDER — 论文发表后回填>
```

## 致谢

为 [PrimateID] 个体识别工作流开发。构建于
[LocateAnything](https://github.com/NVlabs/Eagle)（NVIDIA）与
[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL)（阿里巴巴）之上。