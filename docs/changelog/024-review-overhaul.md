# 024 — 审核流程全面改造 + 6项新功能

**日期**: 2026-07-10

## 修改内容

### 审核核心改造

- **Crop 审核代替整图审核**：新增 `crop_head()` 扩大 bbox 20% → 448×448 裁剪 → `draw_target_box()` 红框标注目标。视觉 token 从 ~2200 降至 256，提速 ~9×
- **4类分类代替评分**：`_build_review_message` + `SYSTEM_MSG` 重写，Qwen 输出 valid/partial/unsure/reject 四分类，通过 `SCORE_MAP` 映射到 0.9/0.6/0.3/0.0
- **几何规则过滤**：`geo_filter()` 宽高比 >4 或 <0.25、边缘 2% 以内 → 直接 reject
- **置信度预过滤**：`conf_pass≥0.97` auto_pass，`conf_reject≤0.5` auto_reject，跳过 Qwen
- **去掉 reason**：移除 prompt 中的 reason 输出，输出 token 从 ~512 降至 ~16
- **自定义 prompt**：`prompt_overrides` 新增 `la_prompt`/`review_prompt`，随时编辑

### 6项新功能

| 功能 | 文件 | 说明 |
|------|------|------|
| SQL批量写入 | `app.py` | `_run_annotation` 单事务批量 INSERT+UPDATE |
| 困难样本收集 | `inference.py` + `app.py` | partial/unsure 的 crop 自动保存到 `data/hard_samples/` |
| 断点续审 | `review.html` | localStorage 存 image_id，下次提示"继续上次审核" |
| 分物种进度 | `project.html` | 文件夹卡片增加审核进度条 + pending 高亮边框 |
| 置信度分布 | `app.py` + `project.html` | `GET /api/projects/{pid}/confidence-stats` + CSS 柱状图 |
| 异步流水线 | `app.py` | 标注 CPU 加载与 GPU LA-3B 重叠；审核 CPU crop 与 GPU Qwen 重叠 |

### 审核界面优化

- 拖拽框增量修复（`drag.startX/Y` 同步更新）
- pass/reject/del 前自动保存 dirtyBoxes
- 移除 autoAdvance，改为"全部已处理"提示 + 手动导航
- 添加框功能：Canvas 拖拽矩形 → 选类别 → POST 创建
- S/R 快捷键：标记不确定/重置待审
- 导航守卫改为自动保存后导航，无弹窗打断
- 导航栏显示类别标签 + 待审数

### 配置扩展

- `_parse_overrides` 新增：`la_prompt`, `review_prompt`, `crop_size`, `conf_pass`, `conf_reject`
- `api_update_prompt` 新增 5 个 Form 参数
- `project.html` 参数面板增加裁剪尺寸选择、置信阈值、LA/Qwen prompt 编辑

## 涉及文件

| 文件 | 行数变化 | 关键增加 |
|------|---------|---------|
| `app.py` | +446/-166 | `_run_review` 重写、异步管道、SQL批量写入、新API |
| `inference.py` | +167/-27 | `crop_head`, `draw_target_box`, `save_hard_sample`, 4类prompt |
| `bbox_utils.py` | +19 | `geo_filter()` |
| `templates/review.html` | +142/-18 | 添加框、断点续审、拖拽修复、快捷键 |
| `templates/project.html` | +87 | 置信度分布、分物种进度、prompt编辑 |
| `.changelog/MAP.md` | 更新 | 最新行号 + API + 约束 |
