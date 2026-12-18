# VlmAutoLabel

仓库：[LlemoningL/primates-vlmautolabel](https://github.com/LlemoningL/primates-vlmautolabel) · [English](README.md) | **中文**

VlmAutoLabel 是一个单 GPU、单用户的网页标注工具：把按标签分文件夹存放的野生动物照片，经两个 VLM 自动检测与审核，产出经人工复核的 COCO 格式数据集。

![界面一览：项目仪表盘 / 审核队列 / 审核工作台 / 提示词设置](docs/assets/screenshots/interface_zh.png)

流程：文件夹照片 → LA-3B 检测头部框 → 几何规则过滤 → Qwen3-VL-4B 逐框审核 → 通过/拒绝自动判定、不确定进人工队列 → 人工修正后导出 COCO。

## 特性

- **检测**：LA-3B。指令模板三选一（默认 `Detect the …` / LA-3B 官方 / 自定义可编辑），检测目标词单独输入，最终提示词实时预览。
- **预过滤**：几何规则（宽高比、贴边、退化框）。置信度门已实现；当前模型不输出置信度时界面会提示其未生效。
- **审核**：Qwen3-VL-4B 逐框裁剪审核。默认三问（是头部？有个体识别信息？训练质量可用？），提示词可按项目定制；判定明细逐框入库。
- **人工队列**：8 态状态机记录每个框的来源；队列可按自动拒绝 / 自动通过筛选复核，误拒可救回。
- **导出**：仅审核通过的框，COCO 格式。

## 运行示例

输入 —— 14 张野外照片（已去 EXIF）：川金丝猴 5 张、环尾狐猴 5 张、另有 4 张遮挡狐猴帧：

![示例输入照片](docs/assets/showcase_input.jpg)

输出 —— 12 张图检出头部框（共 13 框），全部自动通过、判定记录入库：

![输出：检测框与判定](docs/assets/showcase_output.png)

不通过示例（生产运行）：几何规则拒绝与审核拒绝各一 —— 审核裁剪图及记录原因：

![不通过示例](docs/assets/showcase_rejects.png)

## 安装

一键（自动检测 GPU、建 `.venv`、装依赖并跑测试）：

```bash
bash scripts/setup_env.sh        # 或 --cpu 强制 CPU 版
```

手动：

```bash
git clone https://github.com/LlemoningL/primates-vlmautolabel.git && cd primates-vlmautolabel
python3 -m venv venv && source venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # 或 CUDA 版
pip install -r requirements.txt
```

模型本地运行、不随仓库分发：

```bash
hf download nvidia/LocateAnything-3B
hf download Qwen/Qwen3-VL-4B-Instruct
export LA_MODEL_PATH=<模型目录> QWEN_MODEL_PATH=<模型目录>   # 或在界面内设置
```

硬件：1 × NVIDIA GPU ≥16 GB（≥16 GB 可并发）、CUDA 12.x / torch ≥2.6、Python 3.10–3.12、磁盘 ~20 GB。

## 使用

1. 新建项目，选根文件夹（子文件夹名即标签）。
2. 启动管道（auto：小显卡串行、≥16 GB 并发）。
3. 审核队列复核（五种状态筛选；被拒框显示原因）。
4. 导出 COCO。

无照片体验：`python3 scripts/make_sample_data.py --out data/sample` 生成 60 张合成图走通全流程。

## 仓库结构

```
app.py               FastAPI 路由、管道编排、导入
database.py          SQLite 模式、CRUD、状态机
inference.py         LA-3B 检测 + Qwen3-VL 审核（GPU 懒加载）
bbox_utils.py        框格式转换、NMS、几何过滤
tools/dedup.py       MD5 + dHash 去重 CLI
static/ templates/   前端（原生 JS、中英 i18n、主题）
docs/                架构、用户指南、变更记录、截图
scripts/             一键安装 + 示例数据生成
tests/               单元 + API 冒烟测试（无需 GPU）
```

## 测试

```bash
pip install pytest httpx && pytest tests/ -q
```

CI 跑同一套件 + 敏感信息扫描（`.github/workflows/ci.yml`）。

## 许可

CC BY-NC 4.0 —— 学术与非商业研究免费，商用另授权（见 [LICENSE](LICENSE)）。两个模型各自持许可（LA-3B：NVIDIA；Qwen3-VL：Apache-2.0），见 [ATTRIBUTION.md](ATTRIBUTION.md)；模型不随仓库分发。

## 致谢

为 PrimateID 个体识别工作流开发；构建于 [LocateAnything](https://github.com/NVlabs/Eagle)（NVIDIA）与 [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL)（阿里巴巴）之上。