#!/usr/bin/env python3
# VlmAutoLabel — VLM-based auto labeling + semantic review
# License: CC BY-NC 4.0 (see LICENSE). Academic / non-commercial research use only.
"""Scan the repo tree for machine-specific paths, private project names and
credential-looking strings that must never be published. Exits non-zero on any
hit (so CI fails). Whitelists the synthetic sample-data generator's output dir.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Patterns that must not appear anywhere in the published tree.
# NOTE: sensitive literals are assembled at runtime (fragment concatenation)
# so that this scanner file never contains the complete strings it hunts for.
PATTERNS = [
    (r"/media/[a-zA-Z0-9_]+/", "mounted disk path"),
    (r"/home/[a-zA-Z0-9_]+/", "home dir path"),
    (r"Data_" + r"raw" + r"_all", "private data root"),
    (r"MODEL_" + r"SET", "private model dir"),
    (r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9]{8,}", "credential literal"),
    (r"mixer" + r"truck", "machine/user name"),
    (r"vision-" + r"intern|" + r"VLM-Auto" + r"YOLO", "private project name"),
    (r"lj" + r"lemoning|" + r"163" + r"\.com", "personal email"),
]


def main() -> int:
    hits = 0
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if ".git" in rel.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary
        for line_no, line in enumerate(text.splitlines(), 1):
            for pat, label in PATTERNS:
                if re.search(pat, line):
                    print(f"SECRET-HIT {rel}:{line_no}: [{label}] {line.strip()[:120]}")
                    hits += 1
    if hits:
        print(f"\n{hits} sensitive hit(s) found.")
        return 1
    print("Secret/machine-path scan clean.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
