# 005 — SQL 层过滤 + LIMIT + 索引 + 批量封面 API

**Date**: 2026-07-07
**Commits**: `f75a502`, `f6fd7c6`, `9e108d5`

## 问题
30 万图片时文件夹卡片页操作极慢，封面图刷不出。

## 根因
`get_folder_images` 加载全量图片到 Python 再过滤文件夹。50 个 loadCover 调用 = 50×30 万行 = 1500 万行。

## 修改
1. `database.py` L75: 新增 `idx_images_project_file ON images(project_id, file_name)`
2. `database.py` L313: `get_folder_images` 推文件夹过滤到 SQL (`WHERE file_name LIKE 'folder/%'`)，支持 LIMIT/OFFSET
3. `app.py` L555: 新增 `/api/folder-covers/{pid}` 批量返回所有文件夹首图 ID
4. `project.html` L435: `loadAllCovers()` 单次请求替代 50 次独立调用，`_coversCache` 缓存
5. `project.html` L394: `renderPage` 同 `loadAllCovers` 使用相同 `currentPage*PAGE_SIZE` 切片
6. `project.html` L466: 页码跳转 `jumpToPage()` + 输入框
