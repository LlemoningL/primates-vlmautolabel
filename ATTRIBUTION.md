# Attribution & Third-Party Licenses

VlmAutoLabel is licensed under [CC BY-NC 4.0](LICENSE) (academic /
non-commercial research use; see LICENSE for the full legal code).

This project runs on top of two separately licensed models. The models
themselves are **not distributed with this repository** — download them
from Hugging Face and point `LA_MODEL_PATH` / `QWEN_MODEL_PATH` at them:

| Component | Source | License | Notes |
|-----------|--------|---------|-------|
| LA-3B detection model | [nvidia/LocateAnything-3B](https://huggingface.co/nvidia/LocateAnything-3B) | NVIDIA License (research use) | The model directory ships its own inference-engine code (`batch_utils`, `modeling_*`); this repo imports it at runtime from the directory you specify. Subject to NVIDIA's terms. |
| Review judge model | [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) | Apache-2.0 | Loaded via `transformers`. |
| `transformers`, `torch`, `fastapi`, etc. | see `requirements.txt` | their respective open-source licenses | Standard upstream projects. |

## How the models are used

- **Detection (LA-3B):** open-vocabulary object detection. The app injects a
  prompt such as *"Detect the head."* (instruction template configurable:
  default / LA-3B official / custom) and parses the model's `<box>`/`<ref>`
  output into candidate bounding boxes.
- **Review (Qwen3-VL-4B):** each candidate box is cropped (448 px, +20 %
  expansion, red target border) and judged by a structured semantic prompt
  (valid / partial / unsure / reject). The judge evaluates *annotation
  quality only* — it does not identify the species — to avoid species
  priors biasing the review.

## Upstream acknowledgements

- LocateAnything (NVIDIA) for the parallel-box-decoding grounding model.
- Qwen team (Alibaba) for Qwen3-VL.
- The DINOv2-based PrimateID fine-tuning framework that consumes the COCO
  exports produced by this pipeline is developed as a separate project.
