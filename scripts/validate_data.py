#!/usr/bin/env python3
"""独立数据校验入口：不导入应用、jieba、LLM，也不创建运行数据库。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
command = [sys.executable, str(ROOT / "scripts" / "build_database.py"), "--check"]
raise SystemExit(subprocess.run(command, cwd=ROOT, check=False).returncode)
