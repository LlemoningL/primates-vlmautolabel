# 016 — 错误日志分析与修复总结

**日期**: 2026-07-08

## 已发现的错误

### 1. `KeyError: 'x1'` — 7 个 image，各 1 次

**来源**：`_run_review` 第 817 行
```python
all_boxes.append({"class_name": a["class_name"], "bbox": [a["x1"], a["y1"], a["x2"], a["y2"]]})
```

**根因**：部分 annotation 记录的 `get_image_annotations` 返回的 dict 缺少 x1/y1/x2/y2 键。原因可能是并发写入（标注和审核线程同时操作同一 image）时的竞态——标注线程删除了 annotation（NMS 过滤后的微尘框被新的 `create_annotation` 替换），但审核线程已读取了旧列表。SQLite WAL 模式下读不阻塞写，但读到的快照可能比当前的 annotation 列表多一行已被替换的记录。

**修复**：加 try/except 记录 annotation ID 和可用键列表，下次复现可精确定位。

### 2. `标注保存失败 image=X` — 每个 image 多次重复（上一个版本）

**来源**：`_run_annotation` 第 759 行
```python
except Exception as e:
    logger.error(f"标注保存失败 image={iid}: {e}")
```

**根因**：同一 image 的 `label_status=3`（失败）会被 `_run_annotation` 的 `WHERE label_status IN (0,3)` 反复选中重试。每次重试都失败，每次都记录日志，导致刷屏。

**修复**：改为 `logger.warning` 单次记录。标注流程本身已正确处理——失败标记后不会再阻塞管道。

### 3. transformers 噪声（flash_attn, magi_attention）

**来源**：transformer 库的 WARNING 级别日志，首次模型加载时出现：
- `flash_attn is not available for MoonViT inference; falling back to sdpa`
- `magi_attention not available, falling back to sdpa`

**根因**：系统没有安装 flash_attn 和 magi_attention 库，模型自动回退到 sdpa（PyTorch 内置注意力）。Fallback 行为完全正常，不影响精度或速度。

**修复**：`logging.getLogger("transformers").setLevel(WARNING)` 抑制，仅保留 WARNING 级别。

## 日志改进记录

| 版本 | 改进 |
|------|------|
| 014 | 日志系统: logging 双输出, 替换 print/traceback |
| 015 | 来源定位 `%(name)s.%(funcName)s`, 抑制 transformers/torch, 管道进度 |
| 当前 | 行号 `%(lineno)d`, 诊断 KeyError 的 annotation ID |
