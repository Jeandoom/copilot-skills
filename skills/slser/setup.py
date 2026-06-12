#!/usr/bin/env python3
"""SLS Explorer 配置工具 — 交互式收集阿里云 SLS 配置并注入 Claude Code settings.json。

用法:
    python skills/sls-explorer/setup.py
"""

import json
import os
import platform
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")

# settings.json 路径
if platform.system() == "Windows":
    HOME = os.environ.get("USERPROFILE", os.path.expanduser("~"))
else:
    HOME = os.path.expanduser("~")

USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
PROJECT_SETTINGS = os.path.join(os.getcwd(), ".claude", "settings.json")

MCP_SERVER_NAME = "aliyun-sls"


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    defaults = {
        "sls_endpoint": "cn-hangzhou.log.aliyuncs.com",
        "access_key_id": "",
        "access_key_secret": "",
        "project": "",
        "logstore": "",
    }
    if os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        defaults.update(saved)
    return defaults


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"  ✅ 配置已保存到 {CONFIG_FILE}")


def mask_secret(value: str) -> str:
    """掩码显示 Secret，仅显示前 4 位。"""
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return value[:4] + "****"


def prompt_input(label: str, default: str = "", is_secret: bool = False) -> str:
    """交互式输入，支持默认值和掩码显示。"""
    display_default = mask_secret(default) if is_secret and default else default
    prompt_text = f"  {label}"
    if display_default:
        prompt_text += f" [{display_default}]"
    prompt_text += ": "

    value = input(prompt_text).strip()
    if not value and default:
        return default
    return value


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


def build_mcp_config(cfg: dict) -> dict:
    """构建 MCP Server 配置片段。"""
    return {
        "command": "npx",
        "args": ["-y", "@dong_tech/aliyun-sls-mcp"],
        "env": {
            "SLS_ENDPOINT": cfg["sls_endpoint"],
            "SLS_ACCESS_KEY_ID": cfg["access_key_id"],
            "SLS_ACCESS_KEY_SECRET": cfg["access_key_secret"],
            "SLS_PROJECT": cfg["project"],
            "SLS_LOGSTORE": cfg.get("logstore", ""),
        },
    }


def inject_mcp_config(settings_path: str, cfg: dict) -> None:
    """将 MCP Server 配置注入 settings.json。"""
    settings = load_settings(settings_path)
    if "mcpServers" not in settings:
        settings["mcpServers"] = {}

    settings["mcpServers"][MCP_SERVER_NAME] = build_mcp_config(cfg)
    save_settings(settings_path, settings)
    print(f"  ✅ MCP 配置已写入 {settings_path}")


def main() -> None:
    print("=" * 50)
    print("  SLS Explorer — 阿里云日志服务配置工具")
    print("=" * 50)
    print()

    # Step 1: 收集配置
    cfg = load_config()

    print("📝 请输入阿里云 SLS 配置（留空使用默认值/已有值）：")
    print()

    cfg["sls_endpoint"] = prompt_input(
        "SLS Endpoint", default=cfg["sls_endpoint"]
    )
    cfg["access_key_id"] = prompt_input(
        "Access Key ID", default=cfg["access_key_id"]
    )
    cfg["access_key_secret"] = prompt_input(
        "Access Key Secret", default=cfg["access_key_secret"], is_secret=True
    )
    cfg["project"] = prompt_input(
        "SLS Project", default=cfg["project"]
    )
    cfg["logstore"] = prompt_input(
        "SLS Logstore（可选，留空运行时选择）", default=cfg["logstore"]
    )

    # 校验必填项
    if not cfg["access_key_id"] or not cfg["access_key_secret"]:
        print("\n❌ Access Key ID 和 Secret 为必填项，请重新运行。")
        sys.exit(1)
    if not cfg["project"]:
        print("\n❌ SLS Project 为必填项，请重新运行。")
        sys.exit(1)

    # Step 2: 保存配置
    print()
    save_config(cfg)

    # Step 3: 选择安装级别
    print()
    print("📁 选择安装级别：")
    print(f"  1) 用户级（推荐）— {USER_SETTINGS}")
    print(f"  2) 项目级 — {PROJECT_SETTINGS}")
    print()

    choice = input("  请选择 [1/2，默认 1]: ").strip()
    settings_path = PROJECT_SETTINGS if choice == "2" else USER_SETTINGS

    # Step 4: 注入 MCP 配置
    print()
    inject_mcp_config(settings_path, cfg)

    # Step 5: 完成
    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  使用方式：")
    print("  1. 重启 Claude Code（使 MCP Server 生效）")
    print("  2. 在对话中使用触发词：查日志、看日志、SLS、线上报错")
    print()
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
