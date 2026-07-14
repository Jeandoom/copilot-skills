"""凭证管理 CLI — python -m scripts.credentials <subcommand>。"""

import argparse
import sys

from .store import (
    load_credentials,
    get_credential,
    save_credential,
    delete_credential,
    validate_credential,
)
from .errors import CredentialNotFound


# ============================================================
# 各 skill 的必填字段定义表
# ============================================================
SKILL_FIELDS = {
    "langfuser": ["PUBLIC_KEY", "SECRET_KEY", "HOST", "ENVIRONMENT"],
    "jenkinser": ["URL", "USERNAME", "API_TOKEN"],
}

SKILL_LABELS = {
    "langfuser": {
        "PUBLIC_KEY": "Public Key（pk-xxx）",
        "SECRET_KEY": "Secret Key（sk-xxx）",
        "HOST": "Host URL",
        "ENVIRONMENT": "环境（production / uat 等）",
    },
    "jenkinser": {
        "URL": "Jenkins URL",
        "USERNAME": "用户名",
        "API_TOKEN": "API Token",
    },
}


def mask(value: str, show: int = 4) -> str:
    """掩码显示：仅前 show 位 + ****。"""
    if not value:
        return ""
    if len(value) <= show:
        return value[:show] + "****"
    return value[:show] + "****"


def cmd_list(args: argparse.Namespace) -> None:
    """列出已配置凭证。"""
    creds = load_credentials()

    if args.skill:
        prefix = args.skill.upper()
        items = {k: v for k, v in creds.items() if k.startswith(prefix)}
        if not items:
            print(f"⚠️  {args.skill} 未配置任何凭证。")
            return
        print(f"\n📋 {args.skill} 凭证状态：")
        for key, val in items.items():
            print(f"  {key}={mask(val)}")
    else:
        print("\n📋 已配置的全部凭证：")
        by_skill: dict[str, list[tuple[str, str]]] = {}
        for key, val in creds.items():
            skill = key.split("_")[0].lower() if "_" in key else "other"
            by_skill.setdefault(skill, []).append((key, val))
        for skill in sorted(by_skill):
            items = by_skill[skill]
            print(f"\n  [{skill}]")
            for key, val in items:
                print(f"    {key}={mask(val)}")


def cmd_setup(args: argparse.Namespace) -> None:
    """交互式配置 skill 凭证。"""
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"❌ 未知 skill: {skill}，支持: {', '.join(SKILL_FIELDS)}")
        sys.exit(1)

    labels = SKILL_LABELS[skill]
    print(f"\n🔧 配置 {skill} 凭证：\n")

    for field in fields:
        key = f"{skill.upper()}_{field}"
        current = ""
        try:
            current = get_credential(skill.upper(), field)
        except CredentialNotFound:
            pass

        display = mask(current) if current else ""
        prompt_text = f"  {labels.get(field, field)}"
        if display:
            prompt_text += f" [{display}]"
        prompt_text += ": "

        value = input(prompt_text).strip()
        if not value and current:
            value = current
        if value and value != current:
            save_credential(skill.upper(), field, value)

    print(f"\n✅ {skill} 配置完成！")
    _run_test(skill, auto=True)


def cmd_delete(args: argparse.Namespace) -> None:
    """删除凭证字段。"""
    ok = delete_credential(args.skill.upper(), args.field.upper())
    if ok:
        print(f"✅ 已删除 {args.skill.upper()}_{args.field.upper()}")
    else:
        print(f"⚠️  未找到 {args.skill.upper()}_{args.field.upper()}")


def cmd_show(args: argparse.Namespace) -> None:
    """显示指定 skill 的凭证状态。"""
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"❌ 未知 skill: {skill}")
        return

    print(f"\n📋 {skill} 凭证状态：")
    for field in fields:
        try:
            val = get_credential(skill.upper(), field)
            print(f"  ✅ {field}: {mask(val)}")
        except CredentialNotFound:
            print(f"  ❌ {field}: 未配置")


def _run_test(skill: str, auto: bool = False) -> None:
    """测试连通性。"""
    if skill == "langfuser":
        _test_langfuser(auto)
    elif skill == "jenkinser":
        _test_jenkinser(auto)


def _test_langfuser(auto: bool = False) -> None:
    """测试 Langfuse API 连通性。"""
    try:
        import langfuse
    except ImportError:
        if auto:
            return
        print("  ⚠️  langfuse SDK 未安装，跳过连通性测试。")
        return

    try:
        pk = get_credential("LANGFUSE", "PUBLIC_KEY")
        sk = get_credential("LANGFUSE", "SECRET_KEY")
        host = get_credential("LANGFUSE", "HOST")
    except CredentialNotFound:
        return

    try:
        langfuse.Langfuse(public_key=pk, secret_key=sk, host=host)
        print("  ✅ 连通性验证成功！")
    except Exception as e:
        print(f"  ⚠️  验证失败: {e}")


def _test_jenkinser(auto: bool = False) -> None:
    """测试 Jenkins 连通性。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        url = get_credential("JENKINS", "URL")
        username = get_credential("JENKINS", "USERNAME")
        token = get_credential("JENKINS", "API_TOKEN")
    except CredentialNotFound:
        return

    try:
        from urllib3.exceptions import InsecureRequestWarning
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
        resp = requests.get(
            f"{url.rstrip('/')}/api/json",
            auth=(username, token),
            verify=False,
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ Jenkins 连通性验证成功！")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查用户名和 API Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def cmd_test(args: argparse.Namespace) -> None:
    """测试凭证连通性。"""
    _run_test(args.skill.lower())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="凭证管理 CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="列出已配置凭证")
    p_list.add_argument("skill", nargs="?", help="可选，只列出某 skill")
    p_list.set_defaults(func=cmd_list)

    p_setup = sub.add_parser("setup", help="配置 skill 凭证")
    p_setup.add_argument("skill", help="skill 名称（langfuser/jenkinser）")
    p_setup.set_defaults(func=cmd_setup)

    p_delete = sub.add_parser("delete", help="删除凭证字段")
    p_delete.add_argument("skill", help="skill 名称")
    p_delete.add_argument("field", help="字段名")
    p_delete.set_defaults(func=cmd_delete)

    p_show = sub.add_parser("show", help="显示凭证状态")
    p_show.add_argument("skill", help="skill 名称")
    p_show.set_defaults(func=cmd_show)

    p_test = sub.add_parser("test", help="测试凭证连通性")
    p_test.add_argument("skill", help="skill 名称")
    p_test.set_defaults(func=cmd_test)

    args = p.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
