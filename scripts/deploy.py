"""Skills 部署工具 — 将 skills/ 下的 skill 部署到目标项目。

用法:
    python scripts/deploy.py --list
    python scripts/deploy.py <skill-name> <target-path>
    python scripts/deploy.py bug-fixer /path/to/project
    python scripts/deploy.py bug-fixer/localizer /path/to/project
    python scripts/deploy.py --all /path/to/project
    python scripts/deploy.py --link .
"""

import argparse
import os
import platform
import shutil
import sys

SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")

# 敏感文件名，部署时跳过
SKIP_FILES = {"config.json", "env-config.json", ".env", "credentials.json"}


def list_skills(skills_dir: str) -> list[str]:
    """列出 skills/ 下所有可用的 skill（含子 skill）。"""
    result = []
    for entry in sorted(os.listdir(skills_dir)):
        entry_path = os.path.join(skills_dir, entry)
        if not os.path.isdir(entry_path):
            continue
        skill_md = os.path.join(entry_path, "SKILL.md")
        if os.path.isfile(skill_md):
            result.append(entry)
        # 检查子 skill（套件模式）
        for sub in sorted(os.listdir(entry_path)):
            sub_path = os.path.join(entry_path, sub)
            if os.path.isdir(sub_path) and os.path.isfile(os.path.join(sub_path, "SKILL.md")):
                result.append(f"{entry}/{sub}")
    return result


def _should_skip(filename: str) -> bool:
    return filename in SKIP_FILES


def _copy_skill(src: str, dst: str) -> None:
    """复制 skill 目录到目标位置，跳过敏感文件。"""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        dst_dir = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(dst_dir, exist_ok=True)
        for f in files:
            if _should_skip(f):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(dst_dir, f))


def _link_skill(src: str, dst: str) -> None:
    """创建符号链接。失败时回退到复制。"""
    if os.path.exists(dst):
        if os.path.islink(dst):
            os.remove(dst)
        else:
            shutil.rmtree(dst)
    try:
        os.symlink(src, dst, target_is_directory=True)
        print(f"  linked: {dst} -> {src}")
    except OSError:
        _copy_skill(src, dst)
        print(f"  copied: {src} -> {dst} (symlink failed, used copy)")


def deploy_skill(skill_name: str, target_path: str, use_link: bool = False) -> None:
    """部署单个 skill 到目标项目。"""
    src = os.path.join(SKILLS_DIR, skill_name)
    if not os.path.isdir(src):
        print(f"Error: skill '{skill_name}' not found in {SKILLS_DIR}")
        sys.exit(1)

    skills_target = os.path.join(os.path.abspath(target_path), ".claude", "skills")
    os.makedirs(skills_target, exist_ok=True)

    dst = os.path.join(skills_target, os.path.basename(skill_name))

    if use_link or platform.system() != "Windows":
        _link_skill(os.path.abspath(src), dst)
    else:
        _copy_skill(os.path.abspath(src), dst)
        print(f"  copied: {src} -> {dst}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Skills 部署工具")
    parser.add_argument("--list", action="store_true", help="列出所有可用 skill")
    parser.add_argument("--all", action="store_true", help="部署所有 skill")
    parser.add_argument("--link", action="store_true", help="使用符号链接（默认 Windows 用复制）")
    parser.add_argument("skill", nargs="?", help="skill 名称，如 bug-fixer 或 bug-fixer/localizer")
    parser.add_argument("target", nargs="?", help="目标项目路径")

    args = parser.parse_args()

    if args.list:
        skills = list_skills(SKILLS_DIR)
        if not skills:
            print(f"No skills found in {SKILLS_DIR}")
        for s in skills:
            print(f"  {s}")
        return

    if args.all:
        target = args.target or args.skill or "."
        if target and target.startswith("-"):
            print("Error: --all requires a target path")
            sys.exit(1)
        for skill_name in list_skills(SKILLS_DIR):
            # 只部署顶级 skill（跳过子 skill，它们随套件一起部署）
            if "/" not in skill_name:
                print(f"Deploying {skill_name}...")
                deploy_skill(skill_name, target, use_link=args.link)
        print("Done.")
        return

    if not args.skill:
        parser.print_help()
        sys.exit(1)

    target = args.target or "."
    deploy_skill(args.skill, target, use_link=args.link)
    print(f"Deployed '{args.skill}' to {os.path.abspath(target)}")


if __name__ == "__main__":
    main()
