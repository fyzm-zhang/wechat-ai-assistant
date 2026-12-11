#!/usr/bin/env python3
"""兼容入口脚本：支持直接通过 `python main.py` 运行公众号 AI 助手。"""

from pathlib import Path
import sys

# 确保未执行 pip install -e . 时也能直接导入 src/ 下的包
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
