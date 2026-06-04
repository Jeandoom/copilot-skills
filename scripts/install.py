#!/usr/bin/env python3
"""Skills 安装工具 — 从 copilot-skills 仓库安装 skill 到本地环境。

用法:
    python scripts/install.py --list                    # 列出所有可安装的 skill
    python scripts/install.py patent                    # 安装到 ~/.claude/skills/（用户级）
    python scripts/install.py patent --project          # 安装到当前项目 .claude/skills/（项目级）
    python scripts/install.py patent --link             # 使用符号链接（开发模式）
    python scripts/install.py --all                     # 安装所有 skill 到用户级
"""

import argparse
import os
import platform
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
SKILLS_DIR = os.path.join(REPO_ROOT, "skills")

# 敏感文件，安装时跳过
SKIP_FILES = {"config.json", "env-config.json", ".env", "credentials.json", "__pycache__"}


def list_skills() -> list[str]:
    """列出所有可安装的 skill。"""
    result = []
    if not os.path.isdir(SKILLS_DIR):
        return result
    for entry in sorted(os.listdir(SKILLS_DIR)):
        entry_path = os.path.join(SKILLS_DIR, entry)
        if not os.path.isdir(entry_path):
            continue
        if os.path.isfile(os.path.join(entry_path, "SKILL.md")):
            result.append(entry)
    return result


def get_user_skills_dir() -> str:
    """获取用户级 skills 目录（~/.claude/skills/）。"""
    if platform.system() == "Windows":
        home = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    else:
        home = os.path.expanduser("~")
    return os.path.join(home, ".claude", "skills")


def get_project_skills_dir() -> str:
    """获取项目级 skills 目录（当前工作目录/.claude/skills/）。"""
    return os.path.join(os.getcwd(), ".claude", "skills")


def _should_skip(filename: str) -> bool:
    """判断文件是否应跳过。"""
    return filename in SKIP_FILES or filename.startswith(".")


def _install_copy(src_dir: str, dst_dir: str, skill_name: str) -> None:
    """复制安装 skill。"""
    dst = os.path.join(dst_dir, skill_name)
    if os.path.exists(dst):
        if os.path.islink(dst):
            os.remove(dst)
        else:
            shutil.rmtree(dst)

    os.makedirs(dst_dir, exist_ok=True)
    os.makedirs(dst, exist_ok=True)

    count = 0
    for root, dirs, files in os.walk(src_dir):
        # 过滤掉需要跳过的目录
        dirs[:] = [d for d in dirs if d not in SKIP_FILES]
        rel = os.path.relpath(root, src_dir)
        dst_root = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(dst_root, exist_ok=True)
        for f in files:
            if _should_skip(f):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(dst_root, f))
            count += 1
    print(f"  installed: {skill_name} ({count} files copied)")


def _install_link(src_dir: str, dst_dir: str, skill_name: str) -> None:
    """符号链接安装（开发模式）。"""
    dst = os.path.join(dst_dir, skill_name)
    if os.path.exists(dst):
        if os.path.islink(dst):
            os.remove(dst)
        else:
            shutil.rmtree(dst)

    os.makedirs(dst_dir, exist_ok=True)
    try:
        os.symlink(os.path.abspath(src_dir), dst, target_is_directory=True)
        print(f"  linked: {skill_name} -> {src_dir}")
    except OSError as e:
        print(f"  symlink failed ({e}), falling back to copy")
        _install_copy(src_dir, dst_dir, skill_name)


def install_skill(skill_name: str, project_level: bool = False, use_link: bool = False) -> None:
    """安装单个 skill。"""
    src = os.path.join(SKILLS_DIR, skill_name)
    if not os.path.isdir(src):
        print(f"Error: skill '{skill_name}' not found in {SKILLS_DIR}")
        sys.exit(1)

    dst_dir = get_project_skills_dir() if project_level else get_user_skills_dir()
    print(f"Installing {skill_name} to {dst_dir}...")

    if use_link:
        _install_link(src, dst_dir, skill_name)
    else:
        _install_copy(src, dst_dir, skill_name)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Skills 安装工具 — 从 copilot-skills 仓库安装 skill",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--list", action="store_true", help="列出所有可安装的 skill")
    parser.add_argument("--all", action="store_true", help="安装所有 skill")
    parser.add_argument("--project", action="store_true", help="安装到项目级 .claude/skills/（默认用户级 ~/.claude/skills/）")
    parser.add_argument("--link", action="store_true", help="使用符号链接（开发模式，修改即时生效）")
    parser.add_argument("skill", nargs="?", help="skill 名称")

    args = parser.parse_args()

    available = list_skills()

    if args.list:
        if not available:
            print("No skills available.")
        else:
            print("Available skills:")
            for s in available:
                print(f"  {s}")
        return

    if args.all:
        if not available:
            print("No skills to install.")
            return
        for skill_name in available:
            install_skill(skill_name, project_level=args.project, use_link=args.link)
        print(f"\nDone. Installed {len(available)} skill(s).")
        return

    if not args.skill:
        parser.print_help()
        sys.exit(1)

    install_skill(args.skill, project_level=args.project, use_link=args.link)


if __name__ == "__main__":
    main()
