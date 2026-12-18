#!/usr/bin/env bash
# VlmAutoLabel — one-click environment setup & verification
# License: CC BY-NC 4.0 (see LICENSE).
#
# Usage:
#   bash scripts/setup_env.sh              # auto: CUDA torch if NVIDIA GPU detected, else CPU
#   bash scripts/setup_env.sh --cpu        # force CPU-only torch
#   bash scripts/setup_env.sh --cuda       # force CUDA torch
#   bash scripts/setup_env.sh --skip-tests # install only, don't run the test suite
#
# What it does:
#   1. checks python3 >= 3.10 and the venv module
#   2. creates ./.venv (reused if present)
#   3. installs torch (CPU or CUDA build) + requirements.txt + test deps
#   4. runs the test suite (CPU-only tests; no GPU needed)
#   5. prints next steps (model downloads, how to start the app)
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)
VENV="$ROOT/.venv"
MODE="auto"
RUN_TESTS=1

for arg in "$@"; do
  case "$arg" in
    --cpu) MODE="cpu" ;;
    --cuda) MODE="cuda" ;;
    --skip-tests) RUN_TESTS=0 ;;
    --help|-h) grep '^#' "$0" | head -16; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)"; exit 2 ;;
  esac
done

say()  { printf '\033[1;34m[setup]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[setup] ERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# ── 1. python check ────────────────────────────────────────────────────────
command -v python3 >/dev/null 2>&1 || fail "python3 not found (need >= 3.10)"
PYVER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || fail "python $PYVER too old — need >= 3.10 (CI matrix: 3.10 / 3.12)"
say "python $PYVER ok"

python3 -m venv --help >/dev/null 2>&1 || fail "venv module unavailable (install python3-venv)"

# ── 2. venv ────────────────────────────────────────────────────────────────
if [ -d "$VENV" ]; then
  say "reusing existing .venv"
else
  say "creating .venv"
  python3 -m venv "$VENV"
fi
VPY="$VENV/bin/python"
"$VPY" -m pip install --upgrade pip -q

# ── 3. torch (CPU or CUDA) ────────────────────────────────────────────────
if [ "$MODE" = "auto" ]; then
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    MODE="cuda"
  else
    MODE="cpu"
  fi
fi
if [ "$MODE" = "cuda" ]; then
  say "installing CUDA torch (default index) …"
  "$VPY" -m pip install torch -q
else
  say "installing CPU torch (~200 MB, much smaller than CUDA build) …"
  "$VPY" -m pip install torch --index-url https://download.pytorch.org/whl/cpu -q
fi
"$VPY" -c 'import torch' 2>/dev/null || fail "torch installation check failed"
say "torch $("$VPY" -c 'import torch; print(torch.__version__)') installed (mode: $MODE)"

# ── 4. requirements + test deps ────────────────────────────────────────────
say "installing requirements.txt …"
"$VPY" -m pip install -r requirements.txt -q
say "installing test deps (pytest, httpx) …"
"$VPY" -m pip install pytest httpx -q

# ── 5. tests ───────────────────────────────────────────────────────────────
if [ "$RUN_TESTS" = "1" ]; then
  say "running test suite (CPU-only, no GPU needed) …"
  "$VPY" -m pytest tests/ -q || fail "test suite failed — see output above"
else
  say "skipping tests (--skip-tests)"
fi

# ── 6. summary ─────────────────────────────────────────────────────────────
cat <<EOF

════════════════════════════════════════════════════════════
 ✓ Environment ready  (python $PYVER · torch mode: $MODE)

 Next steps:
   1. Download the two models (not distributed with this repo):
        nvidia/LocateAnything-3B  →  set LA_MODEL_PATH or use the web UI
        Qwen/Qwen3-VL-4B-Instruct →  set QWEN_MODEL_PATH or use the web UI
   2. Start the app:
        bash run.sh
      (or: $VPY -m uvicorn app:app --host 127.0.0.1 --port 8765)
   3. Open http://127.0.0.1:8765 and create a project from a folder of
      photos organized as <species-or-id>/<image files>.
════════════════════════════════════════════════════════════
EOF