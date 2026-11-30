# Changelog Index

| # | Date | File | Summary |
|---|------|------|---------|
| 5 | 2026-07-07 | [005-perf-sql-index.md](005-perf-sql-index.md) | SQL层过滤+LIMIT+索引+批量封面API, 300k图片性能优化 |
| 6 | 2026-07-07 | [007-nms-boxcap-canvas.md](007-nms-boxcap-canvas.md) | NMS过滤+80框上限, Canvas拖拽rAF节流, 代码地图MAP.md |
| 7 | 2026-07-08 | [008-batch-edit-review.md](008-batch-edit-review.md) | 审核批量修改: dirtyBoxes暂存+一起保存, 导航守卫 |
| 8 | 2026-07-08 | [009-nms-quality-fix.md](009-nms-quality-fix.md) | NMS排序+极端框过滤+数据清理脚本 |
| 9 | 2026-07-08 | [010-browse-edit-separate.md](010-browse-edit-separate.md) | 浏览/审核模式分离,Canvas拖拽实时坐标,LA-3B提示词精简 |
| 10 | 2026-07-08 | [011-box-filter-relax.md](011-box-filter-relax.md) | 极端框面积上限0.8→0.95,修复头部特写被误过滤 |
| 11 | 2026-07-08 | [012-savebar-fixed-nav-guard.md](012-savebar-fixed-nav-guard.md) | saveBar固定底部+导航守卫 |
| 12 | 2026-07-08 | [013-qwen-review-no-species.md](013-qwen-review-no-species.md) | Qwen审核去掉物种匹配,只判断框质量 |
| 13 | 2026-07-08 | [014-logging.md](014-logging.md) | 日志系统: logging双输出,替换print/traceback |
| 14 | 2026-07-08 | [015-logging-opt.md](015-logging-opt.md) | 日志优化: 来源定位+噪声抑制+管道进度+错误去重 |
| 15 | 2026-07-08 | [016-error-analysis.md](016-error-analysis.md) | 错误日志分析: KeyError x1根因+刷屏原因+噪声来源 |
| 16 | 2026-07-08 | [017-logging-v2.md](017-logging-v2.md) | 日志v2: 毫秒+行号+批次统计(标注/审核分开) |
| 17 | 2026-07-08 | [018-iou-format-fix.md](018-iou-format-fix.md) | _iou格式不兼容→KeyError x1 根因修复 |
| 18 | 2026-07-08 | [020-drag-fix.md](020-drag-fix.md) | Canvas拖拽修复 |
| 19 | 2026-07-08 | [020-model-path-picker.md](020-model-path-picker.md) | 模型路径运行时指定+系统文件浏览器 |
| 20 | 2026-07-09 | [021-cuda-timeout-recovery.md](021-cuda-timeout-recovery.md) | CUDA 长时间运行超时自动恢复 |
| 21 | 2026-07-09 | [022-qwen-bare-float-fix.md](022-qwen-bare-float-fix.md) | Qwen 审核返回裸浮点数组解析失败修复 |
| 22 | 2026-07-10 | [023-async-crop-pipeline.md](023-async-crop-pipeline.md) | 审核异步 crop 管道: 生产者-消费者, CPU ↔ GPU 重叠 |
| 23 | 2026-07-10 | [024-review-overhaul.md](024-review-overhaul.md) | 审核全面改造: crop/4类分类/几何过滤/置信预过滤 + 6项新功能 + UI优化 |
| 24 | 2026-07-11 | [026-batch-save-review.md](026-batch-save-review.md) | 审核暂存+批量保存/顶部工具栏/图片缩略图 |
| 25 | 2026-07-23 | [027-frontend-optimize.md](027-frontend-optimize.md) | 前端全量优化: CSS/JS提取+模块化+标签页参数面板+响应式+bug修复 |
| 26 | 2026-07-23 | [028-i18n-theme.md](028-i18n-theme.md) | i18n中英文切换+深色/浅色主题切换 |
| 27 | 2026-07-23 | [029-theme-persist-fix.md](029-theme-persist-fix.md) | 深色主题持久化终极修复: 三重存储 + 服务端Set-Cookie + 读取优先级链修正 |
