# 023 — 异步 Crop 管道（生产者-消费者）

## 修改原因

`_run_review` 在原实现中采用全同步的两阶段模式：
1. 第一阶段串行遍历所有图片，逐图加载→逐框 crop → 收集到 `review_crops` 列表
2. 第二阶段再遍历该列表分批调用 Qwen

这种设计导致 GPU（Qwen 推理）在 crop 生成完成之前完全空闲，而 CPU（PIL crop）在 Qwen 推理期间也完全空闲，硬件利用率不足。

## 修改内容

**文件**: `app.py`

1. **新增导入** `from queue import Queue, Empty`（第 14 行）

2. **`_run_review` 函数重构**（第 985–1157 行）:
   - 引入生产者-消费者模式，使用 `Queue` 作为线程间通信管道
   - **生产者线程 `_crop_worker`**（嵌套函数，第 1008–1066 行）:
     - 与原第一阶段逻辑相同：逐图加载、几何过滤、置信度预过滤、PIL crop、红框绘制
     - 将 `(crop_img, annotation_dict, image_dict)` 三元组放入队列
     - 使用 `try/finally` 确保无论正常结束还是异常都发送 `None` sentinel
     - 跟踪 `fully_processed_ids`（全部框被预过滤的图片）和 `stat_counts`
   - **消费者（主线程）**（第 1072–1157 行）:
     - 以 `timeout=0.2` 轮询队列，积累 batch 后发送给 Qwen
     - 收到 `None` sentinel 时等待生产者线程退出，然后标记 `fully_processed_ids`
     - Qwen 推理期间，生产者线程在后台继续生成下一批 crop，实现 I/O + CPU ↔ GPU 重叠

## 关键设计决策

- **无界队列** (`Queue()`)：避免生产者因队列满而阻塞，确保 `cancel_evt` 能及时响应
- **cancel_evt 支持**：生产者在每张图片和每个框的边界检查 `cancel_evt`，消费者在每次循环迭代检查
- **sentinel 机制**：使用 `None` 作为关闭信号，通过 `try/finally` 确保发送
- **`fully_processed_ids` 处理时机**：在生产者结束后、消费者继续处理剩余 crop 之前标记这些图片为 `review_status=2`
- **统计日志**：最终 `stat_counts["crops"]` 记录实际入队 crop 总数

## 结果

- GPU 在 Qwen 推理时不再等待全部 crop 生成
- CPU 在 crop 生成时无需等待 Qwen 返回
- 接口签名和外部行为完全不变
