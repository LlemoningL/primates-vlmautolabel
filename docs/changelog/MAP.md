# 代码地图 — VlmAutoLabel

> 遇问题先读此文件 → 查 INDEX.md → 定位具体变更 → 看代码。
> 最后更新: 2026-07-23

## 核心文件

| 文件 | 职责 | 关键函数/位置 |
|------|------|-------------|
| `app.py` | FastAPI 路由 + 管道编排 + 导入 | `_run_pipeline`(L1193), `_run_pipeline_concurrent`(L1259), `_run_annotation`(L823), `_run_review`(L981) |
| `database.py` | SQLite CRUD + 迁移 + 查询 | `get_folder_stats`, `get_review_queue`, `get_queue_filter_counts`, `update_annotation_status`, `bulk_import_images`, `retry_on_locked` |
| `inference.py` | LA-3B/Qwen 推理 + crop 审核 + GPU 检测 | `la_detect`(L60), `qwen_review_batch`(L380), `crop_head`(L175), `draw_target_box`(L190), `save_hard_sample`(L530) |
| `bbox_utils.py` | 框格式转换 + NMS + 几何过滤 | `nms`(L29), `convert_bbox`(L55), `geo_filter`(L179) |

## API 端点

| 方法 | 路径 | 用途 | app.py |
|------|------|------|--------|
| POST | `/api/projects` | 创建项目+后台导入(50000/批) | L218 |
| POST | `/api/projects/{pid}/delete` | 删除项目 (CASCADE) | L276 |
| POST | `/api/projects/{pid}/pipeline?mode=` | 全管道(auto/serial/concurrent) | L1361 |
| POST | `/api/projects/{pid}/annotate` | 单阶段标注 | L493 |
| POST | `/api/projects/{pid}/review` | 单阶段审核 | L539 |
| POST | `/api/projects/{pid}/cancel` | 取消任务 | L303 |
| GET | `/api/projects/{pid}/status` | 进度快照 | L714 |
| GET | `/api/projects/{pid}/running` | 是否运行中 | L315 |
| GET | `/api/projects/{pid}/confidence-stats` | 置信度分布统计 | L322 |
| POST | `/api/projects/{pid}/prompt` | 更新参数+提示词 | L353 |
| POST | `/api/projects/{pid}/scan` | 重新扫描文件夹 | L458 |
| GET | `/api/model-paths` | 模型路径 | L469 |
| POST | `/api/model-paths` | 设置模型路径 | L477 |
| POST | `/api/annotations/{aid}/pass` | 人工通过 | L611 |
| POST | `/api/annotations/{aid}/reject` | 人工拒绝 | L617 |
| POST | `/api/annotations/{aid}/modify` | 人工修改框 | L623 |
| POST | `/api/annotations/{aid}/delete` | 删除框 | L700 |
| POST | `/api/annotations/batch-save` | 批量保存审核操作(pass/reject/delete/modify) | L668 |
| POST | `/api/annotations/{image_id}/create` | 手动添加标注框 | L708 |
| POST | `/api/annotations/{aid}/set-status` | 设置标注状态(S/R快捷键) | L654 |
| GET | `/api/images/{image_id}/file` | 图片文件服务(支持?max_size=) | L733 |
| GET | `/api/folder-images/{pid}` | 文件夹图片(分页) | L677 |
| GET | `/api/folder-covers/{pid}` | 批量封面图 | L697 |
| GET | `/api/projects/{pid}/export` | COCO 标注导出 | L741 |
| GET | `/project/{pid}/review-queue` | 审核队列页面 | L592 |

## 前端模板 + 静态资源

| 文件 | 页面 | 关键 JS |
|------|------|---------|
| `static/style.css` | 全局设计系统(450行) | 浅蓝暗色主题, 所有页面样式, 响应式断点 |
| `static/common.js` | 公共工具 | `VLM.showLoading`, `VLM.toast`, `VLM.api`, `VLM.formatEta` |
| `static/theme.js` | 主题管理 | `Theme.toggle`, `Theme.get`, localStorage+cookie 双通道持久化 |
| `static/project.js` | 仪表盘JS | `startTask`, `pollStatus`, `renderPage`, `loadAllCovers`, `updateLaPromptPreview`, `renderModelBadges`, `initLaPromptUI` |
| `static/review.js` | 审核工作台JS | `passBox`, `saveAll`, `drawBoxes`, Canvas拖拽, 键盘快捷键, 上下文隔离导航(qnav2), `judgeReason` |
| `templates/base.html` | 布局壳 | 内联脚本恢复主题+CSS/JS引用 |
| `templates/index.html` | 项目列表+新建弹窗 | `pickFolder`, `detectLabels` (内联, 使用 VLM 命名空间) |
| `templates/project.html` | 仪表盘(数据注入) | `window.__PROJECT__` + project.js；参数面板: 基础参数页 + 提示词页(标注/审核两栏) |
| `templates/review.html` | 审核工作台(数据注入) | `window.__REVIEW__` + `<script src="/static/review.js">` |
| `templates/review_queue.html` | 审核队列 | `changeSort`, `filterFolders` (内联) |

> **数据注入模式**: 模板负责通过 `window.__PROJECT__` / `window.__REVIEW__` 注入服务端数据，
> 静态 JS 文件从 `window` 读取数据，完全不依赖 Jinja2 模板渲染。所有 JS 逻辑集中在 static/ 目录下。

## 状态码速查

| 表 | 值 | 含义 |
|----|-----|------|
| project.status | 0/1/2/3/4 | 已创建/标注中/审核中/已完成/失败 |
| images.label_status | 0/1/2/3 | 待标注/处理中/已完成/失败 |
| images.review_status | 0/1/2/3 | 待审核/处理中/已完成/失败 |
| annotations.status | 0-7 | 待标/已标/通过/拒绝/待审/人工过/人工拒/已修改 |

## 已知约束

| 约束 | 值 |
|------|-----|
| LA-3B bs | ≤16 |
| Qwen bs | 自动(crop模式下1框/item, 默认4) |
| Crop 审核尺寸 | 448px (可配置224/640) |
| 审核分类 | 4类：通过/部分/不确定/拒绝 |
| 置信预过滤 | conf≥0.97 auto_pass, conf≤0.5 auto_reject |
| 几何过滤 | 宽高比>4或<0.25、边缘2%以内 → reject |
| NMS iou | 0.5 |
| 框数上限 | 80/图 |
| 极端框过滤 | 面积 <0.01% 或 >80% 或单边 >95% |
| 导入批次 | 50000/批, 无轮询, 完成单次 reload |
| GPU 并发 | free ≥16GB → 标注+审核同时运行 |
| 困难样本 | partial/unsure 自动收集到 data/hard_samples/ |
| 异步加载 | 标注: CPU图片加载与GPU LA-3B重叠; 审核: CPU crop与GPU Qwen重叠 |

## 并发控制

```
_running_tasks: 同项目互斥
_importing: 独立于推理
_cancel_events: pid → threading.Event
_task_lock: 保护上述全局状态
crop_queue: 审核异步管道的生产者-消费者队列
```