"""
包入口

支持 python -m src 或 python src/__main__.py 调用 CLI。
"""

import sys
from pathlib import Path

# 当直接运行 python src/__main__.py 时，确保项目根目录在 sys.path 中
if __name__ == "__main__" and __package__ is None:
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    from src.cli import main
else:
    from .cli import main

if __name__ == "__main__":
    main()
