# 026 — 审核暂存+批量保存/顶部工具栏/图片缩略图

**日期**: 2026-07-11

## 改动

### 审核流程重设计
- 所有审核操作(通过/拒绝/删除/拖拽修改)先暂存前端 `pendingActions`
- 点「💾 保存」后批量写入数据库 (`POST /api/annotations/batch-save`)
- 未保存操作存 `sessionStorage`，翻页/刷新不丢
- `beforeunload` + 导航未保存警告

### 顶部工具栏
- 合并 nav-bar + save-bar 到顶部工具栏
- ← → 导航 · 框进度 · 未保存计数 · 💾保存 · ↺放弃 · 🏁完成
- 队列导航基于 sessionStorage 缓存的快照，不依赖实时 DB 查询
- 非队列模式 fallback 到服务端渲染的 prev_id/next_id

### 性能优化
- `/api/images/{id}/file?max_size=N` 支持服务端动态 resize
- 审核页加载 1200px 缩略图替代原始 4K 图片
- 封面图/队列缩略图用 400px

### 涉及文件
- `app.py`: batch-save API、max_size 图片服务
- `templates/review.html`: 顶部工具栏、pendingActions、sessionStorage 持久化
- `templates/project.html`: 封面图 max_size=400
- `templates/review_queue.html`: 缩略图 max_size=400
