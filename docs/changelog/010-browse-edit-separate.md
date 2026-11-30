# 010 — 浏览/审核模式完全分离 + Canvas 拖拽修复 + LA-3B 提示词优化

**日期**: 2026-07-08
**提交**: `56e2f04`, `d18076c`

## 问题
1. 文件夹卡片点进后有时进浏览模式、有时进审核队列——行为不一致
2. Canvas 拖拽框体"到处乱飞"——滚动页面后坐标偏移
3. LA-3B 标注提示词太长(140+ tokens)，3B 模型处理不了复杂指令
4. 浏览模式下仍显示 pass/reject/delete 按钮，用户可能误操作

## 修改

### 文件夹卡片 (project.html L407-412, L452-458)
- 全部卡片统一链接到浏览模式 `/review/{id}?folder=X`
- `loadAllCovers` 去掉 `if (f.pending === 0)` 条件，全部更新 href
- 审核队列入口仅通过顶部"待审核"按钮

### Canvas 拖拽 (review.html L326-328)
- `getCanvasCoords`: `getBoundingClientRect` 从 resizeCanvas 时的缓存改为每次实时获取
- `hitTestHandle`: 同样改为实时获取图片尺寸
- 根因：页面滚动后 `_imgRect/_wrapRect` 缓存的坐标已过期

### 浏览/审核模式分离 (review.html L121-125, L347-348)
- 新增 `EDIT_MODE` 变量，由后端 `queue_src == 'queue'` 注入
- 浏览模式：隐藏 pass/reject/delete 按钮，禁用 Canvas 拖拽
- 审核模式：保留完整编辑功能

### LA-3B 提示词 (inference.py L38-40)
- 从 140+ tokens 精简为 5 词: `"Detect the {target}"`
- 装配后: `"Detect the primate head."` — 3B 模型最佳长度
- target 建议从 "head" 改为 "primate head"
