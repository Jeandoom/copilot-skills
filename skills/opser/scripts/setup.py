#!/usr/bin/env python3
"""Ops 配置工具 — 交互式收集 Ops 平台用户名密码并保存到 config.json。

用法:
    python skills/opser/scripts/setup.py
"""

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    defaults = {"username": "", "password": ""}
    if CONFIG_FILE.exists():
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        defaults.update(saved)
    return defaults


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  ✅ 配置已保存到 {CONFIG_FILE}")


def mask(value: str) -> str:
    """掩码显示，仅显示前 2 位。"""
    if not value:
        return ""
    if len(value) <= 2:
        return "****"
    return value[:2] + "****"


def prompt(label: str, default: str = "", is_secret: bool = False) -> str:
    """交互式输入，支持默认值和掩码显示。"""
    display = mask(default) if is_secret and default else default
    text = f"  {label}"
    if display:
        text += f" [{display}]"
    text += ": "
    value = input(text).strip()
    return value if value else default


def main() -> None:
    print("=" * 50)
    print("  Ops 平台配置工具")
    print("=" * 50)
    print()
    print("📝 请输入 Ops 平台凭据（留空使用已有值）：")
    print()

    cfg = load_config()
    cfg["username"] = prompt("用户名（工号）", default=cfg["username"])
    cfg["password"] = prompt("密码", default=cfg["password"], is_secret=True)

    if not cfg["username"] or not cfg["password"]:
        print("\n❌ 用户名和密码为必填项，请重新运行。")
        sys.exit(1)

    save_config(cfg)

    # 验证登录
    print()
    print("🔍 验证登录...")
    try:
        import requests
        resp = requests.post(
            "https://ops.maycur.com/api/token/",
            json={"username": cfg["username"], "password": cfg["password"]},
            headers={"content-type": "application/json"},
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ 登录验证成功！")
        else:
            print(f"  ⚠️  登录返回 HTTP {resp.status_code}，请检查凭据。")
    except Exception as e:
        print(f"  ⚠️  网络错误，无法验证: {e}")

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 ops、部署信息、git 分支等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
