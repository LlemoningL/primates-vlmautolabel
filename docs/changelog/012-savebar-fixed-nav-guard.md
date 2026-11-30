# 012 — saveBar 固定底部定位 + 导航守卫 + CLAUDE.md 文档规则

**日期**: 2026-07-08
**提交**: `06da061`

## 问题
1. saveBar 在 image-area 内部，visible 切换改变布局高度 → Canvas 坐标偏移 → 框体乱飞
2. 未保存修改时点上一张/下一张无提示，直接丢失修改
3. CLAUDE.md 没有文档记录的要求，跨会话不生效

## 修改

### review.html — saveBar 移出图片区域
- 从 image-area 内移到 .review-layout 外面，`.container` 里面
- CSS: `position: fixed; bottom: 0; transform: translateY(100%)` — 完全脱离布局流
- visible 时 `transform: translateY(0)` 滑动出现，不影响任何元素的坐标

### review.html — 导航守卫
- `[data-nav]` 按钮添加 click 拦截器
- 有未保存修改时弹 `confirm()` 确认
- 确认后调用 `discardAllModify()` 再导航
- 配合 `beforeunload` 守卫覆盖页面关闭场景

### CLAUDE.md — 规则 2
- 每次修改必须创建 `.changelog/{编号}-{简述}.md`
- 记录: 原因、位置、方法、结果
- 更新 `INDEX.md` 索引
- `MAP.md` 随接口/文件变更同步更新
