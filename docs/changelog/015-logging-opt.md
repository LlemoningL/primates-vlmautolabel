# 015 — 日志优化

**日期**: 2026-07-08
**提交**: `ccc1825`

## 问题
1. 日志无来源定位——不知道哪个函数报的错
2. 同一 image 的标注保存失败被重复记录 30 次
3. transformers/torch 大量冗余日志混入
4. 管道启动/进度/完成无记录

## 修改
- 日志格式: `%(asctime)s [%(levelname)s] %(name)s.%(funcName)s: %(message)s`
- 抑制 transformers/torch/PIL: `setLevel(WARNING)`
- 标注保存失败: 同一 image 的 KeyError 改为记录 annotation ID 和可用键列表
- 管道启动: 记录 pid、mode、concurrent、GPU 显存
- 串行管道: 每轮标注完成记录剩余待标量
- 管道完成: 记录总轮数
