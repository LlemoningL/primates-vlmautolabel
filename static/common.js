/**
 * VlmAutoLabel — 公共工具函数
 * 所有页面共享的加载条、Toast、API 封装
 */
var VLM = (function() {
  'use strict';

  // ── 加载条 ──
  function showLoading() {
    var el = document.getElementById('nvLoadingBar');
    if (el) el.classList.add('active');
  }

  function hideLoading() {
    var el = document.getElementById('nvLoadingBar');
    if (el) el.classList.remove('active');
  }

  // ── Toast 通知 ──
  function toast(msg, type) {
    type = type || 'info';
    var c = document.getElementById('toastContainer');
    if (!c) return;
    var el = document.createElement('div');
    el.className = 'toast toast-' + type;
    el.textContent = msg;
    c.appendChild(el);
    setTimeout(function() { el.remove(); }, 3000);
  }

  // ── API 封装（自动处理错误 + toast） ──
  function api(url, options) {
    options = options || {};
    return fetch(url, options).then(function(r) {
      if (!r.ok) {
        return r.text().then(function(t) {
          var msg = t;
          try { var j = JSON.parse(t); if (j.detail) msg = j.detail; } catch(e) {}
          throw new Error(msg);
        });
      }
      var ct = r.headers.get('content-type') || '';
      return ct.indexOf('application/json') >= 0 ? r.json() : r.text();
    });
  }

  // ── 简易防抖 ──
  function debounce(fn, delay) {
    var timer;
    return function() {
      var ctx = this, args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function() { fn.apply(ctx, args); }, delay);
    };
  }

  // ── 格式化 ETA（秒 → 可读字符串） ──
  function formatEta(seconds) {
    if (seconds <= 0) return '--';
    var h = Math.floor(seconds / 3600);
    var m = Math.floor((seconds % 3600) / 60);
    var s = seconds % 60;
    if (h > 0) return h + 'h ' + m + 'm';
    if (m > 0) return m + 'm ' + s + 's';
    return s + 's';
  }

  // ── 格式化数字（千分位） ──
  function formatNum(n) {
    return n != null ? n.toLocaleString() : '0';
  }

  return {
    showLoading: showLoading,
    hideLoading: hideLoading,
    toast: toast,
    api: api,
    debounce: debounce,
    formatEta: formatEta,
    formatNum: formatNum
  };
})();
