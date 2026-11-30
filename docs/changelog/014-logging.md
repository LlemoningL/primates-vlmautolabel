# 014 — 日志系统

**日期**: 2026-07-08
**提交**: `9d6f418`

## 问题
系统没有任何日志——错误只通过 print() 输出到控制台，无法追溯历史。

## 修改
- `app.py` 顶部配置 logging: `data/vlm_autolabel.log` + stdout 双输出
- 所有 `print()` → `logger.warning/error`
- 所有 `traceback.print_exc()` → `logger.exception`
- 启动时记录重置的黏连图片数量
- 日志文件加入 `.gitignore`

## 日志格式
```
MM-DD HH:MM:SS [LEVEL] 消息
```

## 日志级别
- WARNING: 单张图片加载/处理失败（不影响整体）
- ERROR: 批检测/审核失败（影响一批图片）
- INFO: 服务启动等关键事件
