# 028 — i18n 国际化 + 主题切换（深色/浅色）

**日期**: 2026-07-23
**类型**: 新功能

## 变更原因

系统此前仅有中文 UI 和单一暗色主题。用户需要中英文语言切换和浅色/深色背景切换功能。

## 变更内容

### 1. 新增 `static/i18n.js` (~280 行)

国际化引擎，采用 `data-i18n` 属性驱动 DOM 翻译：
- **词库**：中英文各 ~120 个翻译键，覆盖导航、按钮、标签、状态、提示信息
- **API**：`I18N.t(key)` 获取翻译、`I18N.setLang(lang)` 切换语言、`I18N.translateDOM()` 重绘 DOM
- **属性驱动**：`data-i18n`（文本）、`data-i18n-ph`（placeholder）、`data-i18n-title`（title）、`data-i18n-dyn`（动态拼接）
- **持久化**：语言选择存入 `localStorage`

### 2. 新增 `static/theme.js` (~35 行)

主题管理模块：
- **API**：`Theme.toggle()` 切换主题、`Theme.get()` 获取当前主题
- **持久化**：主题选择存入 `localStorage`
- **meta 同步**：切换主题时更新 `<meta name="theme-color">`

### 3. `static/style.css` 新增浅色主题

`[data-theme="light"]` 选择器下覆盖 CSS 变量：
- 背景色系：白/灰 (`#fff` → `#f6f8fa` → `#eaeef2`)
- 文字色系：深灰 (`#1f2328` → `#656d76`)
- 强调色：蓝色 (`#0969da`)
- 语义色：绿/红/黄调整为浅色背景下可读的饱和度

### 4. `templates/base.html` 新增主题/语言切换器

Header 导航栏右侧新增：
- 🌙/☀️ 主题切换按钮
- 中/EN 语言切换按钮（激活态高亮）

### 5. 所有模板 + JS 文件的 i18n 适配

| 文件 | 变更 |
|------|------|
| `templates/index.html` | 所有 label/button/placeholder/hint 添加 `data-i18n` |
| `templates/project.html` | 统计卡片/参数标签/按钮添加 `data-i18n` |
| `static/project.js` | `updateActionBar`/`pollStatus`/toast 消息等使用 `I18N.t()` |
| `static/review.js` | 所有 confirm/toast/提示文本使用 `I18N.t()` |
| `templates/review.html` | 工具栏/图例/快捷键/队列页添加 `data-i18n` |

### 6. Header 样式优化

新增 `.btn-header`、`.lang-btn`、`.header-sep` 样式。

## 文件清单

| 文件 | 操作 |
|------|------|
| `static/i18n.js` | 新建 |
| `static/theme.js` | 新建 |
| `static/style.css` | 修改 (+30 行浅色主题) |
| `templates/base.html` | 修改 (header 切换器 + i18n/theme 脚本) |
| `templates/index.html` | 修改 (data-i18n 属性) |
| `templates/project.html` | 修改 (data-i18n 属性) |
| `templates/review.html` | 修改 (data-i18n 属性) |
| `static/project.js` | 修改 (I18N.t() 替换硬编码) |
| `static/review.js` | 修改 (I18N.t() 替换硬编码) |
