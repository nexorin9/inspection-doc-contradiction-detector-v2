"""
主程序入口

提供 python src/main.py 和 python -m src 两种调用方式。
实际逻辑委托给 cli.py 的 main() 函数。
"""

import sys
from pathlib import Path

# 当直接运行 python src/main.py 时，确保项目根目录在 sys.path 中
# 这样可以正确导入 src.cli
if __name__ == "__main__" and __package__ is None:
    # 获取项目根目录 (inspection-doc-contradiction-detector-v2/)
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    from src.cli import main
else:
    # 作为包运行时使用相对导入
    from .cli import main

if __name__ == "__main__":
    main()
