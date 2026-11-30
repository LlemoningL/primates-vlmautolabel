# 029 — 深色主题持久化终极修复

## 原因

深色主题切换后，页面跳转/刷新始终恢复为浅色。之前多次尝试（加 cookie 兜底等）均未解决。

## 根因

有三个嵌套的问题：

### Bug 1（原始）：`localStorage.setItem` 静默吞异常

`theme.js` 的 `toggle()` 中，`localStorage.setItem` 被 `try/catch` 静默吞掉所有写失败异常。页面视觉虽然通过 `data-theme` 切换，但值没有真正持久化。

### Bug 2（修复引入）：内联脚本读取时 localStorage 短路了 cookie 回退

内联脚本的读取逻辑 `if(!t)` 在 localStorage 返回任何 truthy 值（包括过时的 `'light'`）时跳过 cookie，导致 cookie 里正确的 `'dark'` 永远读不到。

### Bug 3（终极）：浏览器扩展 `@ali/tongyi-next-theme` 在 DOM 层面覆盖主题

控制台发现阿里通义千问浏览器扩展的皮肤插件在页面注入主题管理代码。它会修改页面的 `data-theme` 或 CSS 变量，导致无论怎么存 localStorage/cookie，扩展都会在加载后把主题改回去。

## 修改

### 防止扩展覆盖：`!important` 内联样式

所有 CSS 变量直接用 `!important` 内联样式写入 `<html>` 元素：

```javascript
root.style.setProperty('--bg-primary', '#0b1018', 'important');
```

内联 `!important` 的 CSS 优先级高于一切（包括浏览器扩展注入的样式），扩展无法覆盖。

### 颜色定义集中化

在 `base.html` 内联脚本中定义 `window.VLM_THEMES` 对象，同时供内联脚本和 `theme.js` 使用，避免颜色值分散。

### 修改文件

| 文件 | 改动 |
|------|------|
| **`app.py`** | 新增 `GET /api/theme` 端点，通过 `resp.set_cookie()` 写入 HTTP `Set-Cookie` header |
| **`static/theme.js`** | 新增 `_apply()` 方法用 `!important` 内联样式写入颜色变量；`toggle()` 和 init 都调用 `_apply()` |
| **`templates/base.html`** | 内联脚本：定义 `window.VLM_THEMES` 颜色映射 → 三层读取主题 → `!important` 内联样式写入 `<html>` → 设置 data-theme |

### 持久化写入链路（toggle 时）

```
toggle()
  ├── ① localStorage.setItem()          → 快速写入
  ├── ② document.cookie = ...           → 同步 JS cookie
  └── ③ new Image().src = /api/theme    → HTTP Set-Cookie（最可靠）
```

### 页面加载读取链路（后序覆盖前序）

```
inline script
  ├── ① {{ request.cookies }}            ← 服务端 HTTP cookie
  ├── ② document.cookie                  ← JS cookie
  ├── ③ localStorage                     ← 可能因 setItem 静默失败而过时
  └── ④ 'light'                          ← 最终默认
```

### 防覆盖机制

```
内联 !important 样式  >>>  浏览器扩展注入的 CSS  >>>  普通 CSS
优先级: 1,0,0,0        无法覆盖              可被扩展覆盖
```

