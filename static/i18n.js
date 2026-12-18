/**
 * VlmAutoLabel — 国际化 (i18n) 模块
 * 支持中文(zh) / English(en)，通过 data-i18n 属性驱动 DOM 翻译
 */
var I18N = (function() {
  'use strict';

  var DICT = {
    zh: {
      // ── base.html / 导航 ──
      'nav.projects': '项目列表',

      // ── index.html ──
      'index.title': '项目列表',
      'index.new_project': '+ 新建项目',
      'index.no_projects': '还没有项目',
      'index.no_projects_hint': '点击"新建项目"选择包含类别子文件夹的数据目录',
      'index.enter': '进入',
      'index.delete': '删除',
      'index.confirm_delete': '确定删除此项目？所有标注将被永久删除。',
      'index.modal_title': '新建项目',
      'index.project_name': '项目名称',
      'index.project_name_ph': '例如：primate_300k',
      'index.data_dir': '数据目录',
      'index.data_dir_ph': '/path/to/image/folders/',
      'index.browse': '📁 浏览',
      'index.detect_labels': '检测标签',
      'index.detect_labels_auto': '（从子文件夹自动识别）',
      'index.select_dir_first': '选择目录后自动识别',
      'index.no_subfolders': '未检测到子文件夹',
      'index.detect_target': '检测目标',
      'index.detect_target_ph': '例如：head',
      'index.cancel': '取消',
      'index.create': '创建项目',
      'index.folder_error': '选择文件夹失败',
      'index.classes_suffix': ' 类别',

      // ── project.html ──
      'project.pending_btn': ' 待审',
      'project.export': '↓ COCO 导出',
      'project.delete': '删除',
      'project.label_batch': '标注批:',
      'project.review_batch': '审核批:',
      'project.conf_pass': '置信通过≥',
      'project.chunk': '切片:',
      'project.unlimited': '不限',
      'project.crop': '裁剪:',
      'project.edit': '⚙ 编辑',
      'project.basic_params': '⚙ 基础参数',
      'project.prompts_tab': '📝 提示词',
      'project.model_path': '模型路径:',
      'project.label_model': '标注:',
      'project.review_model': '审核:',
      'project.start_pipeline': '▶ 开始管道',
      'project.pipeline_auto': '▶ 管道模式（自动）',
      'project.pipeline_concurrent': '⚡ 管道模式（并发标注+审核）',
      'project.pipeline_serial': '🔁 管道模式（串行先标后审）',
      'project.annotate_only': '📝 仅标注（单阶段）',
      'project.review_only': '🔍 仅审核（单阶段）',
      'project.review_no_labels': '🔍 仅审核（无标注图片）',
      'project.stop': '⏹ 停止',
      'project.completed': '✅ 已完成',
      'project.failed_retry': '❌ 失败 — 点击重试',
      'project.stat_total': '总计',
      'project.stat_unlabeled': '未标注',
      'project.stat_labeled': '已标注',
      'project.stat_reviewed': '已审核',
      'project.stat_passed_boxes': '通过框',
      'project.stat_rejected_boxes': '拒绝框',
      'project.stat_passed_images': '通过图',
      'project.stat_rejected_images': '拒绝图',
      'project.conf_dist': '📊 置信度分布',
      'project.folders': '📁 文件夹',
      'project.search_folders': '搜索文件夹...',
      'project.sort_pending': '待审数 ↓',
      'project.sort_name': '名称 A-Z',
      'project.sort_progress': '进度 ↓',
      'project.jump': '跳转',
      'project.no_match': '无匹配文件夹',
      'project.images_unit': ' 张',
      'project.complete_unit': '% 完成',
      'project.detection_target': '检测目标（英文，可多词）',
      'project.label_batch_size': '标注批大小 (≤16)',
      'project.review_batch_size': '审核批大小 (1-6)',
      'project.chunk_size': '切片大小 (0=不限)',
      'project.chunk_hint': '每轮最多处理多少张，0=全部',
      'project.crop_size': '裁剪尺寸',
      'project.crop_224': '224（最快）',
      'project.crop_448': '448（推荐）',
      'project.crop_640': '640（高清）',
      'project.crop_hint': '审核时裁剪到多大，越大越清晰但越慢',
      'project.conf_pass_label': '标注置信通过 (≥)',
      'project.conf_pass_hint': '足够自信 → 直接通过，不送审核',
      'project.conf_reject_label': '标注置信拒绝 (≤)',
      'project.conf_reject_hint': '足够确信是垃圾 → 直接拒绝',
      'project.conf_inactive_hint': 'ℹ 当前标注模型(LA-3B)不输出置信度，上方"标注置信通过/拒绝"阈值暂不生效；所有框将经过几何过滤 + 审核模型(Qwen)语义判定',
      'project.review_flow': '⚙ 审核流程: 标注模型 → 置信预过滤 → 裁剪审核(审核模型) → valid→通过 / unsure→待审 / reject→拒绝',
      'project.label_prompt': '标注提示词',
      'project.label_prompt_badge': '标注模型',
      'project.fixed_instruction_hint': '指令模板与检测目标分开输入，最终提示词 = 指令模板 + 检测目标',
      'project.la_instruction_label': '指令模板（可选可改）',
      'project.la_preset_default': '默认指令',
      'project.la_preset_official': 'LA-3B 官方模板',
      'project.la_preset_custom': '自定义…',
      'project.review_prompt': '审核提示词',
      'project.review_prompt_badge': '审核模型',
      'project.save': '保存',
      'project.save_success': '参数已保存',
      'project.save_failed': '保存失败',
      'project.start_failed': '启动失败',
      'project.path_invalid': '路径无效',
      'project.path_updated': ' 模型路径已更新',
      'project.label_model_name': '标注',
      'project.review_model_name': '审核',
      'project.pick_model_title': '浏览目录',
      'project.labeling': '标注中',
      'project.reviewing': '审核中',
      'project.both_running': '标注+审核中',
      'project.phase_running': '运行中',
      'project.phase_done': '完成',
      'project.phase_failed': '失败',
      'project.rate': '速率: ',
      'project.eta': ' · ETA: ',
      'project.img_per_s': ' img/s',
      'project.loading': '加载中...',
      'project.conf_above': '置信通过 ≥0.97: ',
      'project.conf_below': '置信拒绝 ≤0.5: ',
      'project.conf_need': '需审核: ',

      // ── review.html ──
      'review.title_suffix': ' — 审核',
      'review.back': '← 返回项目',
      'review.save': '💾 保存',
      'review.discard': '↺ 放弃',
      'review.finish': '🏁 完成',
      'review.unsaved': '未保存 ',
      'review.boxes': '标注框 ',
      'review.box_progress': '框 ',
      'review.all_done': '✅ 全部已处理，可以点"下一张"',
      'review.no_boxes': '无标注框',
      'review.reason_geo': '几何规则',
      'review.reason_aspect': '宽高比',
      'review.reason_edge': '贴边',
      'review.reason_degenerate': '退化框',
      'review.reason_conf': '置信度',
      'review.reason_qwen': 'Qwen审核',
      'review.add_box': '+ 添加框',
      'review.legend_labeled': '已标注',
      'review.legend_passed': '通过',
      'review.legend_human_passed': '人工通过',
      'review.legend_rejected': '拒绝',
      'review.legend_pending': '待审',
      'review.confirm_leave': '有未保存的修改，确定离开？',
      'review.confirm_discard': '放弃所有未保存的审核操作？',
      'review.confirm_quit': '有未保存的审核操作，确定退出？',
      'review.confirm_delete_box': '确定删除此标注框？',
      'review.saved': '已保存 ',
      'review.saved_unit': ' 个操作',
      'review.save_failed': '保存失败: ',
      'review.reset_toast': '已重置为待审',
      'review.add_failed': '添加失败',
      'review.new_class_prompt': '输入类别名称:',
      'review.resume_banner': '上次审核到',
      'review.resume_continue': '继续',
      'review.resume_hint': '，是否继续？',
      'review.shortcut_pass': '通过',
      'review.shortcut_reject': '拒绝',
      'review.shortcut_unsure': '不确定',
      'review.shortcut_reset': '重置',
      'review.shortcut_nav': '导航',
      'review.shortcut_save': '保存',

      // ── review_queue.html ──
      'queue.title': '🔍 待审核队列',
      'queue.count_suffix': ' 张图片有待人工审核的标注框',
      'queue.sort_label': '排序：',
      'queue.sort_score': '最低分 ↑（优先审）',
      'queue.sort_pending': '待审数 ↓',
      'queue.sort_filename': '文件夹 A-Z',
      'queue.search': '搜索文件夹...',
      'queue.all': '全部',
      'queue.all_filter': '全部',
      'queue.filter_label': '筛选：',
      'queue.images_unit': '张图片',
      'queue.auto_rejected': '自动拒绝',
      'queue.auto_passed': '自动通过',
      'queue.no_items': '没有需要人工审核的标注',
      'queue.no_items_hint': '所有自动审核结果都已确定',
      'queue.pending_suffix': ' 待审',

      // ── 状态标签 ──
      'status.created': '已创建',
      'status.labeling': '标注中',
      'status.reviewing': '审核中',
      'status.completed': '已完成',
      'status.failed': '失败',
      'status.pending_label': '待标注',
      'status.auto_labeled': '已标注',
      'status.auto_passed': '通过',
      'status.auto_rejected': '拒绝',
      'status.pending_human': '待审',
      'status.human_passed': '人工通过',
      'status.human_rejected': '人工拒绝',
      'status.human_modified': '已修改',
    },

    en: {
      'nav.projects': 'Projects',

      'index.title': 'Projects',
      'index.new_project': '+ New Project',
      'index.no_projects': 'No projects yet',
      'index.no_projects_hint': 'Click "New Project" to select a data directory with class subfolders',
      'index.enter': 'Open',
      'index.delete': 'Delete',
      'index.confirm_delete': 'Delete this project? All annotations will be permanently deleted.',
      'index.modal_title': 'New Project',
      'index.project_name': 'Project Name',
      'index.project_name_ph': 'e.g. primate_300k',
      'index.data_dir': 'Data Directory',
      'index.data_dir_ph': '/path/to/image/folders/',
      'index.browse': '📁 Browse',
      'index.detect_labels': 'Detection Labels',
      'index.detect_labels_auto': ' (auto-detected from subfolders)',
      'index.select_dir_first': 'Auto-detect after selecting directory',
      'index.no_subfolders': 'No subfolders detected',
      'index.detect_target': 'Detection Target',
      'index.detect_target_ph': 'e.g. head',
      'index.cancel': 'Cancel',
      'index.create': 'Create Project',
      'index.folder_error': 'Folder selection failed',
      'index.classes_suffix': ' classes',

      'project.pending_btn': ' Pending',
      'project.export': '↓ COCO Export',
      'project.delete': 'Delete',
      'project.label_batch': 'Label Batch:',
      'project.review_batch': 'Review Batch:',
      'project.conf_pass': 'Conf Pass ≥',
      'project.chunk': 'Chunk:',
      'project.unlimited': 'Unlimited',
      'project.crop': 'Crop:',
      'project.edit': '⚙ Edit',
      'project.basic_params': '⚙ Basic',
      'project.prompts_tab': '📝 Prompts',
      'project.model_path': 'Models:',
      'project.label_model': 'Label:',
      'project.review_model': 'Review:',
      'project.start_pipeline': '▶ Start Pipeline',
      'project.pipeline_auto': '▶ Pipeline (Auto)',
      'project.pipeline_concurrent': '⚡ Pipeline (Concurrent)',
      'project.pipeline_serial': '🔁 Pipeline (Serial)',
      'project.annotate_only': '📝 Annotate Only',
      'project.review_only': '🔍 Review Only',
      'project.review_no_labels': '🔍 Review Only (no labels)',
      'project.stop': '⏹ Stop',
      'project.completed': '✅ Completed',
      'project.failed_retry': '❌ Failed — Click to retry',
      'project.stat_total': 'Total',
      'project.stat_unlabeled': 'Unlabeled',
      'project.stat_labeled': 'Labeled',
      'project.stat_reviewed': 'Reviewed',
      'project.stat_passed_boxes': 'Passed Boxes',
      'project.stat_rejected_boxes': 'Rejected Boxes',
      'project.stat_passed_images': 'Passed Imgs',
      'project.stat_rejected_images': 'Rejected Imgs',
      'project.conf_dist': '📊 Confidence Distribution',
      'project.folders': '📁 Folders',
      'project.search_folders': 'Search folders...',
      'project.sort_pending': 'Pending ↓',
      'project.sort_name': 'Name A-Z',
      'project.sort_progress': 'Progress ↓',
      'project.jump': 'Go',
      'project.no_match': 'No matching folders',
      'project.images_unit': ' imgs',
      'project.complete_unit': '% done',
      'project.detection_target': 'Detection Target (English, multi-word OK)',
      'project.label_batch_size': 'Label Batch (≤16)',
      'project.review_batch_size': 'Review Batch (1-6)',
      'project.chunk_size': 'Chunk Size (0=all)',
      'project.chunk_hint': 'Max images per round, 0=unlimited',
      'project.crop_size': 'Crop Size',
      'project.crop_224': '224 (fastest)',
      'project.crop_448': '448 (recommended)',
      'project.crop_640': '640 (HD)',
      'project.crop_hint': 'Review crop resolution; larger = clearer but slower',
      'project.conf_pass_label': 'Label Conf Pass (≥)',
      'project.conf_pass_hint': 'Confident enough → pass directly, skip review',
      'project.conf_reject_label': 'Label Conf Reject (≤)',
      'project.conf_reject_hint': 'Confident junk → reject directly',
      'project.conf_inactive_hint': 'ℹ The current label model (LA-3B) does not output confidence — the "conf pass/reject" thresholds above are inactive; every box goes through the geometric filter + Qwen semantic review',
      'project.review_flow': '⚙ Review flow: Label model → Conf prefilter → Crop review → valid→pass / unsure→pending / reject→reject',
      'project.label_prompt': 'Label Prompt',
      'project.label_prompt_badge': 'Label Model',
      'project.fixed_instruction_hint': 'Instruction template and detection target are entered separately; final prompt = template + target',
      'project.la_instruction_label': 'Instruction template (select or edit)',
      'project.la_preset_default': 'Default instruction',
      'project.la_preset_official': 'LA-3B official template',
      'project.la_preset_custom': 'Custom…',
      'project.review_prompt': 'Review Prompt',
      'project.review_prompt_badge': 'Review Model',
      'project.save': 'Save',
      'project.save_success': 'Parameters saved',
      'project.save_failed': 'Save failed',
      'project.start_failed': 'Start failed',
      'project.path_invalid': 'Invalid path',
      'project.path_updated': ' model path updated',
      'project.label_model_name': 'Label',
      'project.review_model_name': 'Review',
      'project.pick_model_title': 'Browse directory',
      'project.labeling': 'Labeling',
      'project.reviewing': 'Reviewing',
      'project.both_running': 'Labeling + Reviewing',
      'project.phase_running': 'Running',
      'project.phase_done': 'Done',
      'project.phase_failed': 'Failed',
      'project.rate': 'Speed: ',
      'project.eta': ' · ETA: ',
      'project.img_per_s': ' img/s',
      'project.loading': 'Loading...',
      'project.conf_above': 'Conf Pass ≥0.97: ',
      'project.conf_below': 'Conf Reject ≤0.5: ',
      'project.conf_need': 'Need Review: ',

      'review.title_suffix': ' — Review',
      'review.back': '← Back to Project',
      'review.save': '💾 Save',
      'review.discard': '↺ Discard',
      'review.finish': '🏁 Done',
      'review.unsaved': 'Unsaved ',
      'review.boxes': 'Boxes ',
      'review.box_progress': 'Box ',
      'review.all_done': '✅ All done, click "Next" to continue',
      'review.no_boxes': 'No boxes',
      'review.reason_geo': 'Geo rule',
      'review.reason_aspect': 'aspect',
      'review.reason_edge': 'edge',
      'review.reason_degenerate': 'degenerate',
      'review.reason_conf': 'Confidence',
      'review.reason_qwen': 'Qwen review',
      'review.add_box': '+ Add Box',
      'review.legend_labeled': 'Auto-labeled',
      'review.legend_passed': 'Passed',
      'review.legend_human_passed': 'Human Passed',
      'review.legend_rejected': 'Rejected',
      'review.legend_pending': 'Pending',
      'review.confirm_leave': 'Unsaved changes. Leave anyway?',
      'review.confirm_discard': 'Discard all unsaved review actions?',
      'review.confirm_quit': 'Unsaved review actions. Exit anyway?',
      'review.confirm_delete_box': 'Delete this box?',
      'review.saved': 'Saved ',
      'review.saved_unit': ' action(s)',
      'review.save_failed': 'Save failed: ',
      'review.reset_toast': 'Reset to pending',
      'review.add_failed': 'Add failed',
      'review.new_class_prompt': 'Enter class name:',
      'review.resume_banner': 'Last reviewed: ',
      'review.resume_continue': 'Resume',
      'review.resume_hint': '. Continue?',
      'review.shortcut_pass': 'Pass',
      'review.shortcut_reject': 'Reject',
      'review.shortcut_unsure': 'Unsure',
      'review.shortcut_reset': 'Reset',
      'review.shortcut_nav': 'Nav',
      'review.shortcut_save': 'Save',

      'queue.title': '🔍 Review Queue',
      'queue.count_suffix': ' images pending human review',
      'queue.sort_label': 'Sort: ',
      'queue.sort_score': 'Min Score ↑ (priority)',
      'queue.sort_pending': 'Pending Count ↓',
      'queue.sort_filename': 'Folder A-Z',
      'queue.search': 'Search folders...',
      'queue.all': 'All',
      'queue.all_filter': 'All',
      'queue.filter_label': 'Filter:',
      'queue.images_unit': 'images',
      'queue.auto_rejected': 'Auto-Rejected',
      'queue.auto_passed': 'Auto-Passed',
      'queue.no_items': 'Nothing to review',
      'queue.no_items_hint': 'All auto-review results are decided',
      'queue.pending_suffix': ' pending',

      'status.created': 'Created',
      'status.labeling': 'Labeling',
      'status.reviewing': 'Reviewing',
      'status.completed': 'Completed',
      'status.failed': 'Failed',
      'status.pending_label': 'Pending',
      'status.auto_labeled': 'Labeled',
      'status.auto_passed': 'Passed',
      'status.auto_rejected': 'Rejected',
      'status.pending_human': 'Pending',
      'status.human_passed': 'Human ✓',
      'status.human_rejected': 'Human ✗',
      'status.human_modified': 'Modified',
    }
  };

  var _lang = localStorage.getItem('vlm_lang') || 'zh';

  function t(key) {
    var d = DICT[_lang];
    return (d && d[key]) || (DICT['zh'][key]) || key;
  }

  function _updateLangBtns() {
    var zh = document.getElementById('langZh'), en = document.getElementById('langEn');
    if (zh) zh.classList.toggle('active', _lang === 'zh');
    if (en) en.classList.toggle('active', _lang === 'en');
  }

  function setLang(lang) {
    if (!DICT[lang]) return;
    _lang = lang;
    localStorage.setItem('vlm_lang', lang);
    document.cookie = 'vlm_lang=' + lang + ';path=/;max-age=31536000;SameSite=Lax';
    document.documentElement.setAttribute('lang', lang);
    try { translateDOM(); } catch(e) { console.error('i18n:', e); }
    _updateLangBtns();
    try { window.dispatchEvent(new CustomEvent('vlm:langChange', {detail:{lang:lang}})); } catch(e) {}
  }

  function getLang() { return _lang; }

  function translateDOM(root) {
    root = root || document;
    // 文本内容
    var els = root.querySelectorAll('[data-i18n]');
    for (var i = 0; i < els.length; i++) {
      var key = els[i].getAttribute('data-i18n');
      if (key) els[i].textContent = t(key);
    }
    // placeholder
    els = root.querySelectorAll('[data-i18n-ph]');
    for (i = 0; i < els.length; i++) {
      var k = els[i].getAttribute('data-i18n-ph');
      if (k) els[i].placeholder = t(k);
    }
    // title
    els = root.querySelectorAll('[data-i18n-title]');
    for (i = 0; i < els.length; i++) {
      var kk = els[i].getAttribute('data-i18n-title');
      if (kk) els[i].title = t(kk);
    }
    // 动态内容占位：<span data-i18n-dyn="key" data-i18n-val="value"></span>
    // 例如 <span data-i18n-dyn="project.conf_pass" data-i18n-val="0.97"></span>
    // → "Conf Pass ≥0.97"
    els = root.querySelectorAll('[data-i18n-dyn]');
    for (i = 0; i < els.length; i++) {
      var dk = els[i].getAttribute('data-i18n-dyn');
      var dv = els[i].getAttribute('data-i18n-val') || '';
      if (dk) els[i].textContent = t(dk) + dv;
    }
  }

  // 初始化
  document.documentElement.setAttribute('lang', _lang);
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function() { translateDOM(); _updateLangBtns(); });
  } else {
    translateDOM();
    _updateLangBtns();
  }

  return { t: t, setLang: setLang, getLang: getLang, translateDOM: translateDOM };
})();
