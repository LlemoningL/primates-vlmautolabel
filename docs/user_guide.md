# VlmAutoLabel 用户指南

[English](user_guide.en.md) | **中文**

界面总览与安装见 [README](../README.md)；变更历史见 [changelog](changelog/INDEX.md)。

---

## 1. 项目管理

### 创建项目

1. 项目列表页 → **新建项目**。
2. 选择根文件夹：**子文件夹名即类别标签**（如 `root/species_a/001.jpg`），类别自动检测。
3. 创建后后台批量导入，导入期间即可启动标注。
4. 文件夹选择：原生系统对话框（zenity）或页内目录浏览器。

### 项目页

- **统计卡片**：总计 / 未标注 / 已标注 / 已审核 / 通过框 / 拒绝框 / 通过图 / 拒绝图。
- **文件夹卡片**：封面图、标注进度、通过/拒绝/待审计数；支持搜索、排序（待审数/名称/进度）、分页跳转。
- **参数编辑**（⚙ 编辑）：基础参数与提示词两页，见 §3。
- **模型路径**：项目页顶部设置标注/审核模型目录（运行时生效，无需重启）。
- **删除项目**：级联删除图片与标注记录，导出产物一并清理。

## 2. 管道（标注 + 审核）

- **启动方式**：项目页主按钮下拉 —— 管道模式（auto / serial / concurrent）、仅标注、仅审核。
  `auto`：GPU 显存 ≥16 GB 时标注与审核并发，否则串行；`serial`：先标完一批再审；`concurrent`：两阶段同时运行。
- **进度面板**：标注/审核双进度条、阶段指示、速率与 ETA。
- **取消**：任务在批次边界退出；未处理图片保持待标状态，下次启动自动续传（失败图可经 reset 重试）。
- **参数**：标注批大小（≤16）、审核批大小（1-6）、切片大小 chunk_size（单轮处理量，0=不限）、裁剪尺寸（224/448/640）。
- **熔断**：连续 5 批检测/写入失败时本轮自动中止；任一批成功即恢复计数。
- **日志**：`data/log/vlm_YYYYMMDD_HHMM.log`（分钟级切分，启动时清理 7 天前文件）。
- **并发行为**：同一项目同时只运行一个任务；导入线程独立；页面刷新不中断后台任务。

## 3. 提示词与模型设置

### 检测指令（LA-3B，英文）

指令模板三选一，检测目标单独输入；最终提示词 = 指令模板 + 目标，界面实时预览。

| 模板 | 内容 |
|------|------|
| 默认指令 | `Detect the` |
| LA-3B 官方 | `Locate all the instances that matches the following description:` |
| 自定义 | 选定后仍可编辑 |

示例（目标 `head`）：最终提示词 `Detect the head.`
LA-3B 的检测指令使用英文。

### 审核提示词（Qwen3-VL，建议中文）

审核提示词按项目可定制；空串恢复默认模板。**建议使用中文**（默认模板即中文）。默认提示词全文：

```
判断裁剪后的图片（红框内为目标）。回答 3 个问题：

1. 灵长类头部？(yes/no/unsure)
   'yes' = 清晰可见的猴子/猿/狐猴头部
   'no' = 人体、狗、猫、后脑勺、躯干、空背景
   'unsure' = 确实无法判断

2. 个体识别信息？(yes/partial/no)
   'yes' = 至少一只眼睛、鼻子、或独特面部毛色/花纹可见
   'partial' = 只有一只眼可见、或脸部部分遮挡但有识别特征
   'no' = 后脑勺、太远、完全被遮挡

3. 训练质量？(yes/no)
   'yes' = 可用于训练，允许轻微模糊、遮挡、运动模糊
   'no' = 极模糊、严重噪点、过暗、完全不可用

示例：
- 侧脸+一只眼+鼻子+肩膀 → q1:yes, q2:yes, q3:yes
- 正脸半藏在叶后，一只眼可见 → q1:yes, q2:partial, q3:yes
- 清晰后脑勺，无面部 → q1:no, q2:no, q3:yes
- 模糊棕色斑块，无特征 → q1:unsure, q2:no, q3:no

只返回单个框(id=0)的 JSON：
[{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]
```

### 模型路径

`LA_MODEL_PATH` / `QWEN_MODEL_PATH` 环境变量，或项目页运行时设置（目录需完整 —— LA-3B 目录自带推理引擎代码）。

## 4. 审核队列

- **状态筛选**（含数量角标）：待审核 / 已审核 / 全部 / **自动拒绝** / **自动通过**。后两者用于审计模型自身判定：可浏览被模型拒绝/通过的图并人工改判（救回误拒）。
- **文件夹筛选**与**搜索**；排序：最低分优先 / 待审数 / 文件名。
- 点击卡片进入审核工作台；导航跟随当前筛选上下文。

## 5. 审核工作台

- **画布**：框颜色 = 状态（绿=通过类、红=拒绝类、橙=待人工、紫=人工修改）；框标签显示状态与判定原因（几何规则命中项，或审核三问回答）。
- **操作**：通过 / 拒绝 / 删除单框；拖拽框手柄修改坐标；**添加框**（画矩形 + 选类别）；多框修改暂存后一次性保存（Save / Discard）。
- **快捷键**：`A` 通过、`D` 拒绝、`S` 标记不确定、`R` 重置待审、`←`/`→` 导航、`Enter` 保存。
- **断点续审**：记忆上次浏览位置，重开页面提示继续。
- **判定明细**：每框的判定来源与明细（几何规则命中 / 审核三问回答）随状态入库，可审计；人工改判后自动原因不再显示，但明细保留。

## 6. 导出

- 项目页 **COCO 导出**：zip 内含 `annotations.json`。
- 仅导出审核通过状态（自动通过 / 人工通过 / 人工修改）的框；归一化坐标 × 图像尺寸 = 像素坐标。
- 无通过框的图片不进入导出文件。

## 7. 界面

- 中英双语切换（界面即时切换）；深色 / 浅色主题（持久化记忆）。
- 前端为原生 JS + Jinja2 模板，无构建步骤。

## 8. API 参考

### 项目管理

| 接口 | 说明 |
|------|------|
| `POST /api/projects` | 创建项目（name / data_path / target），后台批量导入 |
| `POST /api/projects/{pid}/delete` | 级联删除 |
| `POST /api/projects/{pid}/prompt` | 更新项目参数（target / batch_size / review_batch_size / chunk_size / crop_size / la_prompt / review_prompt） |
| `GET /api/model-paths` / `POST` | 读 / 写模型路径 |
| `GET /api/projects/{pid}/status` | 统计与运行状态（轮询用） |
| `GET /api/projects/{pid}/running` | 是否运行中 / 导入中 |
| `GET /api/projects/{pid}/export` | COCO zip 导出 |

### 任务控制

| 接口 | 说明 |
|------|------|
| `POST /api/projects/{pid}/annotate` | 仅标注（单阶段） |
| `POST /api/projects/{pid}/review` | 仅审核（单阶段） |
| `POST /api/projects/{pid}/pipeline?mode=auto\|serial\|concurrent` | 全管道 |
| `POST /api/projects/{pid}/cancel` | 取消（批次边界退出） |
| `POST /api/projects/{pid}/reset-label` / `reset-review` | 重试失败图 |
| `POST /api/projects/{pid}/scan` | 重新扫描导入新图片 |

### 标注操作

| 接口 | 说明 |
|------|------|
| `POST /api/annotations/{aid}/pass` / `reject` | 人工通过 / 拒绝（自动结果不可覆盖人工判定） |
| `POST /api/annotations/{aid}/modify` | 修改坐标（x1,y1,x2,y2 归一化） |
| `POST /api/annotations/{aid}/delete` | 删除框 |
| `POST /api/annotations/{image_id}/create` | 手动添加框 |
| `POST /api/annotations/{aid}/set-status` | 设置状态（0-7） |
| `POST /api/annotations/batch-save` | 批量保存（pass/reject/delete/modify） |

### 浏览与队列

| 接口 | 说明 |
|------|------|
| `GET /project/{pid}/review-queue?folder=&sort=&status=` | 审核队列页（status：pending/reviewed/all/auto_rejected/auto_passed） |
| `GET /api/folder-images/{pid}?folder=&offset=&limit=` | 文件夹图片分页 |
| `GET /api/folder-covers/{pid}` | 各文件夹首图 ID |
| `GET /api/images/{image_id}/file?max_size=` | 图片服务（max_size>0 时缩放） |
| `GET /api/pick-folder?starting=` / `GET /api/browse?path=` | 文件夹选择 / 目录浏览 |

## 9. 状态码

### images

| 字段 | 值 → 含义 |
|------|-----------|
| label_status | 0 待标注 / 1 标注中 / 2 已完成 / 3 失败 |
| review_status | 0 待审核 / 1 审核中 / 2 已完成 / 3 失败 |

### annotations.status

| 值 | 含义 | 来源 |
|----|------|------|
| 0 | 待标注 | — |
| 1 | 已标注（待审） | LA-3B |
| 2 | 自动通过 | 审核判定 |
| 3 | 自动拒绝 | 几何规则 / 审核判定 |
| 4 | 待人工审核 | 审核不确定 |
| 5 | 人工通过 | 人工 |
| 6 | 人工拒绝 | 人工 |
| 7 | 人工修改 | 人工拖拽 |

`annotations.judge_detail`（JSON）记录判定明细：几何规则命中项或审核三问回答。

### project.status

| 值 | 含义 |
|----|------|
| 0 | 已创建 |
| 1 | 标注中 |
| 2 | 审核中 |
| 3 | 已完成 |
| 4 | 失败 |

## 10. 启动

```bash
./run.sh                          # 自动建 venv 并启动
# 或
python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
```

模型路径经 `LA_MODEL_PATH` / `QWEN_MODEL_PATH` 环境变量或界面设置（见 README）。