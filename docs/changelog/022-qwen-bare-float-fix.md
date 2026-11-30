# 022 — Qwen 审核两个修复

## 时间
2026-07-09

## 问题 1：裸浮点解析失败
Qwen 模型非确定性输出，有时返回裸浮点数组 `[0.9, 0.7]` 而非预期的 `[{"id":0,"score":0.9},...]`。
`_parse_judge_scores` 中 `item.get("id")` 在 float 上调用时抛出 `AttributeError`，但 except 只捕获 `JSONDecodeError/ValueError/TypeError`。

## 问题 2：transformers 版本兼容
`qwen_load` 硬编码 `from transformers.models.qwen3_vl import ...`，transformers < 4.57 无此子模块。

## 修改位置
`inference.py`

## 修改内容
1. `_parse_judge_scores`: `isinstance(item, dict)` 判断后再调 `.get()`；裸数字按位置当 id 取分；except 加 `AttributeError` 兜底
2. `qwen_load`: 优先 `from transformers.models.qwen3_vl`，ImportError 时回退到顶层 `from transformers import`

## 结果
Qwen 无论返回 dict 数组还是裸浮点数组都能正确解析；兼容不同 transformers 版本的导入路径。
