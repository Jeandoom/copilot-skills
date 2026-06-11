#!/usr/bin/env python3
"""Jenkins 配置工具 — 交互式收集 Jenkins 凭据并保存到 config.json。

用法:
    python skills/jenkinser/scripts/setup.py
"""

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"

DEFAULTS = {
    "jenkins_url": "",
    "username": "",
    "api_token": "",
}


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg.update(saved)
    return cfg


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  ✅ 配置已保存到 {CONFIG_FILE}")


def mask(value: str) -> str:
    """掩码显示，仅显示前 4 位。"""
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return value[:4] + "****"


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
    print("  Jenkinser — Jenkins 配置工具")
    print("=" * 50)
    print()

    cfg = load_config()

    print("📝 请输入 Jenkins 配置（留空使用已有值）：")
    print()
    cfg["jenkins_url"] = prompt("Jenkins URL", default=cfg["jenkins_url"])
    cfg["username"] = prompt("用户名", default=cfg["username"])
    cfg["api_token"] = prompt("API Token", default=cfg["api_token"], is_secret=True)

    if not cfg["jenkins_url"] or not cfg["username"] or not cfg["api_token"]:
        print("\n❌ 所有字段均为必填项，请重新运行。")
        sys.exit(1)

    # 去掉末尾斜杠
    cfg["jenkins_url"] = cfg["jenkins_url"].rstrip("/")

    save_config(cfg)

    # 验证连通性
    print()
    print("🔍 验证 Jenkins 连通性...")
    try:
        import requests
        from urllib3.exceptions import InsecureRequestWarning
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

        resp = requests.get(
            f"{cfg['jenkins_url']}/api/json",
            auth=(cfg["username"], cfg["api_token"]),
            verify=False,
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ Jenkins 连通性验证成功！")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查用户名和 API Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}，请检查 Jenkins URL。")
    except Exception as e:
        print(f"  ⚠️  网络错误，无法验证: {e}")

    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  使用方式：")
    print("  在对话中提到 部署、deploy、jenkins 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
