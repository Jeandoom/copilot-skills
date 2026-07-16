"""凭证管理 CLI — python -m scripts.credentials <subcommand>。"""

import argparse
import shlex
import sys

from .store import (
    load_credentials,
    load_file_credentials,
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
    "gitlaber": ["TOKEN"],
    "opser": ["USERNAME", "PASSWORD"],
    "slser": ["ENDPOINT", "ACCESS_KEY_ID", "ACCESS_KEY_SECRET", "PROJECT", "LOGSTORE"],
    "yuquer": ["TOKEN", "BASE_URL", "DOWNLOAD_DIR"],
    "apifoxer": ["PROJECT_ID", "ACCESS_TOKEN", "API_DOCS_URL"],
}

# skill id → 环境变量前缀映射（平台名，非 skill 名）。
# 规则：env 前缀用用户更熟悉的服务平台名，而非 skill 目录名。
SKILL_ENV_PREFIX = {
    "langfuser": "LANGFUSE",
    "jenkinser": "JENKINS",
    "gitlaber": "JH",
    "opser": "OPS",
    "slser": "SLS",
    "yuquer": "YUQUE",
    "apifoxer": "APIFOX",
}

# 标记为 secret 的字段（setup 时掩码回显）；未列出的字段明文回显（如路径类配置）。
SKILL_SECRET_FIELDS = {
    "PUBLIC_KEY", "SECRET_KEY", "API_TOKEN", "TOKEN", "PASSWORD",
    "ACCESS_KEY_ID", "ACCESS_KEY_SECRET", "ACCESS_TOKEN",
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
    "gitlaber": {
        "TOKEN": "Personal Access Token（glpat-xxx）",
    },
    "opser": {
        "USERNAME": "用户名（工号）",
        "PASSWORD": "密码",
    },
    "slser": {
        "ENDPOINT": "SLS Endpoint",
        "ACCESS_KEY_ID": "Access Key ID",
        "ACCESS_KEY_SECRET": "Access Key Secret",
        "PROJECT": "SLS Project",
        "LOGSTORE": "SLS Logstore（可选）",
    },
    "yuquer": {
        "TOKEN": "团队 API Token",
        "BASE_URL": "团队 Base URL（如 https://xxx.yuque.com）",
        "DOWNLOAD_DIR": "文档下载默认路径（可选）",
    },
    "apifoxer": {
        "PROJECT_ID": "Apifox 项目 ID",
        "ACCESS_TOKEN": "Apifox API 访问令牌（aps-xxx）",
        "API_DOCS_URL": "OpenAPI 文档地址（如 http://localhost:8080/v3/api-docs）",
    },
}


def mask(value: str, show: int = 4) -> str:
    """掩码显示：仅前 show 位 + ****。"""
    if not value:
        return ""
    if len(value) <= show:
        return value[:show] + "****"
    return value[:show] + "****"


def _skill_prefix(skill: str) -> str:
    """skill id → env 前缀（大写平台名）。"""
    return SKILL_ENV_PREFIX[skill.lower()]


def cmd_list(args: argparse.Namespace) -> None:
    """列出已配置凭证（仅 .env 文件，不含进程环境变量）。"""
    creds = load_file_credentials()

    if args.skill:
        skill = args.skill.lower()
        if skill not in SKILL_FIELDS:
            print(f"❌ 未知 skill: {skill}，支持: {', '.join(SKILL_FIELDS)}")
            return
        prefix = _skill_prefix(skill)
        items = {k: v for k, v in creds.items() if k.startswith(prefix + "_")}
        if not items:
            print(f"⚠️  {skill} 未配置任何凭证。")
            return
        print(f"\n📋 {skill} 凭证状态：")
        for key, val in items.items():
            print(f"  {key}={mask(val)}")
    else:
        if not creds:
            print("\n⚠️  尚未配置任何凭证（.env 文件为空）。")
            print(f"  运行 python -m scripts.credentials setup <skill> 开始配置。")
            return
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

    prefix = _skill_prefix(skill)
    labels = SKILL_LABELS[skill]
    print(f"\n🔧 配置 {skill} 凭证（前缀 {prefix}_）：\n")

    for field in fields:
        current = ""
        try:
            current = get_credential(prefix, field)
        except CredentialNotFound:
            pass

        is_secret = field in SKILL_SECRET_FIELDS
        display = (mask(current) if current else "") if is_secret else current
        prompt_text = f"  {labels.get(field, field)}"
        if display:
            prompt_text += f" [{display}]"
        prompt_text += ": "

        value = input(prompt_text).strip()
        if not value and current:
            value = current
        if value and value != current:
            save_credential(prefix, field, value)

    print(f"\n✅ {skill} 配置完成！")
    _run_test(skill, auto=True)


def cmd_delete(args: argparse.Namespace) -> None:
    """删除凭证字段。"""
    skill = args.skill.lower()
    if skill not in SKILL_FIELDS:
        print(f"❌ 未知 skill: {skill}")
        sys.exit(1)
    prefix = _skill_prefix(skill)
    field = args.field.upper()
    ok = delete_credential(prefix, field)
    if ok:
        print(f"✅ 已删除 {prefix}_{field}")
    else:
        print(f"⚠️  未找到 {prefix}_{field}")


def cmd_show(args: argparse.Namespace) -> None:
    """显示指定 skill 的凭证状态。"""
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"❌ 未知 skill: {skill}")
        return

    prefix = _skill_prefix(skill)
    print(f"\n📋 {skill} 凭证状态：")
    for field in fields:
        try:
            val = get_credential(prefix, field)
            print(f"  ✅ {field}: {mask(val)}")
        except CredentialNotFound:
            print(f"  ❌ {field}: 未配置")


def _run_test(skill: str, auto: bool = False) -> None:
    """测试连通性。"""
    if skill == "langfuser":
        _test_langfuser(auto)
    elif skill == "jenkinser":
        _test_jenkinser(auto)
    elif skill == "gitlaber":
        _test_gitlaber(auto)
    elif skill == "opser":
        _test_opser(auto)
    elif skill == "yuquer":
        _test_yuquer(auto)
    elif skill == "apifoxer":
        _test_apifoxer(auto)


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


def _test_gitlaber(auto: bool = False) -> None:
    """测试 GitLab (jihulab) API 连通性。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        token = get_credential("JH", "TOKEN")
    except CredentialNotFound:
        return

    try:
        resp = requests.get(
            "https://jihulab.com/api/v4/user",
            headers={"PRIVATE-TOKEN": token},
            timeout=15,
        )
        if resp.status_code == 200:
            username = resp.json().get("username", "?")
            print(f"  ✅ GitLab 连通性验证成功！当前用户: {username}")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查 Personal Access Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def _test_opser(auto: bool = False) -> None:
    """测试 Ops 平台登录连通性。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        username = get_credential("OPS", "USERNAME")
        password = get_credential("OPS", "PASSWORD")
    except CredentialNotFound:
        return

    try:
        resp = requests.post(
            "https://ops.maycur.com/api/token/",
            json={"username": username, "password": password},
            headers={"content-type": "application/json"},
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ Ops 平台登录验证成功！")
        else:
            print(f"  ⚠️  登录返回 HTTP {resp.status_code}，请检查凭据。")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def _test_yuquer(auto: bool = False) -> None:
    """测试语雀 API 连通性。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        token = get_credential("YUQUE", "TOKEN")
        base_url = get_credential("YUQUE", "BASE_URL")
    except CredentialNotFound:
        return

    try:
        resp = requests.get(
            f"{base_url.rstrip('/')}/api/v2/user",
            headers={"X-Auth-Token": token},
            timeout=15,
        )
        if resp.status_code == 200:
            name = resp.json().get("data", {}).get("name", "?")
            print(f"  ✅ 语雀连通性验证成功！当前用户: {name}")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查 Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def _test_apifoxer(auto: bool = False) -> None:
    """测试 Apifox API 连通性（用 project 接口验证 token）。"""
    try:
        import requests
    except ImportError:
        if auto:
            return
        print("  ⚠️  requests 未安装，跳过连通性测试。")
        return

    try:
        project_id = get_credential("APIFOX", "PROJECT_ID")
        access_token = get_credential("APIFOX", "ACCESS_TOKEN")
    except CredentialNotFound:
        return

    try:
        resp = requests.get(
            f"https://api.apifox.com/v1/projects/{project_id}",
            headers={
                "Authorization": f"Bearer {access_token}",
                "X-Apifox-Api-Version": "2024-03-28",
            },
            timeout=15,
        )
        if resp.status_code == 200:
            name = resp.json().get("name", "?")
            print(f"  ✅ Apifox 连通性验证成功！项目: {name}")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查 Access Token。")
        elif resp.status_code == 404:
            print("  ❌ 项目不存在（404），请检查 Project ID。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}")
    except Exception as e:
        print(f"  ⚠️  网络错误: {e}")


def cmd_env(args: argparse.Namespace) -> None:
    """导出指定 skill 的凭证为 shell export 语句（供 eval 使用）。

    用法: eval "$(python -m scripts.credentials env yuquer)"
    加载后 $YUQUE_TOKEN 等环境变量即可在 curl/python 中使用。
    """
    skill = args.skill.lower()
    fields = SKILL_FIELDS.get(skill)
    if not fields:
        print(f"# 未知 skill: {skill}，支持: {', '.join(SKILL_FIELDS)}", file=sys.stderr)
        sys.exit(1)
    prefix = _skill_prefix(skill)
    any_exported = False
    for field in fields:
        try:
            value = get_credential(prefix, field)
        except CredentialNotFound:
            continue
        print(f"export {prefix}_{field}={shlex.quote(value)}")
        any_exported = True
    if not any_exported:
        print(f"# {skill} 未配置任何凭证，请先运行: python -m scripts.credentials setup {skill}", file=sys.stderr)
        sys.exit(1)


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，emoji/中文会触发 UnicodeEncodeError；重配 stdout 为 utf-8
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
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

    p_env = sub.add_parser("env", help="导出 skill 凭证为 shell export 语句（eval 使用）")
    p_env.add_argument("skill", help="skill 名称")
    p_env.set_defaults(func=cmd_env)

    args = p.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
