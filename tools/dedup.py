# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
#!/usr/bin/env python3
"""Two-pass image dedup tool for per-folder duplicate removal.

Pass 1 — MD5 exact match  (byte-identical files)
Pass 2 — dHash near-match  (Hamming distance ≤ 10, perceptually similar)

Only compares within the same folder (different folders = different species).
Keeps the larger file when duplicates are found.
Multi-threaded — folders processed concurrently.
"""

import argparse
import hashlib
import os
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

from PIL import Image

try:
    import imagehash
except ImportError:
    print("pip install imagehash", file=sys.stderr)
    sys.exit(1)

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}
DHASH_SIZE = 16
HAMMING_MAX = 10


def gather_folders(root: Path) -> list[Path]:
    """Return sorted list of leaf folders containing images."""
    folders = []
    for f in sorted(root.iterdir()):
        if not f.is_dir():
            continue
        if any(ff.suffix.lower() in EXTS for ff in f.iterdir() if ff.is_file()):
            folders.append(f)
    return folders


# ── Pass 1: MD5 exact duplicates ──────────────────────────────────────────

def _md5_folder(folder: Path, dry_run: bool) -> tuple[int, int, list[str]]:
    """MD5-dedup a single folder. Returns (removed, saved_bytes, log_lines)."""
    removed, saved_bytes = 0, 0
    logs = []
    seen: dict[str, Path] = {}

    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in EXTS or not path.is_file():
            continue
        try:
            h = hashlib.md5(path.read_bytes()).hexdigest()
        except OSError:
            continue
        if h in seen:
            existing = seen[h]
            if path.stat().st_size >= existing.stat().st_size:
                victim, keeper = existing, path
            else:
                victim, keeper = path, existing
            vsize = victim.stat().st_size
            if dry_run:
                logs.append(f"  [MD5] {victim}  (keep {keeper.name})")
            else:
                victim.unlink()
            removed += 1
            saved_bytes += vsize
            seen[h] = keeper
        else:
            seen[h] = path
    return removed, saved_bytes, logs


def md5_dedup(root: Path, dry_run: bool, workers: int) -> tuple[int, int]:
    """MD5 dedup across all folders in parallel."""
    folders = gather_folders(root)
    total = len(folders)
    removed, saved_bytes, done = 0, 0, 0
    print_lock = Lock()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_md5_folder, f, dry_run): f for f in folders}
        for fut in as_completed(futures):
            r, s, logs = fut.result()
            done += 1
            with print_lock:
                for line in logs:
                    print(line)
                print(f"\r  [{done}/{total}] folders scanned...", end="", flush=True)
            removed += r
            saved_bytes += s
    print()  # newline after progress
    return removed, saved_bytes


# ── Pass 2: dHash near-duplicates ─────────────────────────────────────────

def _dhash_folder(folder: Path, dry_run: bool, threshold: int) -> tuple[int, int, list[str]]:
    """dHash-dedup a single folder. Returns (removed, saved_bytes, log_lines)."""
    images = sorted(f for f in folder.iterdir()
                    if f.suffix.lower() in EXTS and f.is_file())
    if len(images) < 2:
        return 0, 0, []

    removed, saved_bytes = 0, 0
    logs = []

    # Compute all hashes
    hashes: list[tuple[imagehash.ImageHash, Path, int]] = []
    for path in images:
        try:
            img = Image.open(path).convert("L")
            h = imagehash.dhash(img, hash_size=DHASH_SIZE)
            hashes.append((h, path, path.stat().st_size))
        except Exception as e:
            print(f"  skip {path}: {e}", file=sys.stderr)

    # Compare within folder
    kept: list[tuple[imagehash.ImageHash, Path, int]] = []
    for h, path, size in hashes:
        dup_idx = None
        for i, (kh, kpath, ksize) in enumerate(kept):
            if h - kh <= threshold:
                dup_idx = i
                break
        if dup_idx is not None:
            if size > kept[dup_idx][2]:
                victim_path, victim_size = kept[dup_idx][1], kept[dup_idx][2]
                kept[dup_idx] = (h, path, size)
            else:
                victim_path, victim_size = path, size
            if dry_run:
                logs.append(f"  [dHash] {victim_path}  (keep {kept[dup_idx][1].name})")
            else:
                victim_path.unlink()
            removed += 1
            saved_bytes += victim_size
        else:
            kept.append((h, path, size))

    return removed, saved_bytes, logs


def dhash_dedup(root: Path, dry_run: bool, workers: int, threshold: int = HAMMING_MAX) -> tuple[int, int]:
    """dHash dedup across all folders in parallel."""
    folders = gather_folders(root)
    total = len(folders)
    removed, saved_bytes, done = 0, 0, 0
    print_lock = Lock()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_dhash_folder, f, dry_run, threshold): f for f in folders}
        for fut in as_completed(futures):
            r, s, logs = fut.result()
            done += 1
            with print_lock:
                for line in logs:
                    print(line)
                print(f"\r  [{done}/{total}] folders scanned...", end="", flush=True)
            removed += r
            saved_bytes += s
    print()  # newline after progress
    return removed, saved_bytes


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Per-folder image dedup (MD5 + dHash)")
    parser.add_argument("root", type=Path, help="Root directory containing class folders")
    parser.add_argument("--dry-run", action="store_true", help="Preview only, do not delete")
    parser.add_argument("--skip-md5", action="store_true", help="Skip MD5 exact dedup")
    parser.add_argument("--skip-dhash", action="store_true", help="Skip dHash near-dedup")
    parser.add_argument("--threshold", type=int, default=HAMMING_MAX,
                        help=f"dHash Hamming threshold (default {HAMMING_MAX})")
    parser.add_argument("--workers", type=int, default=min(8, (os.cpu_count() or 4)),
                        help="Number of parallel workers (default: min(8, cpu_count))")
    args = parser.parse_args()
    root = args.root.resolve()

    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        sys.exit(1)

    mode = "DRY-RUN" if args.dry_run else "LIVE"
    print(f"Dedup: {root}")
    print(f"Mode: {mode}  Workers: {args.workers}  Threshold: {args.threshold}")
    print()

    total_removed, total_bytes = 0, 0

    if not args.skip_md5:
        print("─ Pass 1/2: MD5 exact duplicates ─")
        removed, saved = md5_dedup(root, args.dry_run, args.workers)
        print(f"  {removed} files, {saved / 1024 / 1024:.1f} MB")
        total_removed += removed
        total_bytes += saved

    if not args.skip_dhash:
        print("\n─ Pass 2/2: dHash near-duplicates ─")
        removed, saved = dhash_dedup(root, args.dry_run, args.workers, args.threshold)
        print(f"  {removed} files, {saved / 1024 / 1024:.1f} MB")
        total_removed += removed
        total_bytes += saved

    print(f"\nTotal: {total_removed} duplicates, {total_bytes / 1024 / 1024:.1f} MB")
    if args.dry_run:
        print("DRY-RUN — no files deleted. Run without --dry-run to execute.")


if __name__ == "__main__":
    main()
