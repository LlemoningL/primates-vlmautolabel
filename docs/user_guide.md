# VlmAutoLabel — 项目进度与API文档

> 最后更新: 2026-08-20（开源快照）· 日志路径: `data/log/vlm_MMDD_HHMM.log`

## 项目进度

| 功能模块 | 状态 | 备注 |
|---------|------|------|
| 文件夹标签自动检测 | ✅ 完成 | 子文件夹名=类别标签 |
| 文件浏览器 | ✅ 完成 | zenity 原生对话框 |
| LA-3B 批量标注 | ✅ 完成 | batch_size ≤ 16, NMS+80框上限, 异步CPU/GPU |
| Qwen3-VL-4B Crop 审核 | ✅ 完成 | 448px crop + 4类分类(valid/partial/unsure/reject) |
| 几何过滤 | ✅ 完成 | 宽高比/边缘规则, 零成本 |
| 置信度预过滤 | ✅ 完成 | conf≥0.97通过, conf≤0.5拒绝, 跳过Qwen |
| 管道并发模式 | ✅ 完成 | GPU≥16GB 标注+审核同时运行 |
| 管道模式选择 | ✅ 完成 | /pipeline?mode=auto\|serial\|concurrent |
| 批量导入加速 | ✅ 完成 | 50000/批, 无轮询 |
| 断点续传 | ✅ 完成 | label_status / review_status / 断点续审 |
| 数据切片 (chunk_size) | ✅ 完成 | 默认 5000 张/轮 |
| NMS 过滤 | ✅ 完成 | 按confidence排序+极端框过滤 |
| 标注框拖拽修改 | ✅ 完成 | Canvas rAF节流(已修复增量) |
| 批量修改暂存 | ✅ 完成 | dirtyBoxes 多框一起保存 |
| 手动添加标注框 | ✅ 完成 | Canvas画矩形+选类别 |
| 审核队列 | ✅ 完成 | 按最低分排序, 文件夹筛选, 待审/已审/全部/**自动拒绝/自动通过**状态过滤 |
| 文件夹卡片网格 | ✅ 完成 | 分页50张/页,搜索,排序,跳转,审核进度条 |
| 智能主按钮+下拉 | ✅ 完成 | 根据project.status自适应 |
| COCO 导出 | ✅ 完成 | 归一化→像素坐标，只导出通过标注 |
| 边导入边标注 | ✅ 完成 | 导入线程独立 |
| 停止/取消任务 | ✅ 完成 | cancel 信号 + 批次边界退出 |
| 批量删除框 | ✅ 完成 | 审核页✕按钮 |
| 可配置参数 | ✅ 完成 | 通过/拒绝阈值、裁剪尺寸、置信阈值、LA/Qwen提示词 |
| 流水线进度面板 | ✅ 完成 | 双条bar+阶段指示+速率/ETA |
| 置信度分布可视化 | ✅ 完成 | CSS柱状图, 通过/拒绝/待审计数 |
| 异步流水线 | ✅ 完成 | 标注CPU加载与GPU重叠; 审核Crop与GPU重叠 |
| 困难样本收集 | ✅ 完成 | partial/unsure自动保存到data/hard_samples/ |
| SQL批量写入 | ✅ 完成 | 单事务批量INSERT+UPDATE |
| 去重工具 | ✅ 完成 | `tools/dedup.py` MD5+dHash多线程 |
| 模型路径配置 | ✅ 完成 | 运行时指定, 系统文件浏览器 |
| Prompt可编辑 | ✅ 完成 | LA-3B和Qwen提示词从UI编辑 |
| WebSocket | ❌ 未实现 | HTTP 轮询替代 |
| 视频抽帧 | ❌ 未实现 | |
| MCP Agent | ❌ 未实现 | |

## 数据库状态码

### images 表
| label_status | 含义 | review_status | 含义 |
|-------------|------|--------------|------|
| 0 | 待标注 | 0 | 待审核 |
| 1 | 标注中 | 1 | 审核中 |
| 2 | 已完成 | 2 | 已完成 |
| 3 | 失败 | 3 | 失败 |

### annotations.status
| 值 | 含义 | 来源 |
|----|------|------|
| 0 | 待标注 | |
| 1 | 已标注 | LA-3B |
| 2 | 审核通过 | Qwen 自动 |
| 3 | 审核拒绝 | Qwen 自动 |
| 4 | 待人工审核 | Qwen 不确定 |
| 5 | 人工通过 | 人工 |
| 6 | 人工拒绝 | 人工 |
| 7 | 人工修改 | 人工拖拽框 |

### project.status
| 值 | 含义 |
|----|------|
| 0 | 已创建 |
| 1 | 标注中 |
| 2 | 审核中 |
| 3 | 已完成 |
| 4 | 失败 |

## API 接口详单

### 项目管理

#### `POST /api/projects`
创建项目，自动从子文件夹检测标签，后台批量导入（50000/批）。

| 参数 | 类型 | 说明 |
|------|------|------|
| name | string | 项目名称 |
| data_path | string | 图片根目录 |
| target | string | 检测提示词目标 (如 "head") |

#### `POST /api/projects/{pid}/delete`
级联删除项目及所有关联数据。

#### `POST /api/projects/{pid}/prompt`
更新项目参数（target/batch_size/review_batch_size/chunk_size/crop_size/conf_pass/conf_reject/la_prompt/review_prompt）。

`la_prompt` = 标注指令模板（033 起）: 与检测目标分开保存，引擎按 `模板 + " " + 目标 + "."`
拼装最终提示词。UI 提供三预设: 默认指令 `Detect the` / LA-3B 官方模板 / 自定义（可编辑）。
空串 = 使用默认指令。`review_prompt` = Qwen 审核提示词（空串 = 内置三问模板）。

### 任务控制

#### `POST /api/projects/{pid}/annotate`
启动单阶段标注线程。返回 `{"status":"started"}` / 409。

#### `POST /api/projects/{pid}/review`
启动单阶段审核线程。

#### `POST /api/projects/{pid}/pipeline?mode=auto|serial|concurrent`
启动全管道。mode=auto 根据GPU内存自动选择串行/并发。

#### `POST /api/projects/{pid}/cancel`
取消正在运行的任务。

#### `GET /api/projects/{pid}/status`
```json
{"status":1, "total_images":329647, "expected_total":329647,
 "labeled":9220, "reviewed":0, "importing":false}
```

#### `GET /api/projects/{pid}/running`
```json
{"running": true, "importing": false}
```

### 标注操作

#### `POST /api/annotations/{aid}/pass`
人工通过。重复操作会被数据库守卫阻止。

#### `POST /api/annotations/{aid}/reject`
人工拒绝。

#### `POST /api/annotations/{aid}/modify`
人工修改坐标。参数: x1, y1, x2, y2 (归一化 0-1)。

#### `POST /api/annotations/{aid}/delete`
删除单个标注框。

### 审核队列

#### `GET /project/{pid}/review-queue?folder=&sort=score|pending|filename&status=pending|reviewed|all|auto_rejected|auto_passed`
审核队列页面。status 筛选（035/036）:
- `pending`(默认): 含 status=4 (pending_human) 标注的图片
- `reviewed`: 含人工判定 (5/6/7) 的图片
- `all`: 含人工相关状态 (4-7) 的图片
- `auto_rejected` / `auto_passed`: 含自动拒绝(3)/自动通过(2)框的图片 — 可浏览模型判定结果并人工改判（救回误拒）
自动筛选下 `sort=pending` 按该状态框数降序（平手按文件名列序，跨刷新稳定）。

#### `GET /api/folder-images/{pid}?folder=&offset=&limit=`
文件夹图片分页加载。SQL 层过滤+索引优化。

#### `GET /api/folder-covers/{pid}`
返回所有文件夹的第一张图 ID。`{folder_name: image_id}`。

### 导出

#### `GET /api/projects/{pid}/export`
导出 COCO JSON 标注文件 zip。归一化 [0,1] × 图像尺寸 = 像素坐标。只导出 status=2/5/7（通过）的标注。

### 工具

#### `GET /api/pick-folder?starting=`
zenity 文件夹选择器。

#### `GET /api/browse?path=`
服务端目录浏览。

## 并发控制

```python
_running_tasks: set[str]    # 同一项目同时只能运行一个任务
_importing: set[str]        # 导入线程独立
_cancel_events: dict[str, threading.Event]  # 取消信号
_task_lock: threading.Lock  # 保护上述
```

- 标注和审核在 GPU≥16GB 时可并发运行
- 导入独立运行，不受标注/审核影响
- 页面刷新不中断后台线程

## 文件结构

```
VlmAutoLabel/
├── app.py              # FastAPI 主程序 + 管道编排
├── database.py         # SQLite 层
├── inference.py        # LA-3B + Qwen3-VL 推理 + GPU检测
├── bbox_utils.py       # 边界框工具 + NMS
├── templates/
│   ├── base.html       # 基础模板 (浅蓝主题设计系统)
│   ├── index.html      # 项目列表
│   ├── project.html    # 仪表盘 (智能按钮,文件夹卡片,进度面板)
│   ├── review.html     # 审核工作台 (Canvas拖拽,批量暂存)
│   └── review_queue.html # 审核队列
├── tools/
│   └── dedup.py        # 图像去重工具
├── .changelog/         # 变更记录 (git忽略)
│   ├── INDEX.md
│   └── MAP.md
├── data/
├── requirements.txt
├── CLAUDE.md
└── DOCS.md
```

## 启动

```bash
cd VlmAutoLabel
source venv/bin/activate
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
# 或
python app.py
```
