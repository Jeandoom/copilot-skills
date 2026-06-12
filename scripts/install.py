#!/usr/bin/env python3
"""多 Agent skill 安装器 —— Claude / Codex / Cursor / Qoder。

任意位置 git clone 后从克隆目录运行;自动探测仓库根。
"""
from __future__ import annotations

from pathlib import Path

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
