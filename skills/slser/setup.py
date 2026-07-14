#!/usr/bin/env python3
"""SLS Explorer 配置工具 — 交互式收集阿里云 SLS 配置。

凭证统一存入共享凭证库（~/.claude/credentials.env，字段 SLS_*），
同时把凭证注入 Claude Code settings.json 的 mcpServers.aliyun-sls.env
（MCP Server 运行时需要环境变量）。

用法:
    python skills/slser/setup.py
"""

import json
import os
import platform
import sys
from pathlib import Path

# 接入共享凭证管理：scripts/credentials
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from credentials.commands import cmd_setup, mask  # noqa: E402
from credentials.store import get_credential, save_credential  # noqa: E402
from credentials.errors import CredentialNotFound  # noqa: E402
import argparse  # noqa: E402

# settings.json 路径
if platform.system() == "Windows":
    HOME = os.environ.get("USERPROFILE", os.path.expanduser("~"))
else:
    HOME = os.path.expanduser("~")

USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
PROJECT_SETTINGS = os.path.join(os.getcwd(), ".claude", "settings.json")

MCP_SERVER_NAME = "aliyun-sls"

# 共享凭证库中的字段（SLS_ 前缀）
SLS_FIELDS = ["ENDPOINT", "ACCESS_KEY_ID", "ACCESS_KEY_SECRET", "PROJECT", "LOGSTORE"]
# 凭证库字段 → MCP env 变量名 的映射
SLS_FIELD_TO_ENV = {
    "ENDPOINT": "SLS_ENDPOINT",
    "ACCESS_KEY_ID": "SLS_ACCESS_KEY_ID",
    "ACCESS_KEY_SECRET": "SLS_ACCESS_KEY_SECRET",
    "PROJECT": "SLS_PROJECT",
    "LOGSTORE": "SLS_LOGSTORE",
}


def load_settings(path: str) -> dict:
    """加载 settings.json，不存在则返回空 dict。"""
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_settings(path: str, data: dict) -> None:
    """保存 settings.json，自动创建目录。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def build_mcp_config() -> dict:
    """从共享凭证库读取 SLS 凭证，构建 MCP Server 配置片段。"""
    env = {}
    for field in SLS_FIELDS:
        try:
            value = get_credential("SLS", field)
        except CredentialNotFound:
            value = ""
        env[SLS_FIELD_TO_ENV[field]] = value
    return {
        "command": "npx",
        "args": ["-y", "@dong_tech/aliyun-sls-mcp"],
        "env": env,
    }


def inject_mcp_config(settings_path: str) -> None:
    """将 MCP Server 配置注入 settings.json。"""
    settings = load_settings(settings_path)
    if "mcpServers" not in settings:
        settings["mcpServers"] = {}

    settings["mcpServers"][MCP_SERVER_NAME] = build_mcp_config()
    save_settings(settings_path, settings)
    print(f"  ✅ MCP 配置已写入 {settings_path}")


def _reconfigure(sys_stdout_reconfigure=True):
    """重配 stdout 为 utf-8（Windows GBK 兼容）。"""
    if sys_stdout_reconfigure:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass


def main() -> None:
    _reconfigure()
    print("=" * 50)
    print("  SLS Explorer — 阿里云日志服务配置工具")
    print("  （凭证统一存入共享凭证库 SLS_*）")
    print("=" * 50)
    print()

    # Step 1: 交互式配置凭证（写入共享凭证库 ~/.claude/credentials.env）
    cmd_setup(argparse.Namespace(skill="slser"))

    # Step 2: 选择安装级别
    print()
    print("📁 选择 MCP 配置安装级别：")
    print(f"  1) 用户级（推荐）— {USER_SETTINGS}")
    print(f"  2) 项目级 — {PROJECT_SETTINGS}")
    print()

    choice = input("  请选择 [1/2，默认 1]: ").strip()
    settings_path = PROJECT_SETTINGS if choice == "2" else USER_SETTINGS

    # Step 3: 从凭证库读取并注入到 settings.json
    print()
    inject_mcp_config(settings_path)

    # Step 4: 完成
    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  凭证已存入共享凭证库（~/.claude/credentials.env，SLS_* 字段）")
    print("  MCP 配置已注入 settings.json")
    print()
    print("  使用方式：")
    print("  1. 重启 Claude Code（使 MCP Server 生效）")
    print("  2. 在对话中使用触发词：查日志、看日志、SLS、线上报错")
    print()
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
