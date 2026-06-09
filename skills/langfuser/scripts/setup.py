#!/usr/bin/env python3
"""Langfuser 配置工具 — 交互式收集 Langfuse 配置并写入 config.json。

用法:
    python skills/langfuser/scripts/setup.py
"""

import json
import os
import platform
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(os.path.dirname(SCRIPT_DIR), "config.json")

DEFAULTS = {
    "langfuse_public_key": "",
    "langfuse_secret_key": "",
    "langfuse_host": "https://cloud.langfuse.com",
    "langfuse_environment": "production",
}


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    cfg = dict(DEFAULTS)
    if os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        cfg.update(saved)
    return cfg


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"  ✅ 配置已保存到 {CONFIG_FILE}")


def mask_secret(value: str) -> str:
    """掩码显示 Secret，仅显示前 8 位。"""
    if not value:
        return ""
    if len(value) <= 8:
        return "****"
    return value[:8] + "****"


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


def main() -> None:
    print("=" * 50)
    print("  Langfuser — Langfuse 配置工具")
    print("=" * 50)
    print()

    cfg = load_config()

    print("📝 请输入 Langfuse 配置（留空使用默认值/已有值）：")
    print()

    cfg["langfuse_public_key"] = prompt_input(
        "Public Key", default=cfg["langfuse_public_key"]
    )
    cfg["langfuse_secret_key"] = prompt_input(
        "Secret Key", default=cfg["langfuse_secret_key"], is_secret=True
    )
    cfg["langfuse_host"] = prompt_input(
        "Host URL", default=cfg["langfuse_host"]
    )
    cfg["langfuse_environment"] = prompt_input(
        "Environment（如 production、uat、bug-killer）", default=cfg["langfuse_environment"]
    )

    if not cfg["langfuse_public_key"] or not cfg["langfuse_secret_key"]:
        print("\n❌ Public Key 和 Secret Key 为必填项，请重新运行。")
        sys.exit(1)
    if not cfg["langfuse_host"]:
        print("\n❌ Host URL 为必填项，请重新运行。")
        sys.exit(1)

    print()
    save_config(cfg)

    # 检查 langfuse SDK
    print()
    try:
        import langfuse  # noqa: F401
        print(f"  ✅ langfuse SDK 已安装 ({langfuse.__version__})")
    except ImportError:
        print("  ⚠️  langfuse SDK 未安装，首次使用时 Claude 会自动安装：")
        print("      pip install langfuse")

    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  使用方式：")
    print("  1. 在对话中使用触发词：查 trace、查 session、LLM 延迟、模型报错")
    print("  2. 如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
