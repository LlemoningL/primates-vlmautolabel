# 027 — 前端全量优化：CSS/JS 提取 + 模块化 + UX 改进

**日期**: 2026-07-23  
**类型**: 重构 + 优化

## 变更原因

前端代码全部内联在 Jinja2 模板中（project.html ~340行 JS, review.html ~370行 JS），随着功能增长变得难以维护。CSS 也全量嵌入 base.html，不支持浏览器缓存。

## 变更内容

### 1. CSS 提取 → `static/style.css` (~450行)

- 合并 base.html (设计系统) + project.html (仪表盘) + review.html (审核工作台) 所有样式
- 按功能区组织（20+ 个 section），统一用注释分隔
- 新增样式：
  - `.vlm-tabs` / `.vlm-tab` — 标签页组件（参数面板使用）
  - `.search-bar` — 搜索框（之前依赖内联 style）
  - `.review-toolbar` — 审核顶部工具栏（替代 card+内联 flex）
  - `.queue-grid` / `.queue-card` — 审核队列缩略图网格
  - `.toolbar-saved` — 保存成功闪烁动画
  - 响应式断点：900px（review 垂直布局）、600px（stat 2列、container 紧凑）

### 2. JS 模块化 → 3 个静态文件

| 文件 | 行数 | 职责 |
|------|------|------|
| `static/common.js` | ~70 | VLM 命名空间：showLoading/hideLoading/toast/api/debounce/formatEta/formatNum |
| `static/project.js` | ~230 | 仪表盘：智能按钮、轮询、参数编辑、文件夹网格分页、置信度分布 |
| `static/review.js` | ~330 | 审核工作台：Canvas 绘制、拖拽改框、批量暂存、键盘快捷键、断点续审 |

**数据注入模式**：模板负责注入 `window.__PROJECT__` / `window.__REVIEW__` JSON 数据，静态 JS 从 `window` 读取，解耦 Jinja2 模板和 JS 逻辑。

### 3. 后端变更 (`app.py`)

- 新增 `from fastapi.staticfiles import StaticFiles`
- 新增 `app.mount("/static", StaticFiles(...))` — 静态文件路由

### 4. UX 改进

- **参数编辑面板标签页化**："基础参数"（7个字段）/ "提示词"（2个 textarea），不再一次展开长表单
- **审核队列进度条**：顶部工具栏新增 mini 进度条（`#queueProgressFill`），基于 NAV_LIST 显示当前位置
- **保存成功动画**：保存按钮触发绿色脉冲 (`toolbar-saved` 动画)
- **导航守卫增强**：离开当前审核图片时检查未保存修改，提示确认
- **数字千分位格式化**：统计卡片数字支持 `VLM.formatNum()`
- **移动端响应式**：审核页 ≤900px 垂直堆叠，统计卡片 ≤600px 双列

### 5. Bug 修复

- 修复 `review.js` 中 DOM 绑定在 `loadPendingFromStorage()` 之后导致刷新时暂存状态不反映在侧边栏的问题（移动 DOM 绑定到 restore 之前）
- 修复 `dirtyBoxes` 拖拽后未同步到 sessionStorage（添加 `savePendingToStorage()` 调用）
- 修复离开审核页时 sessionStorage 残留（finishReview 时清理）

## 文件清单

| 文件 | 操作 | 变更量 |
|------|------|--------|
| `static/style.css` | 新建 | +450 行 |
| `static/common.js` | 新建 | +70 行 |
| `static/project.js` | 新建 | +230 行 |
| `static/review.js` | 新建 | +330 行 |
| `app.py` | 修改 | +2 行 (import + mount) |
| `templates/base.html` | 重写 | -360 行 CSS, +2 行 link |
| `templates/index.html` | 修改 | 内联 JS 改用 VLM 命名空间 |
| `templates/project.html` | 重写 | -340 行 JS, +15 行数据注入, 新增标签页 |
| `templates/review.html` | 重写 | -370 行 JS, +30 行数据注入, 新增进度条 |
| `templates/review_queue.html` | 修改 | 使用 queue-grid CSS 类 |

## 兼容性

- 无破坏性 API 变更
- 前端行为与优化前完全一致
- 浏览器缓存：style.css 和 .js 文件现在可被浏览器缓存（304 Not Modified）
