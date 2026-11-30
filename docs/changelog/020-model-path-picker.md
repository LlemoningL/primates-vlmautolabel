# 020 — 模型路径运行时指定 + 系统文件浏览器

**日期**: 2026-07-08

## 修改原因
LA-3B 和 Qwen3-VL-4B 的模型路径硬编码在 `inference.py` 中，切换模型需改代码。
用户需要运行时通过系统文件浏览器点选路径，独立于批参数，无需持久化。

## 修改位置
- `inference.py`: 常量 → 运行时变量 + getter/setter，路径改变自动卸载模型
- `app.py`: GET/POST `/api/model-paths` 端点
- `project.html`: 模型路径显示行 + 📁 按钮 + JS

## 修改方法

### inference.py
- `LA_MODEL_PATH` → `_la_model_path`（默认值不变），加 `set/get_la_model_path()`
- `QWEN_MODEL_PATH` → `_qwen_model_path`，加 `set/get_qwen_model_path()`
- `la_load()` / `qwen_load()` 使用 `_la_model_path` / `_qwen_model_path` 代替常量
- setter 校验 `Path(path).is_dir()`，路径不同时自动 `unload_la()` / `unload_qwen()`

### app.py (L409-430)
- `GET /api/model-paths` → `{la_path, qwen_path}`
- `POST /api/model-paths` → Form 参数 `la_path`, `qwen_path`，校验目录存在

### project.html (L141-152, L373-396)
- 参数行下方新增模型路径行：`模型路径: [LA-3B路径] 📁 · [Qwen路径] 📁`
- `loadModelPaths()` — 页面加载时获取并显示
- `pickModelPath(which)` — 📁 → `/api/pick-folder` (zenity) → POST `/api/model-paths` → 更新显示

## 结果
- 运行时可通过 📁 系统文件浏览器切换模型目录
- 路径改变自动卸载旧模型，下次推理使用新路径
- 纯内存变量，不写入数据库
- 路径错误时返回 400，不重启服务
