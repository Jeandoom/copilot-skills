#!/usr/bin/env python3
"""多 Agent skill 安装器 —— Claude / Codex / Cursor / Qoder。

任意位置 git clone 后从克隆目录运行;自动探测仓库根。
"""
from __future__ import annotations

from pathlib import Path
import shutil

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"

# 拷贝时排除的敏感文件名
SENSITIVE = {"config.json", "env-config.json", ".env", "credentials.json"}

# 平台配置: family=skill(直接用 SKILL.md) | rule(渲染规则文件)
PLATFORMS = {
    "claude": {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".claude/skills"},
    "codex":  {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".codex/skills"},
    "cursor": {"family": "rule",  "user_supported": False, "rule_subdir": ".cursor/rules", "ext": ".mdc"},
    "qoder":  {"family": "rule",  "user_supported": False, "rule_subdir": ".qoder/rules",  "ext": ".md"},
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
    """把 skill 渲染成 Cursor/Qoder 规则文本。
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


def _ignore_sensitive(_src, names):
    return [n for n in names if n in SENSITIVE]


def _copy_skill_dir(src: Path, dest: Path) -> None:
    """整目录复制(排除敏感文件);目标已存在则先清。"""
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or dest.is_file():
            dest.unlink()
        else:
            shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=_ignore_sensitive)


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

    if cfg["family"] == "skill":  # claude/codex
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
    else:  # cursor/qoder
        rule_dir = project / cfg["rule_subdir"]
        rule_dir.mkdir(parents=True, exist_ok=True)
        rule_path = rule_dir / f"{name}{cfg['ext']}"
        rule_path.write_text(render_rule(skill, f"./scripts/{name}"), encoding="utf-8")
        written.append(rule_path)
        scripts_src = skill["dir"] / "scripts"
        if scripts_src.is_dir():
            scripts_dest = project / "scripts" / name
            _copy_skill_dir(scripts_src, scripts_dest)
            written.append(scripts_dest)
    return written
