#!/usr/bin/env python3
"""slser 安装器：装 alibabacloud-sls-query skill + 查 aliyun CLI 依赖。

用法: python skills/slser/scripts/install_sls_query.py [--agent claude]
"""
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = "aliyun/alibabacloud-aiops-skills"
TAG = "alibabacloud-sls-query-0.0.1"
SKILL_NAME = "alibabacloud-sls-query"

# ponytail: 目录映射照抄安装指南，不复用 install.py（目标平台/路径不同）。
AGENT_SKILLS_DIR = {
    "claude": ".claude/skills",
    "codex": ".agents/skills",
    "qoder": ".qoder/skills",
    "qwencode": ".qwen/skills",
    "openclaw": ".openclaw/skills",
}


def detect_agent() -> str | None:
    """先看自己装在哪（路径含 /.claude/ 等），再看哪些 ~/.<agent>/ 存在。

    不用 resolve()：生效目录多为 junction（如 ~/.claude/skills/slser → ~/.agents/skills/slser），
    resolve 会穿透到真身，把 .claude 入口误判成 .agents（codex）。
    """
    own = str(Path(__file__)).replace("\\", "/")
    for agent, sub in AGENT_SKILLS_DIR.items():
        if "/" + sub.split("/")[0] + "/" in own:
            return agent
    for agent, sub in AGENT_SKILLS_DIR.items():
        if (Path.home() / sub.split("/")[0]).is_dir():
            return agent
    return None


def skills_dir(agent: str) -> Path:
    return Path.home() / AGENT_SKILLS_DIR[agent]


def is_installed(agent: str) -> bool:
    return (skills_dir(agent) / SKILL_NAME / "SKILL.md").is_file()


def install(agent: str) -> Path:
    """下载 tag zipball，定位 skill 目录，解压到目标 skills 目录。"""
    dest = skills_dir(agent) / SKILL_NAME
    url = f"https://github.com/{REPO}/archive/refs/tags/{TAG}.zip"
    print(f"⬇️  下载 {url}")
    data = urllib.request.urlopen(url, timeout=120).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        # zipball 里 skill 可能在任意层级，靠 SKILL.md + 目录名定位
        skill_md = next(
            n for n in names
            if n.endswith("/SKILL.md") and SKILL_NAME in n
        )
        root = skill_md.rsplit("/", 1)[0]
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        for n in names:
            if not n.startswith(root + "/"):
                continue
            rel = n[len(root) + 1:]
            if not rel:
                continue
            target = dest / rel
            if n.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(n))
    return dest


def check_aliyun_cli() -> tuple[bool, str]:
    """返回 (是否可用, 版本/错误描述)。绝不读 AK/SK。"""
    try:
        out = subprocess.run(["aliyun", "version"], capture_output=True, text=True, encoding="utf-8", timeout=10)
        return (out.returncode == 0, (out.stdout or out.stderr).strip())
    except FileNotFoundError:
        return (False, "未安装")


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    import argparse
    p = argparse.ArgumentParser(description="安装 alibabacloud-sls-query skill")
    p.add_argument("--agent", choices=list(AGENT_SKILLS_DIR), help="手动指定 agent 类型")
    args = p.parse_args(argv)

    agent = args.agent or detect_agent()
    if not agent:
        print("❌ 无法检测 agent 类型，请用 --agent 指定")
        return 1
    print(f"agent: {agent}")

    if is_installed(agent):
        print(f"✅ {SKILL_NAME} 已安装在 {skills_dir(agent) / SKILL_NAME}")
    else:
        try:
            dest = install(agent)
            print(f"✅ 已安装到 {dest}")
        except Exception as e:
            print(f"❌ 下载失败: {e}")
            print("   手动下载参考: skills/slser/references/alibabacloud-sls-query-install-guide.md")
            return 1

    ok, ver = check_aliyun_cli()
    if ok:
        print(f"✅ aliyun CLI: {ver}")
        print("   下一步: 运行 `aliyun configure list` 确认凭证 profile（不要在对话里贴 AK/SK）")
    else:
        print(f"❌ aliyun CLI {ver}，参考 references/alibabacloud-sls-query-install-guide.md 安装")
    return 0


if __name__ == "__main__":
    sys.exit(main())
