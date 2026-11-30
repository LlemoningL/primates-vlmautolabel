# Architecture

## Project Overview

单用户 VLM 自动标注 + 审核系统，用于野生动物（灵长类）图像。
文件夹分类 → LA-3B 检测 → 几何过滤+置信度预过滤 → Qwen3-VL-4B Crop 审核(4类分类) → 人工审核 → COCO 导出。

**状态**: 审核流程全面改造为 Crop 审核 + 4 类分类 + 异步流水线。

## Architecture

### 核心文件

| 文件 | 职责 | 关键函数 |
|------|------|---------|
| `app.py` | FastAPI 路由 + 管道编排 + 批量导入 | `_run_pipeline`(L788), `_run_pipeline_concurrent`(L845), `_run_pipeline_serial`(L807), `bulk_import_images`(L190) |
| `database.py` | SQLite CRUD + 迁移 + 文件夹查询 | `get_folder_stats`(L249), `get_review_queue_ids`(L338), `update_annotation_status`(L209), `bulk_import_images`(L145) |
| `inference.py` | LA-3B 检测 + Qwen3-VL-4B 审核 + GPU 检测 | `la_detect`(L60), `qwen_review_batch`(L260), `get_gpu_memory_gb`(L25) |
| `bbox_utils.py` | 边界框格式转换 + NMS 去重 | `nms`(L29), `convert_bbox`(L55) |
| `templates/` | Jinja2 HTML 模板（浅蓝主题） | base, index, project, review, review_queue |

### 设计偏离

- **单进程**（无 Celery/Redis/PostgreSQL/Nginx）— SQLite + FastAPI + threading
- **无规则过滤器** — 纯 VLM 审核（Qwen），可配置 pass/reject 阈值
- **无 MCP Agent** — 纯 Web UI
- **坐标存归一化 [0,1]**（LA-3B 输出 <N>/1000）
- **单 GPU 串行/并发自适应**: GPU < 16GB 串行，≥ 16GB 标注+审核并发运行

### 状态机

```
images.label_status:  0=pending → 1=processing → 2=done / 3=failed
images.review_status: 0=pending → 1=processing → 2=done / 3=failed
annotations.status:   0=pending_label, 1=auto_labeled, 2=auto_passed,
                      3=auto_rejected, 4=pending_human, 5=human_passed,
                      6=human_rejected, 7=human_modified
project.status:       0=created, 1=labeling, 2=reviewing, 3=completed, 4=failed
```

### 任务生命周期

```
_running_tasks set → 防止同项目重复启动
_importing set → 导入独立于推理
_cancel_events dict → pid → threading.Event

取消 → cancel_evt.set() → 线程在批次边界退出 → _running_tasks 清理
刷新 → checkResume() → /running API 查询 → 管道运行时恢复进度显示
重启 → 黏连图片(label_status=1)自动重置, 用户手动启动管道
```

## API 端点

### 项目管理
- `POST /api/projects` — 创建项目（后台导入 50000/批）
- `POST /api/projects/{pid}/delete` — 删除项目 (CASCADE)
- `POST /api/projects/{pid}/prompt` — 更新参数
- `POST /api/projects/{pid}/scan` — 重新扫描文件夹

### 任务
- `POST /api/projects/{pid}/annotate` — 单阶段标注
- `POST /api/projects/{pid}/review` — 单阶段审核
- `POST /api/projects/{pid}/pipeline?mode=auto|serial|concurrent` — 全管道
- `POST /api/projects/{pid}/cancel` — 取消任务
- `GET /api/projects/{pid}/status` — 进度快照
- `GET /api/projects/{pid}/running` — 运行状态

### 标注操作
- `POST /api/annotations/{aid}/pass` — 人工通过
- `POST /api/annotations/{aid}/reject` — 人工拒绝
- `POST /api/annotations/{aid}/modify` — 人工修改坐标
- `POST /api/annotations/{aid}/delete` — 删除框

### 审核队列
- `GET /project/{pid}/review-queue?folder=&sort=score|pending|filename`
- `GET /api/folder-images/{pid}?folder=&offset=&limit=`
- `GET /api/folder-covers/{pid}` — 批量封面图

### 导出
- `GET /api/projects/{pid}/export` — COCO 导出

## 前端架构

- **纯 HTML+CSS+原生 JS**，无框架
- 浅蓝主题：40+ CSS 变量，`.card/.btn/.tag/.badge` 组件类
- 智能主按钮+下拉：根据 project.status 自适应
- 文件夹卡片网格：分页 50 张/页，搜索+排序+页码跳转
- 审核工作台：`dirtyBoxes` 批量暂存修改，拖拽 rAF 节流
- 管道进度面板：双条 bar（标注+审核），速率+ETA

## 已知约束

- 单项目单 GPU（串行/并发自适应）
- Qwen 审核: ≤10 框/调用, ≤6 图/批
- LA-3B 标注: ≤16 图/批, NMS iou=0.5, 上限 80 框/图
- 坐标归一化 [0,1]
- 无认证，单用户本地 (host 127.0.0.1)
- 极端框过滤: 面积 <0.01% 或 >80% 或单边 >95% → 丢弃
- 导入: 50000/批，无轮询，完成一次 reload

## 变更记录

`docs/changelog/INDEX.md` 记录了每次修改，`docs/changelog/MAP.md` 提供代码地图快速定位。

## 模型配置

两个 VLM 均为本地推理，不经过任何云端 API：

| 角色 | 模型 | 下载 | 许可 |
|------|------|------|------|
| 检测 | `nvidia/LocateAnything-3B` (LA-3B) | https://huggingface.co/nvidia/LocateAnything-3B | NVIDIA License（研究用途） |
| 审核 | `Qwen/Qwen3-VL-4B-Instruct` | https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct | Apache-2.0 |

路径通过环境变量 `LA_MODEL_PATH` / `QWEN_MODEL_PATH` 指定，或在 Web UI
（项目 → 模型设置）运行时选择。LA-3B 的模型目录自带推理引擎代码
（`batch_utils` 等），请指向从 HF 下载的完整目录。
