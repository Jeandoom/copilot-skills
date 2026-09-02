#!/usr/bin/env python3
"""共享凭证 CLI 启动器 — 任意 cwd/任意部署位置可用，替代 `python -m scripts.credentials`。

用法:
    python scripts/credentials_cli.py list
    python scripts/credentials_cli.py setup yuquer
    python ~/.claude/scripts/credentials_cli.py env langfuse
"""

import sys

from credentials.commands import main

if __name__ == "__main__":
    sys.exit(main())
