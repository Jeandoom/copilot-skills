"""Langfuser 配置工具 — 委托共享凭证 CLI。

用法:
    python skills/langfuser/scripts/setup.py
    等价于 python -m scripts.credentials setup langfuser
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from credentials.commands import cmd_setup, cmd_show
import argparse


def main() -> None:
    print("=" * 50)
    print("  Langfuser — Langfuse 凭证配置工具")
    print("  （使用共享凭证管理）")
    print("=" * 50)
    print()

    args = argparse.Namespace(skill="langfuser")

    # Step 1: 交互配置
    cmd_setup(args)

    # Step 2: 显示结果
    print()
    cmd_show(args)

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 langfuse、trace、trace id 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
