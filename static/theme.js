/**
 * VlmAutoLabel — 主题管理（深色/浅色）
 *
 * 三重持久化：服务端 HTTP cookie > document.cookie > localStorage
 * 防止覆盖：所有 CSS 变量以 !important 内联样式写入 <html>，浏览器扩展无法覆盖。
 *
 * 颜色定义在 base.html 内联脚本的 window.VLM_THEMES 中（与 style.css 同步）。
 */
var Theme = (function() {
  'use strict';

  var KEY = 'vlm_theme';

  function _read() {
    var t = 'light';
    try { var m = document.cookie.match(new RegExp('(?:^|;\\s*)' + KEY + '=([^;]*)')); if (m && (m[1] === 'dark' || m[1] === 'light')) t = m[1]; } catch(e) {}
    try { var l = localStorage.getItem(KEY); if (l === 'dark' || l === 'light') t = l; } catch(e) {}
    return t;
  }

  function _write(val) {
    try { localStorage.setItem(KEY, val); } catch(e) { console.warn('[Theme] localStorage 写入失败:', e); }
    try { document.cookie = KEY + '=' + val + ';path=/;max-age=31536000;SameSite=Lax'; } catch(e) { console.warn('[Theme] cookie 写入失败:', e); }
    try { new Image().src = '/api/theme?theme=' + encodeURIComponent(val) + '&_=' + Date.now(); } catch(e) {}
  }

  /** 用 !important 内联样式强制覆盖所有 CSS 变量 */
  function _apply(theme) {
    var colors = window.VLM_THEMES && window.VLM_THEMES[theme];
    if (!colors) {
      // 兜底：如果 window.VLM_THEMES 不可用，靠 data-theme 属性（CSS 处理）
      document.documentElement.setAttribute('data-theme', theme);
      return;
    }
    var root = document.documentElement;
    root.setAttribute('data-theme', theme);
    for (var k in colors) {
      root.style.setProperty(k, colors[k], 'important');
    }
    var m = document.querySelector('meta[name="theme-color"]');
    if (m) m.content = theme === 'dark' ? '#0b1018' : '#f6f8fa';
  }

  function _updateIcon() {
    var btn = document.getElementById('themeToggle');
    if (btn) btn.textContent = _read() === 'dark' ? '🌙' : '☀️';
  }

  function toggle() {
    var next = _read() === 'dark' ? 'light' : 'dark';
    _write(next);
    _apply(next);
    _updateIcon();
  }

  function get() { return _read(); }

  // 初始化：确保内联样式已被应用（内联脚本可能被浏览器扩展中断）
  _apply(_read());
  _updateIcon();

  return { toggle: toggle, get: get };
})();
