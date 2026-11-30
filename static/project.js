/**
 * VlmAutoLabel — 项目仪表盘 JS
 * 依赖: window.__PROJECT__ 数据注入, VLM 公共工具
 */
(function() {
  'use strict';

  var P = window.__PROJECT__;
  if (!P) { console.error('project.js: 缺少 __PROJECT__ 数据'); return; }

  var PID = P.pid;
  var App = {
    pid: PID, status: P.status, total: P.total,
    labeled: P.labeled, reviewed: P.reviewed,
    running: false, phase: 'labeling',
    _labelStart: 0, _reviewStart: 0, _lastLabeled: P.labeled, _lastTime: Date.now(),
    _pipelineMode: 'auto'
  };

  var ALL_FOLDERS = P.folders || [];
  var PAGE_SIZE = 50;
  var currentPage = 0;
  var filteredFolders = ALL_FOLDERS.slice();
  var _coversCache = null;

  // ═══ 智能按钮 ═══

  function updateActionBar() {
    var btn = document.getElementById('mainActionBtn');
    var dd = document.getElementById('ddReview');
    var stop = document.getElementById('stopBtn');
    var main = document.getElementById('mainAction');
    var panel = document.getElementById('pipelinePanel');

    if (!btn) return;

    if (App.running) {
      main.classList.add('hidden'); stop.classList.remove('hidden');
      panel.classList.remove('hidden');
    } else {
      main.classList.remove('hidden'); stop.classList.add('hidden');

      if (App.status === 0) {
        btn.innerHTML = I18N.t('project.start_pipeline') + ' <span style="margin-left:4px;">▾</span>';
        dd.disabled = true; dd.textContent = I18N.t('project.review_no_labels');
        btn.className = 'btn btn-primary';
      } else if (App.status === 1 || App.status === 2) {
        var moreToReview = App.labeled > App.reviewed;
        btn.innerHTML = (moreToReview ? I18N.t('project.review_only') : I18N.t('project.start_pipeline')) + ' <span style="margin-left:4px;">▾</span>';
        dd.disabled = false; dd.textContent = I18N.t('project.review_only');
        btn.className = 'btn btn-primary';
      } else if (App.status === 3) {
        btn.innerHTML = I18N.t('project.completed'); btn.className = 'btn btn-success';
        var menu = main.querySelector('.dropdown-menu');
        if (menu) menu.classList.add('hidden');
        panel.classList.add('hidden');
      } else if (App.status === 4) {
        btn.innerHTML = I18N.t('project.failed_retry'); btn.className = 'btn btn-danger';
      }
    }
  }

  function toggleDropdown() {
    if (App.running || App.status === 3) return;
    document.getElementById('mainAction').classList.toggle('open');
  }

  document.addEventListener('click', function(e) {
    if (!e.target.closest('.dropdown')) {
      document.getElementById('mainAction').classList.remove('open');
    }
  });

  function startTask(type, mode) {
    document.getElementById('mainAction').classList.remove('open');
    App.running = true; App.phase = (type === 'review') ? 'reviewing' : 'labeling';
    App._labelStart = 0; App._reviewStart = 0; App._lastLabeled = App.labeled; App._lastTime = Date.now();
    App._pipelineMode = mode || 'auto';
    updateActionBar(); VLM.showLoading();
    document.getElementById('pipelinePanel').classList.remove('hidden');
    var url = '/api/projects/' + PID + '/' + type;
    if (mode && type === 'pipeline') url += '?mode=' + mode;
    fetch(url, {method:'POST'})
      .then(function(r){ return r.json(); }).then(function(){ pollStatus(); })
      .catch(function(){ VLM.toast(I18N.t('project.start_failed'),'error'); VLM.hideLoading(); App.running = false; updateActionBar(); });
  }

  async function stopTask() {
    VLM.showLoading();
    await fetch('/api/projects/' + PID + '/cancel', {method:'POST'});
    while (true) {
      var r = await fetch('/api/projects/' + PID + '/running'); var d = await r.json();
      if (!d.running) break;
      await new Promise(function(res){ setTimeout(res,1000); });
    }
    VLM.hideLoading(); App.running = false; updateActionBar();
    document.getElementById('pipelinePanel').classList.add('hidden'); location.reload();
  }

  // ═══ 轮询 ═══

  function pollStatus() {
    fetch('/api/projects/' + PID + '/status').then(function(r){ return r.json(); }).then(function(d) {
      if (App._labelStart === 0) App._labelStart = d.labeled;
      if (App._reviewStart === 0) App._reviewStart = d.reviewed;
      App.status = d.status; App.labeled = d.labeled; App.reviewed = d.reviewed; App.total = d.total_images;

      document.getElementById('statTotal').textContent = VLM.formatNum(d.total_images);
      document.getElementById('statUnlabeled').textContent = VLM.formatNum(d.total_images - d.labeled);
      document.getElementById('statLabeled').textContent = VLM.formatNum(d.labeled);
      document.getElementById('statReviewed').textContent = VLM.formatNum(d.reviewed);
      document.getElementById('statPassedBoxes').textContent = VLM.formatNum(d.passed_boxes);
      document.getElementById('statRejectedBoxes').textContent = VLM.formatNum(d.rejected_boxes);
      document.getElementById('statPassedImages').textContent = VLM.formatNum(d.passed_images);
      document.getElementById('statRejectedImages').textContent = VLM.formatNum(d.rejected_images);

      var labelPct = App.total > App._labelStart ? Math.min(100, Math.round((d.labeled - App._labelStart) / (App.total - App._labelStart) * 100)) : 0;
      var reviewPct = d.labeled > App._reviewStart ? Math.min(100, Math.round((d.reviewed - App._reviewStart) / (d.labeled - App._reviewStart) * 100)) : 0;
      document.getElementById('labelBar').style.width = labelPct + '%';
      document.getElementById('reviewBar').style.width = reviewPct + '%';
      document.getElementById('labelProgress').textContent = d.labeled + ' / ' + d.total_images;
      document.getElementById('reviewProgress').textContent = d.reviewed + ' / ' + d.labeled;

      var phaseText = d.status === 1 ? I18N.t('project.labeling') : d.status === 2 ? I18N.t('project.reviewing') : I18N.t('project.phase_running');
      if (d.status === 1 && d.reviewed > 0 && d.reviewed < d.labeled) phaseText = I18N.t('project.both_running');
      document.getElementById('phaseLabel').textContent = phaseText;
      var dot = document.getElementById('phaseDot');
      dot.className = 'dot ' + (d.status === 1 ? 'labeling' : d.status === 2 ? 'reviewing' : 'labeling');

      var sn = {0:'created',1:'labeling',2:'reviewing',3:'completed',4:'failed'};
      document.getElementById('statusDot').className = 'status-dot status-dot-' + (sn[d.status] || 'created');
      var statusKeys = {0:'status.created',1:'status.labeling',2:'status.reviewing',3:'status.completed',4:'status.failed'};
      document.getElementById('statusText').textContent = I18N.t(statusKeys[d.status] || 'status.created');

      var now = Date.now(), elapsed = (now - App._lastTime) / 1000;
      if (elapsed > 5 && d.labeled > App._lastLabeled) {
        var rate = ((d.labeled - App._lastLabeled) / elapsed).toFixed(1);
        var remaining = d.total_images - d.labeled, eta = rate > 0 ? Math.round(remaining / rate) : 0;
        document.getElementById('pipelineStats').textContent = I18N.t('project.rate') + rate + I18N.t('project.img_per_s') + I18N.t('project.eta') + VLM.formatEta(eta);
        App._lastLabeled = d.labeled; App._lastTime = now;
      }

      if (d.status === 3 || d.status === 4) {
        document.getElementById('phaseLabel').textContent = d.status === 4 ? I18N.t('project.phase_failed') : I18N.t('project.phase_done');
        VLM.hideLoading(); App.running = false; updateActionBar();
        setTimeout(function(){ location.reload(); }, 2000);
        return;
      }
      setTimeout(pollStatus, 3000);
    }).catch(function(){ setTimeout(pollStatus, 5000); });
  }

  // ═══ 断点续传 ═══

  function checkResume() {
    fetch('/api/projects/' + PID + '/running').then(function(r){ return r.json(); }).then(function(d){
      if (d.running) {
        App.running = true; updateActionBar();
        document.getElementById('pipelinePanel').classList.remove('hidden');
        VLM.showLoading(); pollStatus();
      } else {
        document.getElementById('pipelinePanel').classList.add('hidden');
        App.running = false; updateActionBar();
      }
    });
  }
  window.addEventListener('pageshow', function(e) { if (e.persisted) checkResume(); });

  // ═══ 模型路径 ═══

  function loadModelPaths() {
    fetch('/api/model-paths').then(function(r){ return r.json(); }).then(function(d){
      // 只显示目录名，不显示完整路径
      var laName = d.la_path ? d.la_path.split('/').filter(Boolean).pop() : '';
      var qwenName = d.qwen_path ? d.qwen_path.split('/').filter(Boolean).pop() : '';
      document.getElementById('laPathInput').value = laName || d.la_path;
      document.getElementById('qwenPathInput').value = qwenName || d.qwen_path;
      // 存储完整路径以便编辑
      document.getElementById('laPathInput').setAttribute('data-full-path', d.la_path);
      document.getElementById('qwenPathInput').setAttribute('data-full-path', d.qwen_path);
    });
  }

  function setModelPath(which, path) {
    var fd = new FormData();
    fd.append(which === 'la' ? 'la_path' : 'qwen_path', path);
    fetch('/api/model-paths', {method:'POST', body:fd}).then(function(r){
      if (!r.ok) { VLM.toast(I18N.t('project.path_invalid'), 'error'); return; }
      return r.json();
    }).then(function(r){
      if (r) document.getElementById(which + 'PathInput').value = r[which === 'la' ? 'la_path' : 'qwen_path'];
      VLM.toast(I18N.t(which === 'la' ? 'project.label_model_name' : 'project.review_model_name') + I18N.t('project.path_updated'), 'info');
    });
  }

  function pickModelPath(which) {
    var last = localStorage.getItem('vlm_last_model_path') || '';
    fetch('/api/pick-folder?starting=' + encodeURIComponent(last)).then(function(r){ return r.json(); }).then(function(d){
      if (d.error) { VLM.toast(d.error, 'error'); return; }
      if (!d.path) return;
      localStorage.setItem('vlm_last_model_path', d.path);
      document.getElementById(which + 'PathInput').value = d.path;
      setModelPath(which, d.path);
    }).catch(function(){ VLM.toast(I18N.t('index.folder_error'), 'error'); });
  }

  function onModelPathBlur(which) {
    var el = document.getElementById(which + 'PathInput');
    var fullPath = el.getAttribute('data-full-path') || el.value;
    if (el.value && el.value !== fullPath) setModelPath(which, el.value);
  }

  function onModelPathKeydown(which, e) {
    if (e.key === 'Enter') onModelPathBlur(which);
  }

  // ═══ 参数编辑 ═══

  function toggleParams() {
    document.getElementById('paramsEdit').classList.toggle('hidden');
  }

  function switchParamTab(tabName) {
    var tabs = document.querySelectorAll('.vlm-tab');
    var panels = document.querySelectorAll('.vlm-tab-content');
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].classList.toggle('active', tabs[i].getAttribute('data-tab') === tabName);
    }
    for (var j = 0; j < panels.length; j++) {
      panels[j].classList.toggle('active', panels[j].getAttribute('data-tab') === tabName);
    }
  }

  function syncTargetToPrompt() {
    var ta = document.getElementById('paramLaPrompt');
    var t = document.getElementById('paramTarget').value.trim();
    if (ta.value.match(/^Detect the .+\.$/)) {
      ta.value = 'Detect the ' + t + '.';
    }
  }

  function saveParams() {
    var fd = new FormData();
    fd.append('target', document.getElementById('paramTarget').value);
    fd.append('batch_size', document.getElementById('paramBatch').value);
    fd.append('review_batch_size', document.getElementById('paramReviewBs').value);
    fd.append('chunk_size', document.getElementById('paramChunk').value);
    fd.append('crop_size', document.getElementById('paramCropSize').value);
    fd.append('conf_pass', document.getElementById('paramConfPass').value);
    fd.append('conf_reject', document.getElementById('paramConfReject').value);
    fd.append('la_prompt', document.getElementById('paramLaPrompt').value);
    fd.append('review_prompt', document.getElementById('paramReviewPrompt').value);
    VLM.showLoading();
    fetch('/api/projects/' + PID + '/prompt', {method:'POST', body:fd})
      .then(function(){ VLM.hideLoading(); VLM.toast(I18N.t('project.save_success'),'success'); toggleParams(); location.reload(); })
      .catch(function(){ VLM.hideLoading(); VLM.toast(I18N.t('project.save_failed'),'error'); });
  }

  // ═══ 文件夹网格 + 分页 ═══

  function doSearch() {
    var q = document.getElementById('folderSearch').value.toLowerCase();
    var sort = document.getElementById('folderSort').value;
    filteredFolders = ALL_FOLDERS.filter(function(f) {
      return !q || f.name.toLowerCase().indexOf(q) >= 0;
    });
    filteredFolders.sort(function(a, b) {
      if (sort === 'name') return a.name.localeCompare(b.name);
      if (sort === 'progress') return b.pct - a.pct;
      return b.pending - a.pending;
    });
    currentPage = 0;
    renderPage();
  }

  function renderPage() {
    var totalPages = Math.max(1, Math.ceil(filteredFolders.length / PAGE_SIZE));
    if (currentPage >= totalPages) currentPage = totalPages - 1;
    if (currentPage < 0) currentPage = 0;

    var start = currentPage * PAGE_SIZE;
    var page = filteredFolders.slice(start, start + PAGE_SIZE);
    var grid = document.getElementById('folderGrid');

    var html = '';
    for (var i = 0; i < page.length; i++) {
      var f = page[i];
      var reviewPct = f.images > 0 ? (f.reviewed / f.images * 100).toFixed(0) : 0;
      html += '<a href="#" class="card folder-card"' +
        ' data-folder="' + f.name + '" data-pending="' + f.pending + '"' +
        ' data-idx="' + i + '"' +
        ' style="text-decoration:none;color:inherit;' + (f.pending > 0 ? 'border-color:var(--warning);border-width:1.5px;' : '') + '">' +
        '<div class="fc-cover" id="cover-' + i + '">' +
          '<div class="fc-placeholder">📁</div>' +
        '</div>' +
        '<div class="fc-body">' +
          '<div class="fc-name" title="' + f.name + '">' + f.name + '</div>' +
          '<div class="fc-count">' + VLM.formatNum(f.images) + I18N.t('project.images_unit') + ' · ' + f.pct + I18N.t('project.complete_unit') + '</div>' +
          '<div class="fc-stats">' +
            '<span style="color:var(--success);">✓' + f.passed + '</span>' +
            '<span style="color:var(--danger);">✗' + f.rejected + '</span>' +
            '<span style="color:' + (f.pending > 0 ? 'var(--warning)' : 'var(--text-tertiary)') + ';margin-left:auto;">⏳' + f.pending + '</span>' +
          '</div>' +
          '<div class="progress" style="margin-top:6px;">' +
            '<div class="progress-fill progress-fill-success" style="width:' + reviewPct + '%;"></div>' +
          '</div>' +
        '</div></a>';
    }

    grid.innerHTML = html || '<div class="empty" style="grid-column:1/-1;padding:40px;">' + I18N.t('project.no_match') + '</div>';

    document.getElementById('pageInfo').textContent = (currentPage + 1) + ' / ' + totalPages;
    document.getElementById('prevPage').disabled = currentPage <= 0;
    document.getElementById('nextPage').disabled = currentPage >= totalPages - 1;
    var jp = document.getElementById('jumpPage');
    jp.max = totalPages;
    jp.placeholder = '1-' + totalPages;
    jp.value = currentPage + 1;
  }

  function loadAllCovers() {
    var start = currentPage * PAGE_SIZE;
    var page = filteredFolders.slice(start, start + PAGE_SIZE);
    var fn = _coversCache
      ? Promise.resolve(_coversCache)
      : fetch('/api/folder-covers/' + PID).then(function(r){ return r.json(); });
    fn.then(function(covers){
      _coversCache = covers;
      for (var i = 0; i < page.length; i++) {
        var f = page[i];
        var iid = covers[f.name];
        if (iid) {
          var el = document.getElementById('cover-' + i);
          if (el) el.innerHTML = '<img src="/api/images/' + iid + '/file?max_size=400" loading="lazy" onload="this.style.opacity=1" style="opacity:0;">';
          var card = document.querySelector('.folder-card[data-idx="' + i + '"]');
          if (card) card.href = '/project/' + PID + '/review/' + iid + '?folder=' + encodeURIComponent(f.name);
        }
      }
    });
  }

  function jumpToPage() {
    var p = parseInt(document.getElementById('jumpPage').value) || 1;
    var totalPages = Math.max(1, Math.ceil(filteredFolders.length / PAGE_SIZE));
    currentPage = Math.max(0, Math.min(p - 1, totalPages - 1));
    renderPage();
    loadAllCovers();
    document.getElementById('folderGrid').scrollIntoView({behavior:'smooth',block:'start'});
  }

  function goPage(delta) {
    currentPage += delta;
    renderPage();
    loadAllCovers();
    document.getElementById('folderGrid').scrollIntoView({behavior:'smooth',block:'start'});
  }

  // ═══ 导入监听器 ── 一次性 reload ═══

  if (P.status === 0) {
    (function() {
      var key = 'vlm_import_reloaded_' + PID;
      if (sessionStorage.getItem(key)) return;
      var _tries = 0;
      (function check() {
        fetch('/api/projects/' + PID + '/running').then(function(r){return r.json();}).then(function(d){
          if (d.importing) {
            _tries++;
            if (_tries < 72) setTimeout(check, 5000);
          } else {
            sessionStorage.setItem(key, '1');
            location.reload();
          }
        }).catch(function(){ setTimeout(check, 10000); });
      })();
    })();
  }

  // ═══ 暴露到全局 ═══
  window.startTask = startTask;
  window.stopTask = stopTask;
  window.toggleDropdown = toggleDropdown;
  window.toggleParams = toggleParams;
  window.switchParamTab = switchParamTab;
  window.saveParams = saveParams;
  window.syncTargetToPrompt = syncTargetToPrompt;
  window.pickModelPath = pickModelPath;
  window.onModelPathBlur = onModelPathBlur;
  window.onModelPathKeydown = onModelPathKeydown;
  window.doSearch = doSearch;
  window.goPage = goPage;
  window.jumpToPage = jumpToPage;

  // ═══ 语言切换时重绘动态按钮/文本 ═══
  window.addEventListener('vlm:langChange', function() {
    if (!App.running) updateActionBar();
  });

  // ═══ 初始化 ═══
  updateActionBar();
  renderPage();
  loadAllCovers();
  checkResume();
  loadModelPaths();

})();
