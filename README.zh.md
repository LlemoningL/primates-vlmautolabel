# VlmAutoLabel

**仓库：[LlemoningL/primates-vlmautolabel](https://github.com/LlemoningL/primates-vlmautolabel)** · [English](README.md) | **中文文档**

**基于 VLM 的野生动物（灵长类）面部图像自动标注 + 语义审核系统 —— 单 GPU、单用户、完整 Web 界面。**

VlmAutoLabel 把一个装有待标注野外照片的文件夹，变成可审核、COCO 格式的面部检测数据集，几乎无需人工：

```
原始照片（子文件夹名 = 标签）
   │
   ▼
┌─────────────    ┌──────────────────┐    ┌───────────────────┐
│ LA-3B 检测   │ →  │ 几何 + 置信度     │ →  │ Qwen3-VL-4B 裁剪  │
│ （候选框）   │    │ 预过滤            │    │ 语义审核          │
└─────────────    └──────────────────┘    └──────────────────┘
                                                     │
                    通过 → 自动放行                   │
                    拒绝 → 自动拒绝                   │
                    部分 / 不确定 → 人工队列 ─────────┘
                                                     ▼
                                    拖拽修正 / 通过 / 拒绝
                                                     ▼
                              COCO 导出（仅审核通过的框）
```

## 真实野外照片示例

十张野外照片（环尾狐猴 5 张 + 川金丝猴 5 张；展示项目 "Showcase"；
照片已重存去除 EXIF 元数据）：

![示例输入照片：环尾狐猴 5 张 + 川金丝猴 5 张](docs/assets/showcase_input.jpg)

管道在真实 GPU 上运行（LA-3B 检测 + Qwen3-VL-4B 审核）：8 张图检出 9 个头部框，
全部自动通过并保存完整判定记录（`q1=yes, q2=yes, q3=yes`），本组无误拒。

![项目仪表盘（真实运行结果）](docs/assets/screenshots/project_zh.png)

![审核队列 —— 自动通过筛选展示真实判定](docs/assets/screenshots/queue_zh.png)

![审核工作台 —— 真实检测框 + Qwen 判定明细（双金丝猴双框）](docs/assets/screenshots/workbench_real_zh.png)

![提示词设置：指令模板 + 实时预览](docs/assets/screenshots/prompts_zh.png)

![审计痕迹示例（合成示例数据）：待审框 + 判定原因 + 操作按钮](docs/assets/screenshots/workbench_zh.png)

## 功能特性

* **检测**：[nvidia/LocateAnything-3B](https://huggingface.co/nvidia/LocateAnything-3B)
  （LA-3B）对每张图提出面部/头部候选框（NMS 去重、极端框过滤、单图 80 框上限）。
  检测指令为固定模板（默认 `Detect the …`、LA-3B 官方模板、或自定义可编辑），
  检测目标词单独输入，最终提示词实时预览。
* **免费预过滤**：几何规则（宽高比、贴边、退化框）。置信度门（≥0.97 自动通过 /
  ≤0.5 自动拒绝）已实现，但当前 LA-3B 版本不输出框置信度 —— 界面会标注阈值
  未生效，所有框进入语义审核。
* **语义审核（核心）**：每个剩余候选框裁剪（448 px、外扩 20%、红框标注目标）
  后由 [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct)
  按结构化 rubric 判定（默认三问：是灵长类头部？有个体识别特征？训练质量可用？），
  映射为 通过 / 待审 / 拒绝；审核提示词可按项目定制。审核只问**标注质量**、
  刻意不问物种身份，避免物种先验偏置。每个判定明细入库
  （`judge_detail`：命中哪条规则、回答了哪几问）—— 完全可审计。
* **极少人工**：只有 partial / unsure 样本进人工队列（我们部署中占百分之几）。
  审核员可拖拽修正坐标或通过/拒绝；每个框保留 8 态来源状态机
  （自动标注 → 自动通过/自动拒绝/待人工 → 人工通过/人工拒绝/人工修改），
  数据质量完全可审计、可消融。审核队列还提供**自动拒绝 / 自动通过**筛选，
  可审计模型自身判定并救回误拒。
* **COCO 导出**：仅含审核通过的框，归一化坐标 → 像素坐标，可直接用于下游训练。

在配套研究中，管道处理了 26.6 万张原始图像（488 物种），活跃 GPU 时间约 19 小时
（约 3.8 张/秒）：33.2 万候选框 → 约 22.7% 被过滤/审核拒绝 → 23.3 万通过框，
其中 99.95% 自动通过。受控消融实验（训练时有无审核阶段对比）表明审核门显著提升
下游个体识别准确率 —— 审核阶段不是可选管路，而是数据质量门。

## 环境要求

| 项目 | 最低 | 说明 |
|------|------|------|
| GPU | 1 × NVIDIA，16 GB | ≥16 GB 可检测与审核并发 |
| CUDA / PyTorch | CUDA 12.x / torch ≥ 2.6 | bf16 推理 |
| Python | 3.10–3.12 | |
| 磁盘 | ~20 GB | LA-3B (~6 GB) + Qwen3-VL-4B (~9 GB) + 数据 |

两个模型均**本地运行** —— 无云端 API、无密钥。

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

### 下载模型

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
2. 启动**管道**（auto 模式：小显卡串行、≥16 GB 并发）。观察双进度条（标注 + 审核）。
3. 打开**审核队列** —— 五种状态筛选（待审 / 已审 / 全部 / 自动拒绝 / 自动通过）、
   文件夹筛选、最低判定分优先。被拒框显示**拒绝原因**（几何规则或审核回答）。
4. 修正 / 通过 / 拒绝框，然后在项目页**导出 COCO**。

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