"""Jenkinser 配置工具 — 委托共享凭证 CLI。

用法:
    python skills/jenkinser/scripts/setup.py
    等价于 python ~/.claude/scripts/credentials_cli.py setup jenkinser
"""

import sys
from pathlib import Path

# 共享凭证库：仓库内按祖先目录定位，部署环境回退 ~/.claude/scripts
_scripts = next(
    (p / "scripts" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "credentials" / "__init__.py").exists()),
    Path.home() / ".claude" / "scripts",
)
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

from credentials.commands import cmd_setup, cmd_show
import argparse


def main() -> None:
    print("=" * 50)
    print("  Jenkinser — Jenkins 凭证配置工具")
    print("  （使用共享凭证管理）")
    print("=" * 50)
    print()

    args = argparse.Namespace(skill="jenkinser")

    cmd_setup(args)
    print()
    cmd_show(args)

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 部署、deploy、jenkins 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
