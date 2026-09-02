#!/usr/bin/env python3
"""多 Agent skill 安装器 —— Claude / Codex / Cursor / Qoder。

任意位置 git clone 后从克隆目录运行;自动探测仓库根。
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"

# 拷贝时排除:
#   - SENSITIVE:        含凭证的敏感文件,不随 skill 分发
#   - IGNORE_ARTIFACTS: Python/venv/构建/IDE 运行时产物(带 Python 包的 skill 必须排除 .venv 等,
#                       否则 copytree 会把数百 MB 的虚拟环境一起复制进 .claude/skills/)
#   - IGNORE_SUFFIXES:  按后缀排除(*.pyc / *.egg-info 等,后者可能是目录)
SENSITIVE = {
    "config.json", "env-config.json", ".env", "credentials.json",
    ".teambition", ".teambition-token",  # tb skill 运行时凭证(含活 userToken),不随 skill 分发
}
IGNORE_ARTIFACTS = {
    ".venv", "venv",                                  # virtualenvs
    "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".nox",
    ".git",
    ".idea", ".vscode", ".codegraph",
    "build", "dist", ".eggs",
}
IGNORE_SUFFIXES = (".pyc", ".pyo", ".egg-info")

# 平台配置: family=skill(直接用 SKILL.md) | rule(渲染规则文件)
PLATFORMS = {
    "claude": {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".claude/skills"},
    "codex":  {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".codex/skills"},
    "cursor": {"family": "rule",  "user_supported": False, "rule_subdir": ".cursor/rules", "ext": ".mdc"},
    "qoder":  {"family": "skill", "user_supported": False, "proj_skills_subdir": ".qoder/skills"},
}


def discover_skills(root: Path) -> list[Path]:
    """递归发现 root/skills 下所有 SKILL.md(精确小写),按路径排序。"""
    skills_root = root / "skills"
    if not skills_root.is_dir():
        return []
    return sorted(p for p in skills_root.rglob("SKILL.md") if p.is_file())


def parse_skill_md(path: Path) -> dict:
    """解析 SKILL.md → {name, description, body, dir}。frontmatter 仅支持单行 key: value。"""
    text = path.read_text(encoding="utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    if not text.startswith("---"):
        raise ValueError(f"{path}: 缺少 frontmatter")
    parts = text.split("---", 2)
    fm = parts[1]
    body = parts[2].lstrip("\n") if len(parts) > 2 else ""
    meta: dict[str, str] = {}
    for line in fm.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return {
        "name": meta.get("name") or path.parent.name,
        "description": meta.get("description", ""),
        "body": body,
        "dir": path.parent,
    }


def render_rule(skill: dict, scripts_rel: str) -> str:
    """把 skill 渲染成 Cursor 规则文本。
    - frontmatter: description(原样) + alwaysApply:false;丢弃 name。
    - 正文: <skill-dir>/scripts 替换为 scripts_rel(项目级扁平布局:脚本拷到 <project>/scripts/<name>/)。
    """
    body = skill["body"].replace("<skill-dir>/scripts", scripts_rel)
    return f"---\ndescription: {skill['description']}\nalwaysApply: false\n---\n\n{body}"


def default_scope(platform: str) -> str | None:
    """返回该平台的默认安装级别;None 表示需询问用户(claude/codex)。"""
    cfg = PLATFORMS.get(platform)
    if cfg is None:
        raise ValueError(f"未知平台: {platform}")
    return None if cfg["user_supported"] else "project"


def _ignore_on_copy(_src, names):
    """copytree ignore 钩子:排除敏感凭证 + Python/venv/构建产物。"""
    return [
        n for n in names
        if n in SENSITIVE or n in IGNORE_ARTIFACTS or n.endswith(IGNORE_SUFFIXES)
    ]


def _copy_skill_dir(src: Path, dest: Path) -> None:
    """整目录复制(排除敏感文件与运行时/构建产物);目标已存在则先清。"""
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=_ignore_on_copy)


def _cleanup_legacy_qoder_rules(skill: dict, project: Path) -> None:
    """删除旧版 rule-family 安装遗留的 .qoder/rules/<flat>.md(已改用 skill 家族)。"""
    flat = skill["name"].replace("/", "-")
    stale = project / ".qoder" / "rules" / f"{flat}.md"
    if stale.is_file():
        stale.unlink()


def install_shared_credentials(dry_run: bool = False) -> None:
    """部署共享凭证库(scripts/credentials + CLI 启动器)到 ~/.claude/scripts。

    skill 脚本的凭证 bootstrap 在仓库布局外统一回退到该位置;幂等,每次安装都刷新。
    """
    src_dir = REPO_ROOT / "scripts" / "credentials"
    if not src_dir.is_dir():
        return
    dest_root = Path.home() / ".claude" / "scripts"
    if dry_run:
        print(f"[dry-run] 共享凭证库 → {dest_root}")
        return
    dest_root.mkdir(parents=True, exist_ok=True)
    if (dest_root / "credentials").is_dir():
        shutil.rmtree(dest_root / "credentials")
    shutil.copytree(src_dir, dest_root / "credentials", ignore=_ignore_on_copy)
    shutil.copy2(REPO_ROOT / "scripts" / "credentials_cli.py", dest_root / "credentials_cli.py")
    print(f"✅ 共享凭证库 → {dest_root}")


def install_user_level(skill: dict, platform: str, repo_root: Path, link: bool = False) -> Path:
    """用户级(claude/codex):复制(或软链)整个 skill 目录到 ~/.<agent>/skills/<rel>。"""
    skills_dir = repo_root / "skills"
    dest_root = Path.home() / f".{platform}" / "skills"
    rel = skill["dir"].relative_to(skills_dir)
    dest = dest_root / rel
    if link:
        try:
            if dest.exists() or dest.is_symlink():
                (dest.unlink() if dest.is_symlink() else shutil.rmtree(dest))
            dest.parent.mkdir(parents=True, exist_ok=True)
            # 软链共享整个源目录;敏感文件排除仅在复制路径生效,软链不适用
            dest.symlink_to(skill["dir"])
            return dest
        except OSError:
            print(f"  ⚠️ 软链失败(Windows 需开发者模式),回退为复制: {dest}")
    _copy_skill_dir(skill["dir"], dest)
    return dest


def install_project_level(skill: dict, platform: str, project: Path, repo_root: Path) -> list[Path]:
    """项目级安装。返回写入的路径列表。"""
    cfg = PLATFORMS[platform]
    name = skill["name"]
    written: list[Path] = []

    if cfg["family"] == "skill":  # claude/codex/qoder
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
        if platform == "qoder":
            _cleanup_legacy_qoder_rules(skill, project)
    else:  # cursor/qoder
        flat = name.replace("/", "-")  # 嵌套 skill 名(如 bug-killer/bug-analyzer)含 "/",扁平化为文件名/目录名
        rule_dir = project / cfg["rule_subdir"]
        rule_dir.mkdir(parents=True, exist_ok=True)
        rule_path = rule_dir / f"{flat}{cfg['ext']}"
        rule_path.write_text(render_rule(skill, f"./scripts/{flat}"), encoding="utf-8")
        written.append(rule_path)
        scripts_src = skill["dir"] / "scripts"
        if scripts_src.is_dir():
            scripts_dest = project / "scripts" / flat
            _copy_skill_dir(scripts_src, scripts_dest)
            written.append(scripts_dest)
    return written


def _pick_scope(platform: str, scope: str | None) -> str:
    """决定某平台的安装级别。scope 为 None 时按平台默认(claude/codex 交互问)。"""
    default = default_scope(platform)
    if default is not None:
        return default
    if scope in ("user", "project"):
        return scope
    while True:
        ans = input(f"  {platform}: 安装级别 [u]ser(~/.{platform}/skills) 还是 [p]roject(项目内)? ").strip().lower()
        if ans in ("u", "user"):
            return "user"
        if ans in ("p", "project"):
            return "project"
        print("    请输入 u 或 p")


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK,emoji/中文会触发 UnicodeEncodeError;重配 stdout 为 utf-8
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    p = argparse.ArgumentParser(description="多 Agent skill 安装器")
    p.add_argument("skill", nargs="?", help="要安装的 skill 名(不传则 --list 或 --all)")
    p.add_argument("--target", choices=["claude", "codex", "cursor", "qoder", "all"], default="all")
    p.add_argument("--scope", choices=["user", "project"], default=None,
                   help="claude/codex 可选;cursor/qoder 固定 project")
    p.add_argument("--project", help="项目级安装的目标工作项目目录")
    p.add_argument("--all", action="store_true", help="安装全部 skill")
    p.add_argument("--link", action="store_true", help="用户级用软链(开发模式)")
    p.add_argument("--list", action="store_true", help="列出可装 skill")
    p.add_argument("--dry-run", action="store_true", help="只打印不落盘")
    args = p.parse_args(argv)

    parsed = []
    for _s in discover_skills(REPO_ROOT):
        try:
            parsed.append(parse_skill_md(_s))
        except ValueError as e:
            print(f"⚠️ 跳过无效 SKILL.md: {e}", file=sys.stderr)

    if args.list or (not args.skill and not args.all):
        print("可装 skill:")
        for s in parsed:
            print(f"  - {s['name']}: {s['description'][:60]}")
        return 0

    targets = ["claude", "codex", "cursor", "qoder"] if args.target == "all" else [args.target]

    # 非交互(管道/CI)且 claude/codex 需选级别但未给 --scope 时,避免 input() 卡死
    if any(default_scope(t) is None for t in targets) and args.scope is None and not sys.stdin.isatty():
        print("❌ 非交互环境下 claude/codex 安装需要 --scope user|project")
        return 1

    if args.all:
        selected = parsed
    else:
        selected = [s for s in parsed if s["name"] == args.skill or s["dir"].name == args.skill]
        if not selected:
            print(f"❌ 未找到 skill: {args.skill}")
            return 1

    install_shared_credentials(dry_run=args.dry_run)

    for skill in selected:
        for plat in targets:
            scope = _pick_scope(plat, args.scope)
            if scope == "project" and not args.project:
                print(f"❌ {plat} 项目级安装需要 --project <dir>")
                return 1
            if args.dry_run:
                where = f" @ {args.project}" if scope == "project" else ""
                print(f"[dry-run] {skill['name']} → {plat} ({scope}){where}")
                continue
            if scope == "user":
                dest = install_user_level(skill, plat, REPO_ROOT, link=args.link)
                print(f"✅ {skill['name']} → {plat} 用户级: {dest}")
            else:
                written = install_project_level(skill, plat, Path(args.project), REPO_ROOT)
                print(f"✅ {skill['name']} → {plat} 项目级: {', '.join(str(w) for w in written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
