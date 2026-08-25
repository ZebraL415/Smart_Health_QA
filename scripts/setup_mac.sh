#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

if [ -n "${PYTHON_BIN:-}" ]; then
  SELECTED_PYTHON="$PYTHON_BIN"
else
  SELECTED_PYTHON=""
  for candidate in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(not ((3,10) <= sys.version_info[:2] <= (3,13)))'; then
      SELECTED_PYTHON="$candidate"
      break
    fi
  done
fi
if [ -z "$SELECTED_PYTHON" ]; then
  echo "未找到 Python 3.10—3.13，请安装后重试。"
  exit 1
fi
echo "使用 $($SELECTED_PYTHON --version)"
"$SELECTED_PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
echo "环境安装完成。"
