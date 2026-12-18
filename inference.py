# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Model inference wrappers — LA-3B (detection) + Qwen3-VL-4B (review).

Model configuration:
  LA-3B detection:   nvidia/LocateAnything-3B   (NVIDIA license, research use)
                     https://huggingface.co/nvidia/LocateAnything-3B
  Review judge:      Qwen/Qwen3-VL-4B-Instruct  (Apache-2.0)
                     https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct

Set the model directories via the LA_MODEL_PATH / QWEN_MODEL_PATH environment
variables, or at runtime from the web UI (Project -> Model settings). The
LA-3B model directory contains its own inference-engine code (batch_utils),
so point the variable at the full directory downloaded from Hugging Face.

The prompt template is injected by monkey-patching
batch_utils.hybrid_runtime._PROMPT before each detect call — the user has
full control over the annotation prompt without modifying LA-3B source files.
"""

import json
import logging
import os
import re
import sys
import threading
from pathlib import Path
from typing import Optional

logger = logging.getLogger("vlm")

# Global inference lock: la_detect injects _PROMPT via monkey-patching (process-
# level engine state), and Qwen generate is not thread-safe either. When
# pipelines for multiple projects run concurrently this lock serializes GPU
# inference, preventing prompt cross-contamination / interleaved generation.
# Within a single project's pipeline, internal concurrency is unaffected.
_inference_lock = threading.RLock()

# Reduce CUDA memory fragmentation (set before any torch import)
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import torch
from PIL import Image, ImageDraw, ImageFont


def get_gpu_memory_gb(device: str = "cuda:0") -> float:
    """Return free GPU memory in GB. Returns 0 if CUDA unavailable."""
    try:
        free, _ = torch.cuda.mem_get_info(device)
        return free / (1024 ** 3)
    except Exception:
        return 0.0

# ── LA-3B ─────────────────────────────────────────────────────────────────
# No hardcoded default: set LA_MODEL_PATH (env) or via the web UI.
_DEFAULT_LA_PATH = os.environ.get("LA_MODEL_PATH", "")
_la_model_path = _DEFAULT_LA_PATH
_la_loaded = False

def set_la_model_path(path: str):
    global _la_model_path, _la_loaded
    if path and Path(path).is_dir():
        _la_model_path = path
        if _la_loaded:
            unload_la()
        return True
    return False

def get_la_model_path() -> str:
    return _la_model_path

# Annotation instruction templates — the detection target is appended by
# LA-3B's engine as ``_PROMPT + query + "."``.
# No trailing spaces: la_detect() adds exactly one space when injecting.
# Default instruction (consistent with historical annotation data):
#   target="head" → "Detect the head."
PROMPT_PREFIX = "Detect the"
# LA-3B official instruction template (the engine's built-in _PROMPT default,
# selectable in the web UI):
#   → "Locate all the instances that matches the following description: head."
LA_OFFICIAL_PROMPT = "Locate all the instances that matches the following description:"


def la_load():
    """Load LA-3B using its built-in batch_utils (lazy, idempotent).

    Holds _inference_lock for the whole body — check+load is atomic, which
    eliminates the double-load race when two projects start pipelines
    concurrently (RLock is reentrant: safe to call from la_detect while the
    lock is already held on the same thread).
    """
    global _la_loaded
    with _inference_lock:
        if _la_loaded:
            return

        if not _la_model_path or not Path(_la_model_path).is_dir():
            raise RuntimeError(
                "LA-3B model path is not configured. Download "
                "nvidia/LocateAnything-3B from "
                "https://huggingface.co/nvidia/LocateAnything-3B, then set the "
                "LA_MODEL_PATH environment variable or choose the model "
                "directory in the web UI (Project -> Model settings)."
            )

        os.environ["LA_FLASH_MODEL"] = _la_model_path
        os.environ["LA_FLASH_ATTN"] = "sdpa"
        # flash-attn ships with the environment; MoonViT uses it during vision encode
        if _la_model_path not in sys.path:  # guard against duplicates on model switch
            sys.path.insert(0, _la_model_path)

        from batch_utils import load
        load()
        _la_loaded = True


def la_detect(images: list[Image.Image], target: str,
              prompt_prefix: str = "") -> list[list[dict]]:
    """Run LA-3B detection on images with a single detection target.

    The detection target (e.g. ``"head"``) replaces the query in LA-3B's
    ``_PROMPT + query + "."`` prompt assembly, while *prompt_prefix* (if
    given) replaces the ``_PROMPT`` instruction text.

    Args:
        images: PIL Images (resized externally if needed).
        target: what to detect, e.g. ``"head"``.
        prompt_prefix: override the instruction prefix (default: PROMPT_PREFIX).

    Returns:
        List of lists of ``{class_name, bbox, confidence}`` dicts.
    """
    # LA-3B engine constructs: _PROMPT + query + "."
    # Fix: prefix goes in _PROMPT, target goes in query (pairs) — not both.
    prefix = prompt_prefix.strip() if prompt_prefix else PROMPT_PREFIX

    # The batch_utils import must happen AFTER la_load() — la_load puts the
    # model directory on sys.path; importing first fails with ModuleNotFoundError
    # on the very first call. Load + generate are atomic under the lock (RLock
    # reentrant) so an unload from another project can never slip in between.
    with _inference_lock:  # _PROMPT is engine-global state; serialized across projects
        la_load()
        import batch_utils.hybrid_runtime as rt
        _saved = rt._PROMPT
        rt._PROMPT = prefix + " "

        try:
            from batch_utils import generate_batch_hybrid
            texts = generate_batch_hybrid(
                [(im, target) for im in images],
                temperature=0.0,
                max_new_tokens=4096,
                scheduler="eager",
            )
        except RuntimeError as e:
            if any(x in str(e) for x in ("CUDA", "cuda", "launch timed out")):
                logger.warning(f"LA-3B CUDA 超时，清理后重试: {e}")
                torch.cuda.empty_cache()
                torch.cuda.synchronize()
                try:
                    texts = generate_batch_hybrid(
                        [(im, target) for im in images],
                        temperature=0.0,
                        max_new_tokens=4096,
                        scheduler="eager",
                    )
                except RuntimeError as e2:
                    logger.error(f"LA-3B 重试仍失败: {e2}")
                    raise
            else:
                raise
        finally:
            rt._PROMPT = _saved

    return [_parse_boxes(t) for t in texts]


def _parse_boxes(text: str) -> list[dict]:
    """Parse LA-3B output. Supports <ref>, <box>, and optional <conf> tags."""
    boxes = []
    current_class = ""
    last_conf = None
    token_pat = re.compile(
        r"<ref>[^<]+</ref>|<box><\d+><\d+><\d+><\d+></box>|<conf>[\d.]+</conf>"
    )
    for token in token_pat.findall(text):
        if token.startswith("<ref>"):
            m = re.match(r"<ref>([^<]+)</ref>", token)
            if m:
                current_class = m.group(1).strip()
        elif token.startswith("<box>"):
            m = re.match(r"<box><(\d+)><(\d+)><(\d+)><(\d+)></box>", token)
            if m and current_class:
                x1, y1, x2, y2 = (int(v) / 1000.0 for v in m.groups())
                x1, x2 = max(0, min(1, x1)), max(0, min(1, x2))
                y1, y2 = max(0, min(1, y1)), max(0, min(1, y2))
                if x2 > x1 and y2 > y1:
                    w, h = x2 - x1, y2 - y1
                    # ponytail: 过滤微尘框(<0.01%)和极端框(>95%面积或单边>95%)
                    if w * h >= 0.0001 and w * h <= 0.95 and w <= 0.95 and h <= 0.95:
                        boxes.append({
                            "class_name": current_class,
                            "bbox": [x1, y1, x2, y2],
                            "confidence": last_conf,
                        })
                    last_conf = None
        elif token.startswith("<conf>"):
            m = re.match(r"<conf>([\d.]+)</conf>", token)
            if m:
                try:
                    last_conf = float(m.group(1))
                except ValueError:
                    last_conf = None
    return boxes


def unload_la():
    """Free LA-3B from GPU memory aggressively.

    Holds _inference_lock — waits for any in-flight generation batch to finish
    before deleting the model objects (no use-after-free across projects).
    """
    global _la_loaded
    with _inference_lock:
        if not _la_loaded:
            return
        _la_loaded = False
        import gc
        import batch_utils.hybrid_runtime as rt
        if rt._model is not None:
            del rt._model
            del rt._tok
            del rt._proc
        rt._model = rt._tok = rt._proc = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()


# ── Qwen3-VL-4B review — overlay-based judging ──────────────────────────

# No hardcoded default: set QWEN_MODEL_PATH (env) or via the web UI.
_DEFAULT_QWEN_PATH = os.environ.get("QWEN_MODEL_PATH", "")
_qwen_model_path = _DEFAULT_QWEN_PATH
_qwen_model = _qwen_processor = None
_QWEN_MAX_SIDE = 1280  # downscale large images before sending to judge

# ── Crop 审核配置 ─────────────────────────────────────────────────────
CROP_EXPAND = 0.2   # bbox 扩大 20%
CROP_SIZE = 448     # 默认 448px，可配置 224/448/640


def crop_head(image: Image.Image, box: dict, expand=CROP_EXPAND, size=CROP_SIZE) -> Image.Image:
    """Crop bbox from image with expansion, resize to fixed size."""
    w, h = image.size
    x1, y1, x2, y2 = box["bbox"]
    bw, bh = x2 - x1, y2 - y1
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    new_bw, new_bh = bw * (1 + expand), bh * (1 + expand)
    x1 = max(0, cx - new_bw / 2)
    y1 = max(0, cy - new_bh / 2)
    x2 = min(1, cx + new_bw / 2)
    y2 = min(1, cy + new_bh / 2)
    crop = image.crop((int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)))
    return crop.resize((size, size), Image.LANCZOS)


def draw_target_box(crop: Image.Image, expand=CROP_EXPAND) -> Image.Image:
    """Draw red border on crop to indicate which box is being evaluated."""
    draw = ImageDraw.Draw(crop)
    w, h = crop.size
    scale = 1 + expand
    half_orig = (1 / scale) / 2
    margin_x = (1 - half_orig * 2) / 2 * w
    margin_y = (1 - half_orig * 2) / 2 * h
    draw.rectangle(
        [margin_x, margin_y, w - margin_x, h - margin_y],
        outline="#ff0000", width=3
    )
    return crop


def set_qwen_model_path(path: str):
    global _qwen_model_path, _qwen_model, _qwen_processor
    if path and Path(path).is_dir():
        _qwen_model_path = path
        if _qwen_model is not None:
            unload_qwen()
        return True
    return False


def get_qwen_model_path() -> str:
    return _qwen_model_path


def _resize_for_judge(image: Image.Image) -> Image.Image:
    """Downscale if longest side exceeds _QWEN_MAX_SIDE."""
    w, h = image.size
    if max(w, h) > _QWEN_MAX_SIDE:
        scale = _QWEN_MAX_SIDE / max(w, h)
        return image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return image


def _draw_overlay(image: Image.Image, boxes: list[dict]) -> Image.Image:
    """Draw numbered bounding boxes on the image for the judge to evaluate.

    Showing the judge the actual drawn boxes with numbers is more reliable
    than handing raw coordinates.
    """
    img = image.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
    except (OSError, IOError):
        font = ImageFont.load_default()

    colors = ["#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231",
              "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4"]

    for i, box in enumerate(boxes):
        x1, y1, x2, y2 = box["bbox"]
        px1, py1 = int(x1 * w), int(y1 * h)
        px2, py2 = int(x2 * w), int(y2 * h)
        color = colors[i % len(colors)]
        draw.rectangle([px1, py1, px2, py2], outline=color, width=3)
        # Number label
        label = f"#{i}"
        bbox_text = draw.textbbox((px1, py1), label, font=font)
        draw.rectangle(bbox_text, fill=color)
        draw.text((px1, py1), label, fill="white", font=font)

    return img


def qwen_load():
    """Load Qwen3-VL-4B (lazy, idempotent).

    Holds _inference_lock — check+load is atomic (no double-load race).
    """
    global _qwen_model, _qwen_processor
    with _inference_lock:
        if _qwen_model is not None:
            return
        _qwen_load_inner()


def _qwen_load_inner():
    """Inner loader — must be called with _inference_lock held."""
    global _qwen_model, _qwen_processor
    if not _qwen_model_path or not Path(_qwen_model_path).is_dir():
        raise RuntimeError(
            "Qwen3-VL model path is not configured. Download "
            "Qwen/Qwen3-VL-4B-Instruct from "
            "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct, then set the "
            "QWEN_MODEL_PATH environment variable or choose the model "
            "directory in the web UI (Project -> Model settings)."
        )

    from transformers import AutoProcessor
    try:
        from transformers.models.qwen3_vl import Qwen3VLForConditionalGeneration
    except ImportError:
        # transformers < 4.57: try top-level
        from transformers import Qwen3VLForConditionalGeneration

    _qwen_processor = AutoProcessor.from_pretrained(_qwen_model_path, trust_remote_code=True)
    _qwen_model = Qwen3VLForConditionalGeneration.from_pretrained(
        _qwen_model_path,
        dtype=torch.bfloat16,
        trust_remote_code=True,
    ).to("cuda").eval()


def _build_review_message(overlay: Image.Image, boxes: list[dict],
                           system_msg: str = "", user_prompt: str = "") -> dict:
    """Build a chat message dict for crop review.

    Args:
        overlay: The crop image (with optional red target box).
        boxes: List of {'class_name', 'bbox'} — single box for crop mode.
        system_msg: Custom system message override.
        user_prompt: Custom user prompt override.
    """
    if user_prompt:
        text = user_prompt
    else:
        # 单框 crop: 提示框内目标类别
        cls_hint = f'红框内的预测类别: {boxes[0]["class_name"]}\n\n' if boxes else ""
        text = cls_hint + DEFAULT_REVIEW_PROMPT
    return {
        "role": "user",
        "content": [
            {"type": "image", "image": overlay},
            {"type": "text", "text": text},
        ],
    }


SYSTEM_MSG = {
    "role": "system",
    "content": [{"type": "text", "text": (
        "You are a strict data curator. Follow the user's instructions exactly. "
        "Return ONLY the requested JSON array. No greetings, no explanations."
    )}],
}

SCORE_MAP = {"valid": 0.9, "unsure": 0.3, "reject": 0.0}

# 默认审核提示词模板（中文，Qwen3-VL 稳定优先）
DEFAULT_REVIEW_PROMPT = (
    "判断裁剪后的图片（红框内为目标）。回答 3 个问题：\n\n"
    "1. 灵长类头部？(yes/no/unsure)\n"
    "   'yes' = 清晰可见的猴子/猿/狐猴头部\n"
    "   'no' = 人体、狗、猫、后脑勺、躯干、空背景\n"
    "   'unsure' = 确实无法判断\n\n"
    "2. 个体识别信息？(yes/partial/no)\n"
    "   'yes' = 至少一只眼睛、鼻子、或独特面部毛色/花纹可见\n"
    "   'partial' = 只有一只眼可见、或脸部部分遮挡但有识别特征\n"
    "   'no' = 后脑勺、太远、完全被遮挡\n\n"
    "3. 训练质量？(yes/no)\n"
    "   'yes' = 可用于训练，允许轻微模糊、遮挡、运动模糊\n"
    "   'no' = 极模糊、严重噪点、过暗、完全不可用\n\n"
    "示例：\n"
    "- 侧脸+一只眼+鼻子+肩膀 → q1:yes, q2:yes, q3:yes\n"
    "- 正脸半藏在叶后，一只眼可见 → q1:yes, q2:partial, q3:yes\n"
    "- 清晰后脑勺，无面部 → q1:no, q2:no, q3:yes\n"
    "- 模糊棕色斑块，无特征 → q1:unsure, q2:no, q3:no\n\n"
    "只返回单个框(id=0)的 JSON：\n"
    '[{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]'
)


def qwen_review_batch(items: list[tuple[Image.Image, list[dict]]],
                       system_msg: dict | None = None,
                       user_prompt: str = "") -> list[list[dict]]:
    """Batch-review multiple images. Each *items* entry is (image, boxes).

    Args:
        items: List of (image, [boxes]) tuples.
        system_msg: Override SYSTEM_MSG dict (default: 4-class primate head).
        user_prompt: Override user prompt text (default: 4-class criteria).

    Returns:
        A list aligned with *items*, each a list of boxes with
        ``judge_score`` populated.
    """
    qwen_load()
    if not items:
        return []

    sys_msg = system_msg if system_msg else SYSTEM_MSG

    overlays = []
    prompts = []
    box_counts = []
    for image, boxes in items:
        if not boxes:
            overlays.append(None)
            prompts.append("")
            box_counts.append(0)
            continue
        image = _resize_for_judge(image)
        ov = _draw_overlay(image, boxes)
        msg = _build_review_message(ov, boxes, user_prompt=user_prompt)
        conv = [sys_msg, msg]
        txt = _qwen_processor.apply_chat_template(conv, tokenize=False, add_generation_prompt=True)
        overlays.append(ov)
        prompts.append(txt)
        box_counts.append(len(boxes))

    # Filter out images with no boxes
    active = [(i, overlays[i], prompts[i]) for i in range(len(items)) if box_counts[i] > 0]
    if not active:
        return [b for _, b in [(i, items[i][1]) for i in range(len(items))]]

    indices, ovs, txts = zip(*active)

    inputs = _qwen_processor(
        text=list(txts), images=list(ovs), padding=True, return_tensors="pt",
    ).to("cuda")

    def _run_generation():
        with torch.inference_mode(), _inference_lock:  # shared model instance
            if _qwen_model is None:  # in-lock fallback load: "load+generate"
                qwen_load()          # atomic — no unload can slip in between
            ids = _qwen_model.generate(
                **inputs, max_new_tokens=128, temperature=0.1, top_p=0.9,
            )
            input_len = inputs.input_ids.shape[1]
            return _qwen_processor.batch_decode(
                ids[:, input_len:], skip_special_tokens=True
            )

    try:
        responses = _run_generation()
    except RuntimeError as e:
        if "CUDA" in str(e) or "cuda" in str(e) or "launch timed out" in str(e):
            logger.warning(f"CUDA 超时，清理后重试: {e}")
            torch.cuda.empty_cache()
            torch.cuda.synchronize()
            try:
                responses = _run_generation()
            except RuntimeError as e2:
                logger.error(f"重试仍失败，卸载 Qwen 恢复: {e2}")
                unload_qwen()
                raise
        else:
            raise

    # ── 分发审核结果到各个框 ──
    results = []
    result_map = {}
    for idx, response in zip(indices, responses):
        parsed_list = _parse_judge_scores(response, box_counts[idx])
        bs = items[idx][1]
        for i, b in enumerate(bs):
            if i < len(parsed_list):
                b["judge"] = parsed_list[i]               # 完整 q1/q2/q3/label/score
                b["judge_score"] = parsed_list[i]["score"]  # 兼容旧字段
            else:
                b["judge"] = {"label": "unsure", "score": 0.3, "usable": False,
                              "q1": "error", "q2": "error", "q3": "error"}
                b["judge_score"] = 0.3
        result_map[idx] = bs

    for i in range(len(items)):
        results.append(result_map.get(i, items[i][1]))
    return results


def qwen_review(image: Image.Image, boxes: list[dict],
                class_descriptions: dict[str, str] | None = None) -> list[dict]:
    """Score boxes via Qwen3-VL-4B (single image, delegates to batch)."""
    return qwen_review_batch([(image, boxes)])[0]


def _parse_judge_scores(text: str, expected: int) -> list[dict]:
    """Parse Qwen3-VL 三步提问法回答，返回 q1/q2/q3/label/score/usable 字典列表。

    输出格式:
      [{"id":0, "q1":"yes", "q2":"yes", "q3":"yes"}]
      → [{"q1":"yes","q2":"yes","q3":"yes","label":"valid","score":0.9,"usable":True}]
    """
    fallback = lambda: [{
        "q1": "unknown", "q2": "unknown", "q3": "unknown",
        "label": "unsure", "score": 0.3, "usable": False
    } for _ in range(expected)]

    try:
        json_match = re.search(r'\[.*\]', text, re.DOTALL)
        if not json_match:
            # 正则兜底：直接找 q1/q2/q3 关键词
            q1 = re.search(r'q1[\s:"]+(yes|no|unsure)', text, re.I)
            q2 = re.search(r'q2[\s:"]+(yes|partial|no)', text, re.I)
            q3 = re.search(r'q3[\s:"]+(yes|no)', text, re.I)
            q1_val = q1.group(1).lower() if q1 else "unknown"
            q2_val = q2.group(1).lower() if q2 else "unknown"
            q3_val = q3.group(1).lower() if q3 else "unknown"
            raw_data = [{"q1": q1_val, "q2": q2_val, "q3": q3_val}]
        else:
            data = json.loads(json_match.group())
            raw_data = data if isinstance(data, list) else [data]

        results = []
        for i in range(expected):
            item = raw_data[i] if i < len(raw_data) else {}
            q1 = str(item.get("q1", "unknown")).lower()
            q2 = str(item.get("q2", "unknown")).lower()
            q3 = str(item.get("q3", "unknown")).lower()

            # 三分类映射逻辑
            if q1 in ("no", "unsure"):
                label, score, usable = "reject", 0.0, False
            elif q1 == "yes" and q2 == "yes" and q3 == "yes":
                label, score, usable = "valid", 0.9, True
            else:
                # q1=yes 但 q2=partial/no 或 q3=no → 待审
                label, score, usable = "unsure", 0.3, False

            results.append({
                "q1": q1, "q2": q2, "q3": q3,
                "label": label, "score": score, "usable": usable,
            })
        return results

    except Exception as e:
        logger.warning(f"解析审核结果失败: {e}, 原始文本: {text[:200]}")
        return fallback()


def unload_qwen():
    """Free Qwen3-VL from GPU memory aggressively.

    Holds _inference_lock — waits for any in-flight generation batch to finish.
    """
    global _qwen_model, _qwen_processor
    import gc
    with _inference_lock:
        if _qwen_model is not None:
            del _qwen_model
            del _qwen_processor
        _qwen_model = _qwen_processor = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        torch.cuda.ipc_collect()


_HERE = Path(__file__).resolve().parent
HARD_SAMPLE_DIR = _HERE / "data" / "hard_samples"


# Hard-sample mining is currently FROZEN (disabled by default). Flip to True
# to re-enable automatic saving of review-queue crops under data/hard_samples/.
HARD_SAMPLES_ENABLED = False


def save_hard_sample(crop_img: Image.Image, classification: str,
                     image_id: str, ann_id: str, species: str,
                     base_dir: str = None):
    """Save a hard sample crop for future training (non-blocking).

    No-op while HARD_SAMPLES_ENABLED is False.
    """
    if not HARD_SAMPLES_ENABLED:
        return
    if classification not in ("partial", "unsure"):
        return
    if base_dir is None:
        base_dir = str(Path(__file__).parent / "data" / "hard_samples")
    dest = Path(base_dir) / classification / (species or "unknown")
    try:
        dest.mkdir(parents=True, exist_ok=True)
        crop_img.save(str(dest / f"{image_id}_{ann_id}.jpg"), quality=95)
    except Exception as e:
        # Non-blocking: log and continue
        import logging
        logging.getLogger("vlm").warning(f"保存困难样本失败: {e}")
