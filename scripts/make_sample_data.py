#!/usr/bin/env python3
# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Generate a small synthetic sample dataset for trying the UI without real photos.

Creates <out>/<species>/*.jpg — simple patterned JPEGs (two species, ~30
images each). The synthetic images will NOT produce meaningful face
detections; they exist so the import -> review -> export round-trip can be
exercised (and the review workbench can be tested with hand-drawn boxes).

Usage:
    python3 scripts/make_sample_data.py --out data/sample
"""
import argparse
import random
from pathlib import Path

from PIL import Image, ImageDraw


def make_face_like(rng: random.Random, size: int = 256) -> Image.Image:
    """A blob on a noisy background — plenty good enough for IO testing."""
    img = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(img)
    # noisy background
    for _ in range(4000):
        x, y = rng.randrange(size), rng.randrange(size)
        v = rng.randint(90, 190)
        d.point((x, y), fill=(v, v - 10, v - 20))
    # "face" ellipse
    cx, cy = size // 2, size // 2
    rx, ry = rng.randint(70, 100), rng.randint(80, 110)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(200, 170, 140),
              outline=(60, 40, 30), width=3)
    # two "eyes"
    for ex in (cx - 35, cx + 35):
        d.ellipse([ex - 12, cy - 30, ex + 12, cy - 6], fill=(30, 25, 25))
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/sample")
    ap.add_argument("--species", default="sample_species_a,sample_species_b")
    ap.add_argument("--per-species", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    out = Path(args.out)
    rng = random.Random(args.seed)
    n = 0
    for sp in [s.strip() for s in args.species.split(",") if s.strip()]:
        d = out / sp
        d.mkdir(parents=True, exist_ok=True)
        for i in range(args.per_species):
            make_face_like(rng).save(d / f"{sp}_{i:03d}.jpg", quality=88)
            n += 1
    print(f"wrote {n} synthetic images under {out}/")


if __name__ == "__main__":
    main()
