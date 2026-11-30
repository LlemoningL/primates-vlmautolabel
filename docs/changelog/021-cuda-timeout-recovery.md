# 021 — CUDA 长时间运行超时自动恢复

**日期**: 2026-07-09

## 问题
长时间运行后 `qwen_review_batch` 报 `cudaErrorLaunchTimeout`，GPU 看门狗杀死超时内核。原因是并发模式下两个模型共存，显存碎片/内核队列积累导致启动超时。

## 修复
- `inference.py` `la_detect`: 捕获 `RuntimeError`（CUDA 超时），`empty_cache` + `synchronize` 后重试一次
- `inference.py` `qwen_review_batch`: 同上机制，二次失败则 `unload_qwen()` 彻底恢复 GPU 状态
- 加 `logger = logging.getLogger("vlm")` 支持日志输出
