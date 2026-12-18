/**
 * VlmAutoLabel — 审核工作台 JS
 * 依赖: window.__REVIEW__ 数据注入, VLM 公共工具
 *
 * 功能: Canvas 框叠加层 / 拖拽改框 / 批量暂存 / 键盘快捷键 / 断点续审
 */
(function() {
  'use strict';

  var R = window.__REVIEW__;
  if (!R) { console.error('review.js: 缺少 __REVIEW__ 数据'); return; }

  // ═══ 数据 ═══
  var annotations = R.annotations.map(function(a) {
    a._el = null;
    return a;
  });
  var STATUS_COLORS = {0:'#9e9e9e',1:'#2196f3',2:'#4caf50',3:'#f44336',4:'#ff9800',5:'#4caf50',6:'#f44336',7:'#9c27b0'};
  var STATUS_NAME_KEYS = {0:'status.pending_label',1:'status.auto_labeled',2:'status.auto_passed',3:'status.auto_rejected',4:'status.pending_human',5:'status.human_passed',6:'status.human_rejected',7:'status.human_modified'};
  function statusName(code) { return I18N.t(STATUS_NAME_KEYS[code] || 'status.pending_label'); }

  // 判定原因 (035 judge_detail): geo/conf/qwen → 短标签。
  // 人工判定态 (5/6/7) 不显示自动原因 (人工决定已覆盖; 原始明细仍留在库里可审计)
  function judgeReason(a) {
    if (!a || a.status >= 5) return '';
    var jd = a.judge_detail;
    if (!jd) return '';
    if (typeof jd === 'string') { try { jd = JSON.parse(jd); } catch (e) { return ''; } }
    if (!jd || !jd.source) return '';
    if (jd.source === 'geo') {
      var rule = jd.rule === 'aspect' ? I18N.t('review.reason_aspect')
               : jd.rule === 'edge' ? I18N.t('review.reason_edge')
               : jd.rule === 'degenerate' ? I18N.t('review.reason_degenerate')
               : '';
      return I18N.t('review.reason_geo') + (rule ? '·' + rule : '') + (jd.value != null ? '(' + jd.value + ')' : '');
    }
    if (jd.source === 'conf') return I18N.t('review.reason_conf');
    if (jd.source === 'qwen') {
      return I18N.t('review.reason_qwen') + (jd.q1 ? '·q1=' + jd.q1 : '');
    }
    return '';
  }

  // 侧边栏框条目的 meta 文本 (统一渲染: 图标 + 状态 + 原因)
  function metaText(a) {
    var s = (a.source === 1 ? '✋ ' : '🤖 ') + statusName(a.status);
    var rz = judgeReason(a);
    if (rz) s += ' · ' + rz;
    return s;
  }
  var selectedId = null;
  var dirtyBoxes = {};        // {aid: [x1,y1,x2,y2]} — 拖拽修改暂存
  var pendingActions = {};    // {aid: {action:'pass'|'reject'|'delete'|'modify'}}
  var HANDLE_SIZE = 8;

  var PID      = R.pid;
  var IMAGE_ID = R.imageId;
  // 040-M2: 存储写入容错 — 配额满(超大队列)时静默降级为内存态, 不中断脚本
  function safeStore(store, k, v) {
    try { store.setItem(k, v); } catch (e) { /* quota/full — 降级内存态 */ }
  }
  var CANVAS   = document.getElementById('overlayCanvas');
  var CTX      = CANVAS ? CANVAS.getContext('2d') : null;

  // ═══ 导航列表（客户端缓存队列快照，永不覆盖） ═══
  // 036: 缓存键按浏览上下文隔离 (qnav2_{pid}_{context}) — 不同状态筛选/文件夹
  // 各自一份快照, 互不污染; 同一上下文内仍永不覆盖 (保留"队列缩短"问题的原修复)。
  // 旧版单一键 qnav_{pid} 废弃 (跨上下文污染即错乱根源), 自然失效无需迁移。
  var NAV_KEY = 'qnav2_' + PID + '_' + (R.navContext || 'all');
  var NAV_LIST = [];
  (function() {
    var cached = sessionStorage.getItem(NAV_KEY);
    if (cached) {
      try { NAV_LIST = JSON.parse(cached); } catch(e) {}
    }
    if (NAV_LIST.length === 0 && R.queueNavJson && R.queueNavJson.length > 0) {
      NAV_LIST = R.queueNavJson;
      safeStore(sessionStorage, NAV_KEY, JSON.stringify(NAV_LIST));
    }
  })();

  // ═══ DOM 绑定（必须在 restore 之前，确保 _el 可用） ═══
  for (var i = 0; i < annotations.length; i++) {
    annotations[i]._el = document.querySelector('.box-item[data-id="' + annotations[i].id + '"]');
    // 初始渲染补上判定原因 (035)
    if (annotations[i]._el) {
      var _meta = annotations[i]._el.querySelector('.box-meta');
      if (_meta) _meta.textContent = metaText(annotations[i]);
    }
  }

  // 恢复上次暂存（DOM 已绑定，可正确恢复 UI 状态）
  loadPendingFromStorage();

  // 基于 NAV_LIST 显示序号
  if (NAV_LIST.length > 0) {
    var curIdx = NAV_LIST.indexOf(IMAGE_ID);
    var navIdx = document.getElementById('navIdx');
    var navTotal = document.getElementById('navTotal');
    if (navIdx) navIdx.textContent = curIdx >= 0 ? curIdx + 1 : '?';
    if (navTotal) navTotal.textContent = NAV_LIST.length;
    // 更新队列进度条
    var qpFill = document.getElementById('queueProgressFill');
    if (qpFill && curIdx >= 0) {
      var pct = ((curIdx + 1) / NAV_LIST.length * 100).toFixed(0);
      qpFill.style.width = pct + '%';
    }
  }

  function serverNavUrl(id) {
    if (!id) return null;
    var qs = R.navQuery ? '?' + R.navQuery : '';
    return '/project/' + PID + '/review/' + id + qs;
  }

  function navPrev() {
    var url = serverNavUrl(R.prevId);
    if (NAV_LIST.length > 0) {
      var idx = NAV_LIST.indexOf(IMAGE_ID);
      // 036: 跟随当前上下文 (navQuery), 不再硬编码 queue=1
      if (idx > 0) url = serverNavUrl(NAV_LIST[idx - 1]);
    }
    if (url && hasUnsaved()) {
      if (!confirm(I18N.t('review.confirm_leave'))) return;
    }
    if (url) window.location.href = url;
  }

  function navNext() {
    var url = serverNavUrl(R.nextId);
    if (NAV_LIST.length > 0) {
      var idx = NAV_LIST.indexOf(IMAGE_ID);
      // 036: 跟随当前上下文 (navQuery), 不再硬编码 queue=1
      if (idx >= 0 && idx < NAV_LIST.length - 1) url = serverNavUrl(NAV_LIST[idx + 1]);
    }
    if (url && hasUnsaved()) {
      if (!confirm(I18N.t('review.confirm_leave'))) return;
    }
    if (url) window.location.href = url;
  }

  // ═══ Canvas 绘制 ═══

  function resizeCanvas() {
    var img = document.getElementById('mainImage');
    var wrap = document.getElementById('imgWrap');
    if (!img || !wrap || !CANVAS) return;
    var rect = img.getBoundingClientRect(), wrect = wrap.getBoundingClientRect();
    var dpr = window.devicePixelRatio || 1;
    CANVAS.width = wrect.width * dpr;
    CANVAS.height = wrect.height * dpr;
    CANVAS.style.width = wrect.width + 'px';
    CANVAS.style.height = wrect.height + 'px';
    CTX.setTransform(dpr, 0, 0, dpr, 0, 0);
    window._imgRect = rect;
    window._wrapRect = wrect;
    drawBoxes();
  }

  function getSelected() {
    for (var i = 0; i < annotations.length; i++) {
      if (annotations[i].id === selectedId) return annotations[i];
    }
    return null;
  }

  function drawBoxes() {
    var ir = window._imgRect, wr = window._wrapRect;
    if (!ir || !wr || !CTX) return;
    CTX.clearRect(0, 0, CANVAS.width, CANVAS.height);
    var ox = ir.left - wr.left, oy = ir.top - wr.top;
    var dpr = window.devicePixelRatio || 1;
    for (var i = 0; i < annotations.length; i++) {
      var a = annotations[i];
      if (!a || !a.bbox) continue;
      var x = a.bbox[0] * ir.width + ox, y = a.bbox[1] * ir.height + oy;
      var w = (a.bbox[2] - a.bbox[0]) * ir.width, h = (a.bbox[3] - a.bbox[1]) * ir.height;
      var color = STATUS_COLORS[a.status] || '#9e9e9e';
      var isHuman = a.source === 1 || a.status >= 5;
      var isSelected = a.id === selectedId;

      CTX.strokeStyle = color; CTX.lineWidth = isSelected ? 2.5 : 1.5;
      if (isHuman) CTX.setLineDash([6, 3]); else CTX.setLineDash([]);
      CTX.strokeRect(x, y, w, h);

      // 状态标签 (+ 判定原因, 035)
      CTX.fillStyle = color;
      CTX.font = (10 * dpr) + 'px sans-serif';
      var rz = judgeReason(a);
      var label = statusName(a.status) || '';
      if (rz) label += ' · ' + rz;
      var lx = x + 3, ly = y - 4 > 12 ? y - 4 : y + 13;
      CTX.fillText(label, lx, ly);

      // 选中框的拖拽手柄
      if (isSelected) {
        CTX.setLineDash([]); CTX.fillStyle = color;
        var cs = HANDLE_SIZE;
        [
          [x-cs/2, y-cs/2], [x+w-cs/2, y-cs/2],
          [x-cs/2, y+h-cs/2], [x+w-cs/2, y+h-cs/2]
        ].forEach(function(c) {
          CTX.fillRect(c[0], c[1], cs, cs);
        });
      }
    }
  }

  var imgEl = document.getElementById('mainImage');
  if (imgEl) {
    imgEl.onload = resizeCanvas;
    if (imgEl.complete) resizeCanvas();
  }
  window.addEventListener('resize', resizeCanvas);

  // ═══ 选择 ═══

  function selectBox(id) {
    selectedId = id;
    var items = document.querySelectorAll('.box-item');
    for (var i = 0; i < items.length; i++) {
      items[i].classList.toggle('selected', items[i].getAttribute('data-id') === id);
    }
    drawBoxes();
  }

  // ═══ UI 更新 ═══

  function updateAnnotationUI(aid, newStatus, newSource) {
    for (var i = 0; i < annotations.length; i++) {
      if (annotations[i].id === aid) {
        annotations[i].status = newStatus;
        if (newSource !== undefined) annotations[i].source = newSource;
        var el = annotations[i]._el;
        if (el) {
          el.setAttribute('data-status', newStatus);
          if (newSource !== undefined) el.setAttribute('data-source', newSource);
          var color = STATUS_COLORS[newStatus];
          var boxColor = el.querySelector('.box-color');
          if (boxColor) {
            boxColor.style.background = (newStatus === 5 || newStatus === 7) ? 'transparent' : color;
            boxColor.style.border = (newStatus === 5 || newStatus === 7) ? '2px dashed ' + color : 'none';
          }
          var meta = el.querySelector('.box-meta');
          if (meta) {
            meta.textContent = metaText({ source: newSource !== undefined ? newSource : annotations[i].source, status: newStatus });
          }
        }
        break;
      }
    }
    drawBoxes();
  }

  function removeAnnotationUI(aid) {
    for (var i = 0; i < annotations.length; i++) {
      if (annotations[i].id === aid) {
        var el = annotations[i]._el;
        if (el) el.remove();
        annotations.splice(i, 1);
        break;
      }
    }
    if (selectedId === aid) selectedId = null;
    drawBoxes();
  }

  function hasUnsaved() {
    return Object.keys(pendingActions).length > 0 || Object.keys(dirtyBoxes).length > 0;
  }

  function updateTopBar() {
    var cnt = Object.keys(pendingActions).length;
    var el = document.getElementById('unsavedBadge');
    var saveBtn = document.getElementById('saveAllBtn');
    var discBtn = document.getElementById('discardBtn');
    if (cnt > 0) {
      if (el) { el.textContent = I18N.t('review.unsaved') + cnt; el.classList.remove('hidden'); }
      if (saveBtn) saveBtn.disabled = false;
      if (discBtn) discBtn.disabled = false;
    } else {
      if (el) el.classList.add('hidden');
      if (saveBtn) saveBtn.disabled = true;
      if (discBtn) discBtn.disabled = true;
    }
    // 框进度
    var totalBoxes = annotations.length;
    var doneBoxes = 0;
    for (var i = 0; i < annotations.length; i++) {
      if (pendingActions[annotations[i].id] || annotations[i].status !== 4) doneBoxes++;
    }
    var bp = document.getElementById('boxProgress');
    if (bp) bp.textContent = I18N.t('review.box_progress') + doneBoxes + '/' + totalBoxes;

    // 全部完成提示: 待审框全部处理完毕时显示
    var allDone = document.getElementById('allDoneHint');
    if (allDone) {
      var pendingCount = annotations.filter(function(a){ return a.status === 4 && !pendingActions[a.id]; }).length;
      allDone.classList.toggle('hidden', pendingCount > 0);
    }
  }

  // ═══ 暂存持久化 ═══

  function savePendingToStorage() {
    safeStore(sessionStorage, 'qact_' + PID, JSON.stringify(pendingActions));
    safeStore(sessionStorage, 'qbox_' + PID, JSON.stringify(dirtyBoxes));
  }

  function loadPendingFromStorage() {
    try {
      var raw = sessionStorage.getItem('qact_' + PID);
      if (raw) pendingActions = JSON.parse(raw);
      var raw2 = sessionStorage.getItem('qbox_' + PID);
      if (raw2) dirtyBoxes = JSON.parse(raw2);
    } catch(e) {}

    // 清理不存在的 annotation
    var ids = annotations.map(function(a){ return a.id; });
    Object.keys(pendingActions).forEach(function(key) {
      if (ids.indexOf(key) < 0) delete pendingActions[key];
    });
    Object.keys(dirtyBoxes).forEach(function(key) {
      if (ids.indexOf(key) < 0) delete dirtyBoxes[key];
    });

    // 恢复 UI 状态
    Object.keys(pendingActions).forEach(function(key) {
      var act = pendingActions[key];
      if (act.action === 'pass') updateAnnotationUI(key, 5, 1);
      else if (act.action === 'reject') updateAnnotationUI(key, 6, 1);
      else if (act.action === 'delete') {
        var idx = annotations.map(function(a){ return a.id; }).indexOf(key);
        if (idx >= 0) {
          if (annotations[idx]._el) annotations[idx]._el.remove();
          annotations.splice(idx, 1);
        }
      }
    });

    // 恢复拖拽修改的坐标
    Object.keys(dirtyBoxes).forEach(function(key) {
      var ann = annotations.find(function(a){ return a.id === key; });
      if (ann) ann.bbox = dirtyBoxes[key].slice();
    });

    updateTopBar();
  }

  // ═══ 框操作 ═══

  function passBox(id) {
    pendingActions[id] = {action:'pass'};
    updateAnnotationUI(id, 5, 1);
    updateTopBar();
    savePendingToStorage();
  }

  function rejectBox(id) {
    pendingActions[id] = {action:'reject'};
    updateAnnotationUI(id, 6, 1);
    updateTopBar();
    savePendingToStorage();
  }

  function delBox(id) {
    if (!confirm(I18N.t('review.confirm_delete_box'))) return;
    pendingActions[id] = {action:'delete'};
    removeAnnotationUI(id);
    updateTopBar();
    savePendingToStorage();
  }

  async function saveAll() {
    VLM.showLoading();
    var items = [];

    // 合并 pendingActions
    Object.keys(pendingActions).forEach(function(aid) {
      var act = pendingActions[aid];
      var item = {id: aid, action: act.action};
      if (act.action === 'modify') {
        item.x1 = act.x1; item.y1 = act.y1;
        item.x2 = act.x2; item.y2 = act.y2;
      }
      items.push(item);
    });

    // 合并 dirtyBoxes
    Object.keys(dirtyBoxes).forEach(function(aid) {
      if (pendingActions[aid] && pendingActions[aid].action === 'delete') return;
      var bbox = dirtyBoxes[aid];
      items.push({id: aid, action: 'modify', x1: bbox[0], y1: bbox[1], x2: bbox[2], y2: bbox[3]});
    });

    if (!items.length) { VLM.hideLoading(); return; }

    var fd = new FormData();
    fd.append('actions', JSON.stringify(items));
    try {
      var r = await fetch('/api/annotations/batch-save', {method:'POST', body:fd});
      var d = await r.json();
      pendingActions = {};
      dirtyBoxes = {};
      sessionStorage.removeItem('qact_' + PID);
      sessionStorage.removeItem('qbox_' + PID);
      updateTopBar();
      VLM.hideLoading();

      // 保存成功动画
      var tb = document.querySelector('.review-toolbar');
      if (tb) { tb.classList.add('toolbar-saved'); setTimeout(function(){ tb.classList.remove('toolbar-saved'); }, 500); }
      VLM.toast(I18N.t('review.saved') + d.saved + I18N.t('review.saved_unit'), 'success');
    } catch(e) {
      VLM.hideLoading();
      VLM.toast(I18N.t('review.save_failed') + e.message, 'error');
    }
  }

  function discardAll() {
    if (!confirm(I18N.t('review.confirm_discard'))) return;
    pendingActions = {};
    dirtyBoxes = {};
    sessionStorage.removeItem('qact_' + PID);
    sessionStorage.removeItem('qbox_' + PID);
    location.reload();
  }

  function finishReview() {
    if (hasUnsaved()) {
      if (!confirm(I18N.t('review.confirm_quit'))) return;
    }
    // 清理当前项目的 sessionStorage
    sessionStorage.removeItem('qact_' + PID);
    sessionStorage.removeItem('qbox_' + PID);
    window.location.href = '/project/' + PID;
  }

  // ═══ 拖拽修改 ═══

  var drag = {active:false, mode:null, startX:0, startY:0};

  function getCanvasCoords(e) {
    var img = document.getElementById('mainImage');
    var wrap = document.getElementById('imgWrap');
    if (!img || !wrap) return null;
    var ir = img.getBoundingClientRect(), wr = wrap.getBoundingClientRect();
    var ox = ir.left - wr.left, oy = ir.top - wr.top;
    var nx = (e.clientX - wr.left - ox) / ir.width;
    var ny = (e.clientY - wr.top - oy) / ir.height;
    return [Math.max(0, Math.min(1, nx)), Math.max(0, Math.min(1, ny))];
  }

  function hitTestHandle(sel, nx, ny) {
    var img = document.getElementById('mainImage');
    if (!img) return null;
    var ir = img.getBoundingClientRect();
    var tol = HANDLE_SIZE / (ir.width || 400);
    var b = sel.bbox;
    var corners = [[b[0],b[1],'tl'],[b[2],b[1],'tr'],[b[0],b[3],'bl'],[b[2],b[3],'br']];
    for (var i = 0; i < corners.length; i++) {
      if (Math.abs(nx - corners[i][0]) < tol && Math.abs(ny - corners[i][1]) < tol) return corners[i][2];
    }
    if (nx > b[0] && nx < b[2] && ny > b[1] && ny < b[3]) return 'move';
    return null;
  }

  var EDIT_MODE = R.editMode;

  if (CANVAS) {
    CANVAS.addEventListener('mousedown', function(e) {
      if (!EDIT_MODE) return;
      var nc = getCanvasCoords(e); if (!nc) return;
      if (addBoxMode) { addBoxStart = nc; return; }
      var sel = getSelected();
      if (sel) {
        var mode = hitTestHandle(sel, nc[0], nc[1]);
        if (mode) {
          drag.active = true; drag.mode = mode;
          drag.startX = nc[0]; drag.startY = nc[1];
          if (!dirtyBoxes[sel.id]) dirtyBoxes[sel.id] = sel.bbox.slice();
          return;
        }
      }
      for (var i = annotations.length - 1; i >= 0; i--) {
        var b = annotations[i].bbox;
        if (nc[0] >= b[0] && nc[0] <= b[2] && nc[1] >= b[1] && nc[1] <= b[3]) {
          selectBox(annotations[i].id); return;
        }
      }
      selectBox(null);
    });

    var _drawPending = false;
    function scheduleDraw() {
      if (!_drawPending) { _drawPending = true; requestAnimationFrame(function(){ _drawPending = false; drawBoxes(); }); }
    }

    CANVAS.addEventListener('mousemove', function(e) {
      var nc = getCanvasCoords(e); if (!nc || !CTX) return;
      // 添加框：绘制临时矩形
      if (addBoxMode && addBoxStart) {
        drawBoxes();
        var ir = window._imgRect, wr = window._wrapRect;
        var ox = ir.left - wr.left, oy = ir.top - wr.top;
        CTX.strokeStyle = '#ff0000'; CTX.lineWidth = 2; CTX.setLineDash([4, 4]);
        var sx = addBoxStart[0] * ir.width + ox, sy = addBoxStart[1] * ir.height + oy;
        var ex = nc[0] * ir.width + ox, ey = nc[1] * ir.height + oy;
        CTX.strokeRect(Math.min(sx,ex), Math.min(sy,ey), Math.abs(ex-sx), Math.abs(ey-sy));
        CTX.setLineDash([]);
        return;
      }
      if (drag.active) {
        var sel = getSelected(); if (!sel) return;
        if (drag.mode === 'move') {
          var dx = nc[0] - drag.startX, dy = nc[1] - drag.startY;
          var bw = sel.bbox[2] - sel.bbox[0], bh = sel.bbox[3] - sel.bbox[1];
          var nx = Math.max(0, Math.min(1 - bw, sel.bbox[0] + dx));
          var ny = Math.max(0, Math.min(1 - bh, sel.bbox[1] + dy));
          sel.bbox = [nx, ny, nx + bw, ny + bh];
          drag.startX = nc[0]; drag.startY = nc[1];
        } else {
          var b = sel.bbox;
          if (drag.mode === 'tl') { b[0] = nc[0]; b[1] = nc[1]; }
          else if (drag.mode === 'tr') { b[2] = nc[0]; b[1] = nc[1]; }
          else if (drag.mode === 'bl') { b[0] = nc[0]; b[3] = nc[1]; }
          else if (drag.mode === 'br') { b[2] = nc[0]; b[3] = nc[1]; }
          for (var j = 0; j < 4; j++) sel.bbox[j] = Math.max(0, Math.min(1, sel.bbox[j]));
          drag.startX = nc[0]; drag.startY = nc[1];
        }
        scheduleDraw();
        dirtyBoxes[sel.id] = sel.bbox.slice();
        updateTopBar();
        var el = sel._el;
        if (el) el.setAttribute('data-box', JSON.stringify(sel.bbox));
        return;
      }
      // 光标样式
      var selH = getSelected();
      if (selH && hitTestHandle(selH, nc[0], nc[1])) {
        CANVAS.style.cursor = hitTestHandle(selH, nc[0], nc[1]) === 'move' ? 'move' : 'nesw-resize';
      } else {
        CANVAS.style.cursor = 'crosshair';
      }
    });

    CANVAS.addEventListener('mouseup', function(e) {
      if (addBoxMode && addBoxStart) {
        var nc = getCanvasCoords(e); if (!nc) { addBoxStart = null; return; }
        var x1 = Math.min(addBoxStart[0], nc[0]), y1 = Math.min(addBoxStart[1], nc[1]);
        var x2 = Math.max(addBoxStart[0], nc[0]), y2 = Math.max(addBoxStart[1], nc[1]);
        addBoxStart = null;
        if ((x2-x1) * (y2-y1) < 0.001) { drawBoxes(); return; }
        var cls = prompt(I18N.t('review.new_class_prompt'), annotations.length > 0 ? annotations[0].class_name : '');
        if (!cls) { drawBoxes(); return; }
        var fd = new FormData();
        fd.append('class_name', cls); fd.append('x1', x1); fd.append('y1', y1);
        fd.append('x2', x2); fd.append('y2', y2);
        VLM.showLoading();
        fetch('/api/annotations/' + IMAGE_ID + '/create', {method:'POST', body:fd})
          .then(function(r){ return r.json(); }).then(function(){
            VLM.hideLoading(); toggleAddBox();
            location.reload();
          }).catch(function(){ VLM.hideLoading(); VLM.toast(I18N.t('review.add_failed'), 'error'); });
        return;
      }
      if (!drag.active) return;
      drag.active = false;
      var sel = getSelected();
      if (sel) { dirtyBoxes[sel.id] = sel.bbox.slice(); savePendingToStorage(); updateTopBar(); }
    });

    CANVAS.addEventListener('mouseleave', function() {
      if (drag.active) { drag.active = false; var sel = getSelected(); if (sel) { dirtyBoxes[sel.id] = sel.bbox.slice(); savePendingToStorage(); updateTopBar(); } }
    });
  }

  // ═══ 添加框模式 ═══

  var addBoxMode = false;
  var addBoxStart = null;

  function toggleAddBox() {
    addBoxMode = !addBoxMode;
    var btn = document.getElementById('addBoxBtn');
    if (btn) btn.classList.toggle('btn-primary', addBoxMode);
    if (CANVAS) CANVAS.style.cursor = addBoxMode ? 'crosshair' : '';
    if (!addBoxMode) { addBoxStart = null; drawBoxes(); }
  }

  // ═══ 键盘快捷键 ═══

  document.addEventListener('keydown', function(e) {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
    var sel = getSelected();
    if (e.key === 'a' || e.key === 'A') { if (sel) passBox(sel.id); }
    else if (e.key === 'd' || e.key === 'D') { if (sel) rejectBox(sel.id); }
    else if (e.key === 's' || e.key === 'S') {
      if (sel) {
        var fd = new FormData(); fd.append('status', 4);
        fetch('/api/annotations/' + sel.id + '/set-status', {method:'POST', body:fd});
        updateAnnotationUI(sel.id, 4, 1);
        updateTopBar();
      }
    }
    else if (e.key === 'r' || e.key === 'R') {
      if (sel) {
        var fd2 = new FormData(); fd2.append('status', 4);
        fetch('/api/annotations/' + sel.id + '/set-status', {method:'POST', body:fd2});
        updateAnnotationUI(sel.id, 4, 0);
        VLM.toast(I18N.t('review.reset_toast'), 'info');
      }
    }
    else if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); saveAll(); }
    else if (e.key === 'Escape') { if (addBoxMode) toggleAddBox(); else if (hasUnsaved()) discardAll(); }
    else if (e.key === 'ArrowLeft') { navPrev(); }
    else if (e.key === 'ArrowRight') { navNext(); }
  });

  // ═══ 离开警告 ═══

  window.addEventListener('beforeunload', function(e) {
    if (hasUnsaved()) { e.preventDefault(); e.returnValue = ''; }
  });

  // ═══ 断点续审 ═══

  (function() {
    var key = 'vlm_review_last_' + PID;
    safeStore(localStorage, key, IMAGE_ID);
    var last = localStorage.getItem(key + '_pos');
    if (last && last !== IMAGE_ID) {
      var banner = document.getElementById('resumeBanner');
      if (banner) {
        banner.innerHTML = '<div style="background:var(--accent-muted);border:1px solid var(--accent-border);border-radius:var(--radius-md);padding:8px 16px;margin-bottom:var(--space-md);display:flex;align-items:center;justify-content:space-between;">' +
          '<span style="font-size:13px;">' + I18N.t('review.resume_banner') + ' <strong>' + last.split('/').pop() + '</strong>' + I18N.t('review.resume_hint') + '</span>' +
          '<button class="btn btn-sm btn-primary" onclick="window.location.href=\'/project/' + PID + '/review/' + last + '?queue=1\'">' + I18N.t('review.resume_continue') + '</button></div>';
      }
    }
    safeStore(localStorage, key + '_pos', IMAGE_ID);
  })();

  // ═══ 语言切换时重绘所有动态文本 ═══
  window.addEventListener('vlm:langChange', function() {
    updateTopBar();
    // 重绘侧边栏中每个框的状态文本
    for (var i = 0; i < annotations.length; i++) {
      var a = annotations[i];
      if (a._el) {
        var meta = a._el.querySelector('.box-meta');
        if (meta) meta.textContent = metaText(a);
      }
    }
    drawBoxes();
  });

  // ═══ 更新初始状态 ═══
  updateTopBar();

  // ═══ 暴露到全局 ═══
  window.selectBox = selectBox;
  window.passBox = passBox;
  window.rejectBox = rejectBox;
  window.delBox = delBox;
  window.saveAll = saveAll;
  window.discardAll = discardAll;
  window.finishReview = finishReview;
  window.toggleAddBox = toggleAddBox;
  window.navPrev = navPrev;
  window.navNext = navNext;

})();
