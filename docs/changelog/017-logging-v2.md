# 017 — 日志系统 v2：行业标准化

**日期**: 2026-07-08
**提交**: `214bbcf`

## 格式

```
时间.毫秒 [级别 ] 文件:行号 函数 | 消息
```

示例输出：
```
07-08 15:22:10.345 [INFO ] app.py:908 _run_pipeline | pid=a3f2c1 管道启动 mode=concurrent gpu=95.0GB
07-08 15:22:15.123 [INFO ] app.py:788 _run_annotation | pid=a3f2c1 标注 batch=#5 imgs=8/8 boxes=23
07-08 15:22:18.456 [INFO ] app.py:887 _run_review | pid=a3f2c1 审核 batch imgs=2 boxes=5 passed=3 rejected=1 pending=1 err=0
```

## 关键日志

| 阶段 | 日志内容 |
|------|---------|
| 管道启动 | pid mode concurrent gpu |
| 标注每批次 | pid batch imgs boxes ok fail |
| 审核每批次 | pid batch imgs boxes passed rejected pending err |
| 批检测失败 | pid error traceback |
| 标注保存失败 | pid image error |
| 管道完成 | pid 共N轮 |
