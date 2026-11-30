#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# 自动激活 venv，没有则创建
VENV_DIR="venv"
if [ ! -d "$VENV_DIR" ]; then
    echo ">>> 创建虚拟环境..."
    python3 -m venv "$VENV_DIR"
fi
source "$VENV_DIR/bin/activate"

# 依赖检查
if ! python3 -c "import uvicorn" 2>/dev/null; then
    echo ">>> 安装依赖..."
    pip install -r requirements.txt -q
fi

echo ">>> 启动服务: http://127.0.0.1:8000"
exec python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
