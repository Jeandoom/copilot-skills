# 多 Agent Skill 安装与部署 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 Claude / Codex / Cursor / Qoder 用户都能安装并使用本仓库的 skill,并使 `skills-push` 能把完整、可分享的多平台安装能力部署到分发仓库。

**Architecture:** 单一 `scripts/install.py` 安装器——探测仓库根、按平台选级别(claude/codex 询问用户级或项目级;cursor/qoder 默认项目级)、现场渲染 Cursor/Qoder 规则文件并随项目拷脚本(相对路径)。`skills-push` 增强:推送自带 scripts、目标库无 install.py 时自动引导、推送后由 agent 重生成目标库 README(保留 `<!-- CUSTOM NOTES -->`)。

**Tech Stack:** Python 3.8+(仅标准库 argparse/pathlib/shutil)、pytest(测试)、Markdown(SKILL.md / README)。

**Windows 注意:** 本机为 win32 + Git Bash。`Path.home()` 返回正确家目录。`--link` 软链在 Windows 需开发者模式,失败时回退为复制。

**Specs:** `docs/superpowers/specs/2026-06-12-multi-agent-skill-install-design.md` + `docs/superpowers/specs/2026-06-12-skills-push-v2-design.md`

---

## File Structure

- **Create** `scripts/install.py` — 安装器。纯函数(discovery/parse/render/scope)+ IO 函数(user/project install)+ CLI main。
- **Create** `scripts/__init__.py` — 让 `from scripts import install` 在测试中可导入。
- **Create** `tests/conftest.py` — sample skill fixture。
- **Create** `tests/test_install.py` — pytest 单测(纯函数 + IO,用 `tmp_path`)。
- **Modify** `skills/skills-push/SKILL.md` — 插入 ④.a 引导 + ④.b README 重生成 + 需求1文档化。
- **Modify** `README.md` — 重写:四平台安装说明 + 修正 skill 清单 + 触发词表。

---

## Task 1: 测试脚手架 + skill 发现与解析

**Files:**
- Create: `tests/conftest.py`
- Create: `tests/test_install.py`
- Create: `scripts/__init__.py`
- Create: `scripts/install.py`

- [ ] **Step 1: 确认 pytest 可用**

Run: `python -m pytest --version`
Expected: 打印版本号。若报错,运行 `python -m pip install pytest`。

- [ ] **Step 2: 写 conftest fixture**

Create `tests/conftest.py`:

```python
import pytest
from pathlib import Path


@pytest.fixture
def sample_repo(tmp_path: Path) -> Path:
    """造一个最小仓库:含两个 skill(一个有 scripts,一个无)。"""
    skills = tmp_path / "skills"
    # jenkinser: 有 scripts + <skill-dir> 占位符
    jk = skills / "jenkinser"
    (jk / "scripts").mkdir(parents=True)
    (jk / "scripts" / "jenkinser.py").write_text("print('hi')", encoding="utf-8")
    (jk / "scripts" / "config.json").write_text('{"secret": 1}', encoding="utf-8")  # 敏感文件
    (jk / "SKILL.md").write_text(
        "---\nname: jenkinser\ndescription: Jenkins 部署。触发词:部署、deploy、jenkins。\n---\n\n"
        "# Jenkinser\n\npython <skill-dir>/scripts/jenkinser.py deploy\n",
        encoding="utf-8",
    )
    # skills-push: 纯指令,无 scripts
    sp = skills / "skills-push"
    sp.mkdir(parents=True)
    (sp / "SKILL.md").write_text(
        "---\nname: skills-push\ndescription: 推送 skill 到仓库。\n---\n\n# Skills Push\n",
        encoding="utf-8",
    )
    return tmp_path
```

- [ ] **Step 3: 写失败测试(discovery + parse)**

Create `tests/test_install.py`:

```python
from pathlib import Path
from scripts import install


def test_discover_skills_finds_all(sample_repo: Path):
    found = install.discover_skills(sample_repo)
    names = sorted(p.parent.name for p in found)
    assert names == ["jenkinser", "skills-push"]


def test_discover_skills_recursive(tmp_path: Path):
    nested = tmp_path / "skills" / "bug-killer" / "bug-analyzer"
    nested.mkdir(parents=True)
    (nested / "SKILL.md").write_text("---\nname: bug-analyzer\ndescription: x\n---\n\nbody\n", encoding="utf-8")
    found = install.discover_skills(tmp_path)
    assert any(p.parent.name == "bug-analyzer" for p in found)


def test_parse_skill_md_extracts_fields(sample_repo: Path):
    skill_md = sample_repo / "skills" / "jenkinser" / "SKILL.md"
    parsed = install.parse_skill_md(skill_md)
    assert parsed["name"] == "jenkinser"
    assert "Jenkins 部署" in parsed["description"]
    assert "# Jenkinser" in parsed["body"]
    assert parsed["dir"].name == "jenkinser"


def test_parse_skill_md_strips_bom(tmp_path: Path):
    p = tmp_path / "SKILL.md"
    p.write_bytes("﻿---\nname: x\ndescription: y\n---\n\nbody\n".encode("utf-8"))
    parsed = install.parse_skill_md(p)
    assert parsed["name"] == "x"


def test_parse_skill_md_description_with_colon(tmp_path: Path):
    p = tmp_path / "SKILL.md"
    p.write_text("---\nname: x\ndescription: A: B 触发词:c\n---\n\nb\n", encoding="utf-8")
    parsed = install.parse_skill_md(p)
    assert parsed["description"] == "A: B 触发词:c"
```

Create `scripts/__init__.py`:

```python
# empty — makes scripts/ a package so tests can `from scripts import install`
```

- [ ] **Step 4: 运行测试,确认失败**

Run: `python -m pytest tests/test_install.py -v`
Expected: FAIL(`ModuleNotFoundError: No module named 'scripts.install'`)。

- [ ] **Step 5: 实现 discovery + parse**

Create `scripts/install.py`:

```python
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


def discover_skills(root: Path) -> list[Path]:
    """递归发现 root/skills 下所有 SKILL.md(精确小写),按路径排序。"""
    skills_root = root / "skills"
    if not skills_root.is_dir():
        return []
    return sorted(p for p in skills_root.rglob("SKILL.md") if p.is_file() and p.name == "SKILL.md")


def parse_skill_md(path: Path) -> dict:
    """解析 SKILL.md → {name, description, body, dir}。frontmatter 仅支持单行 key: value。"""
    text = path.read_text(encoding="utf-8")
    text = text.lstrip("﻿")  # 去 BOM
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
```

- [ ] **Step 6: 运行测试,确认通过**

Run: `python -m pytest tests/test_install.py -v`
Expected: 5 passed。

- [ ] **Step 7: Commit**

```bash
git add scripts/install.py scripts/__init__.py tests/conftest.py tests/test_install.py
git commit -m "feat(install): skill discovery + SKILL.md parsing with tests"
```

---

## Task 2: 规则渲染 + 级别决策(纯函数)

**Files:**
- Modify: `scripts/install.py`(追加函数)
- Modify: `tests/test_install.py`(追加测试)

- [ ] **Step 1: 写失败测试**

追加到 `tests/test_install.py`:

```python
def test_render_rule_remaps_frontmatter_and_path(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    rule = install.render_rule(skill, "./scripts/jenkinser")
    assert rule.startswith("---\n")
    assert "description: Jenkins 部署" in rule
    assert "alwaysApply: false" in rule
    assert "name:" not in rule.split("---", 2)[1]  # 丢弃原 name 键
    assert "<skill-dir>" not in rule
    assert "./scripts/jenkinser/jenkinser.py" in rule


def test_default_scope_ask_for_claude_codex():
    assert install.default_scope("claude") is None
    assert install.default_scope("codex") is None


def test_default_scope_project_for_cursor_qoder():
    assert install.default_scope("cursor") == "project"
    assert install.default_scope("qoder") == "project"
```

- [ ] **Step 2: 运行,确认失败**

Run: `python -m pytest tests/test_install.py -v`
Expected: 3 fail(`render_rule`/`default_scope` 未定义)。

- [ ] **Step 3: 实现渲染 + 决策**

追加到 `scripts/install.py`(`SENSITIVE` 定义之后):

```python
# 平台配置: family=skill(直接用 SKILL.md) | rule(渲染规则文件)
PLATFORMS = {
    "claude": {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".claude/skills"},
    "codex":  {"family": "skill", "user_supported": True,  "proj_skills_subdir": ".codex/skills"},
    "cursor": {"family": "rule",  "user_supported": False, "rule_subdir": ".cursor/rules", "ext": ".mdc"},
    "qoder":  {"family": "rule",  "user_supported": False, "rule_subdir": ".qoder/rules",  "ext": ".md"},
}


def render_rule(skill: dict, scripts_rel: str) -> str:
    """把 skill 渲染成 Cursor/Qoder 规则文本。
    - frontmatter: description(原样) + alwaysApply:false;丢弃 name。
    - 正文: <skill-dir> 替换为 scripts_rel。
    """
    body = skill["body"].replace("<skill-dir>", scripts_rel)
    return f"---\ndescription: {skill['description']}\nalwaysApply: false\n---\n\n{body}"


def default_scope(platform: str) -> str | None:
    """返回该平台的默认安装级别;None 表示需询问用户(claude/codex)。"""
    cfg = PLATFORMS.get(platform)
    if cfg is None:
        raise ValueError(f"未知平台: {platform}")
    return None if cfg["user_supported"] else "project"
```

- [ ] **Step 4: 运行,确认通过**

Run: `python -m pytest tests/test_install.py -v`
Expected: 8 passed。

- [ ] **Step 5: Commit**

```bash
git add scripts/install.py tests/test_install.py
git commit -m "feat(install): rule rendering + per-platform scope decision"
```

---

## Task 3: 安装操作(用户级 + 项目级,IO)

**Files:**
- Modify: `scripts/install.py`(追加 IO 函数)
- Modify: `tests/test_install.py`(追加测试)

- [ ] **Step 1: 写失败测试**

追加到 `tests/test_install.py`:

```python
def test_install_user_level_copies_skill_dir_excluding_sensitive(sample_repo: Path, monkeypatch):
    # 把家目录重定向到 tmp,避免污染真实 ~/.claude
    fake_home = sample_repo / "home"
    fake_home.mkdir()
    monkeypatch.setattr(install.Path, "home", staticmethod(lambda: fake_home))

    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    dest = install.install_user_level(skill, "claude", repo_root=sample_repo, link=False)
    assert (dest / "SKILL.md").is_file()
    assert (dest / "scripts" / "jenkinser.py").is_file()      # 脚本随行
    assert not (dest / "scripts" / "config.json").exists()    # 敏感文件排除


def test_install_project_level_rule_copies_scripts_relative(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    written = install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    rule = project / ".qoder" / "rules" / "jenkinser.md"
    assert rule.is_file()
    assert "./scripts/jenkinser/jenkinser.py" in rule.read_text(encoding="utf-8")
    assert (project / "scripts" / "jenkinser" / "jenkinser.py").is_file()
    assert not (project / "scripts" / "jenkinser" / "config.json").exists()  # 排敏
    assert rule in written


def test_install_project_level_no_scripts_only_rule(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "skills-push" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    assert (project / ".cursor" / "rules" / "skills-push.mdc").is_file()
    assert not (project / "scripts").is_dir()  # 无 scripts 不创建


def test_install_project_level_codex_copies_skill_dir(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "codex", project, repo_root=sample_repo)
    assert (project / ".codex" / "skills" / "jenkinser" / "SKILL.md").is_file()
```

- [ ] **Step 2: 运行,确认失败**

Run: `python -m pytest tests/test_install.py -v`
Expected: 4 fail(`install_user_level`/`install_project_level` 未定义)。

- [ ] **Step 3: 实现 IO 函数**

在 `scripts/install.py` 顶部 import 区追加 `import shutil`,并在文件末尾(`default_scope` 之后)追加:

```python
import shutil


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
```

- [ ] **Step 4: 运行,确认通过**

Run: `python -m pytest tests/test_install.py -v`
Expected: 12 passed。

- [ ] **Step 5: Commit**

```bash
git add scripts/install.py tests/test_install.py
git commit -m "feat(install): user-level + project-level install with sensitive-file exclusion"
```

---

## Task 4: CLI main + 无 BOM 写出 + 交互式级别询问

**Files:**
- Modify: `scripts/install.py`(追加 `main`)
- Modify: `tests/test_install.py`(追加 CLI 集成测试)

- [ ] **Step 1: 写失败测试(CLI 行为)**

追加到 `tests/test_install.py`:

```python
def test_no_bom_written(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    raw = (project / ".qoder" / "rules" / "jenkinser.md").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # 无 UTF-8 BOM


def test_cli_list_prints_skills(sample_repo: Path, capsys, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", sample_repo)
    monkeypatch.setattr(install, "SKILLS_DIR", sample_repo / "skills")
    rc = install.main(["--list"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "jenkinser" in out and "skills-push" in out


def test_cli_dry_run_no_write(sample_repo: Path, capsys, monkeypatch):
    monkeypatch.setattr(install, "REPO_ROOT", sample_repo)
    monkeypatch.setattr(install, "SKILLS_DIR", sample_repo / "skills")
    rc = install.main(["jenkinser", "--target", "qoder", "--scope", "project",
                       "--project", str(sample_repo / "myapp"), "--dry-run"])
    assert rc == 0
    assert not (sample_repo / "myapp").exists()  # dry-run 不落盘
```

- [ ] **Step 2: 运行,确认失败**

Run: `python -m pytest tests/test_install.py -v`
Expected: 3 fail(`main` 未定义)。

- [ ] **Step 3: 实现 main**

在 `scripts/install.py` 顶部 import 区追加 `import argparse`、`import sys`,并在文件末尾追加:

```python
import argparse
import sys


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

    parsed = [parse_skill_md(s) for s in discover_skills(REPO_ROOT)]

    if args.list or (not args.skill and not args.all):
        print("可装 skill:")
        for s in parsed:
            print(f"  - {s['name']}: {s['description'][:60]}")
        return 0

    targets = ["claude", "codex", "cursor", "qoder"] if args.target == "all" else [args.target]

    if args.all:
        selected = parsed
    else:
        selected = [s for s in parsed if s["name"] == args.skill or s["dir"].name == args.skill]
        if not selected:
            print(f"❌ 未找到 skill: {args.skill}")
            return 1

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
```

- [ ] **Step 4: 运行,确认通过**

Run: `python -m pytest tests/test_install.py -v`
Expected: 15 passed。

- [ ] **Step 5: 手动冒烟**

Run: `python scripts/install.py --list`
Expected: 列出 8 个真实 skill(bug-killer 套件 4 个 + jenkinser/langfuser/opser/skills-push)。

Run: `python scripts/install.py jenkinser --target qoder --scope project --project /tmp/smoke --dry-run`
Expected: 打印 `[dry-run] jenkinser → qoder (project) @ /tmp/smoke`,不创建文件。

- [ ] **Step 6: Commit**

```bash
git add scripts/install.py tests/test_install.py
git commit -m "feat(install): CLI with --list/--target/--scope/--project/--link/--dry-run, no-BOM writes"
```

---

## Task 5: 增强 skills-push(引导 + README 重生成)

**Files:**
- Modify: `skills/skills-push/SKILL.md`

> skills-push 是指令型 skill。本任务改写其 SKILL.md,加入 ④.a 引导与 ④.b README 重生成。

- [ ] **Step 1: 在步骤 ④ 顶部加需求1说明**

在 `skills/skills-push/SKILL.md` 步骤 ④「1. 收集文件」之前插入:

```markdown
**自带脚本保证**:复制时整目录拷贝,每个 skill 的 `scripts/` 随行,确保推送的 skill 可用。**不解析** skill 对其他 skill 的依赖(保持简单);编排型 skill(如 bug-killer)仍依赖目标用户已自行安装其引用的 skill。
```

- [ ] **Step 2: 在步骤 ④ 末尾(commit 前)插入 ④.a 引导**

在「全部 skill 复制完成后」与现有 `git add` 之间插入:

```markdown
### ④.a 多平台引导(检测 + 补 install.py)

检查目标仓库 `<repo>/scripts/install.py` 是否存在:

- **不存在** → 从源仓库 `copilot-skills/scripts/install.py` 复制到 `<repo>/scripts/install.py`(使该库支持 Claude/Codex/Cursor/Qoder 一键安装,可被分享后快速使用)。
- **已存在** → 跳过(幂等,不覆盖用户本地改动)。

> 这是写**仓库根目录**文件(`<repo>/scripts/`),不在 skills 目标路径下。用 Bash 直接 `cp`。
```

- [ ] **Step 3: 紧接 ④.a 之后插入 ④.b README 重生成**

插入:

```markdown
### ④.b 重生成目标库 README(整份覆盖,保留 CUSTOM NOTES)

重新分析目标库当前 `skills/` 内容,生成一份适用的新 README 并整份覆盖 `<repo>/README.md`(不要简单追加更新内容)。

**生成方式**:由你(agent)直接生成(不用 Python 脚本)。读取目标库 `skills/**/SKILL.md` 的 name/description/触发词,按下述结构组织:

1. **项目简介**:一句话——本库是 skills 集合,支持 Claude/Codex/Cursor/Qoder 安装。
2. **多平台安装**:
   ```bash
   git clone <目标库 url> <任意目录>
   cd <任意目录>
   python scripts/install.py --list
   python scripts/install.py <skill>          # 交互式选平台/级别
   python scripts/install.py <skill> --target qoder --scope project --project <工作项目>
   ```
   附四平台目标目录说明(`~/.claude/skills`、`~/.codex/skills`、`<项目>/.cursor/rules`、`<项目>/.qoder/rules`)与 Codex 重启/fallback 注记。
3. **Skill 清单表**:`| name | 说明 | 触发词 | 状态 |`,逐个 skill 一行(按目标库实际 skills 填,不是源仓库清单)。
4. **凭据配置**:需要 setup.py 的 skill(如 jenkinser/langfuser/opser)列出 `python skills/<name>/scripts/setup.py`。

**CUSTOM NOTES 保留规则**:若旧 README 含 `<!-- CUSTOM NOTES -->` 与 `<!-- END CUSTOM NOTES -->` 之间的内容,原样回填到新 README 末尾;无此标记则不保留。其余内容整份覆盖。
```

- [ ] **Step 4: 更新步骤 ⑤ 的 commit 范围**

把步骤 ⑤ 的 `git add <target-path>/` 改为:

```markdown
git add <target-path>/ scripts/install.py README.md
git status --short  # 确认变更(含 install.py、README)
```

并在 commit message 模板补充(若本次含引导):新增一行 `Bootstrap: multi-platform install + README regenerated`。

- [ ] **Step 5: 更新「输出」与「增量更新」小节**

「输出」补充:`scripts/install.py`(首次引导时)、重生成后的 `README.md`。
「增量更新」补充:每次推送后都执行 ④.b 重生成 README(反映最新 skills);install.py 已就位则不重复复制。

- [ ] **Step 6: 校验文档自洽**

Run: `grep -n "④.a\|④.b\|CUSTOM NOTES\|install.py" skills/skills-push/SKILL.md`
Expected: 命中各插入点。

- [ ] **Step 7: Commit**

```bash
git add skills/skills-push/SKILL.md
git commit -m "feat(skills-push): bootstrap install.py + regenerate target README (preserve CUSTOM NOTES)"
```

---

## Task 6: 重写源仓库 README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 重写 README**

整体替换 `README.md` 为:

````markdown
# Copilot Skills

自研 Skills 集合,支持 Claude Code / Codex / Cursor / Qoder 一键安装。集中管理、版本控制、快速分发。

## 目录结构

```
copilot-skills/
├── skills/            # Skill 源(SKILL.md + scripts/),版本控制主体
│   ├── bug-killer/    # Bug 全链路分析套件(含 bug-analyzer/bug-fix/context-manager)
│   ├── jenkinser/     # Jenkins 自动部署
│   ├── langfuser/     # Langfuse 可观测性查询
│   ├── opser/         # Ops 平台部署信息查询
│   └── skills-push/   # Skill 远程部署工具
├── scripts/install.py # 多 Agent 安装器
└── docs/superpowers/  # 设计文档与实现计划
```

## 安装

前置:克隆到任意位置。

```bash
git clone https://gitee.com/renkee/copilot-skills.git ~/anywhere/copilot-skills
cd ~/anywhere/copilot-skills
```

```bash
python scripts/install.py --list                    # 列出可装 skill
python scripts/install.py jenkinser                 # 交互式:选平台 + 级别
python scripts/install.py --all                     # 全装
python scripts/install.py jenkinser --target cursor --scope project --project ~/code/myapp
python scripts/install.py jenkinser --target claude --scope user --link   # 开发软链
```

### 各平台说明

| 平台 | 用户级 | 项目级 | 说明 |
|---|---|---|---|
| Claude Code | `~/.claude/skills/<name>/` | `<项目>/.claude/skills/<name>/` | 两种都支持,安装时询问 |
| Codex | `~/.codex/skills/<name>/` | `<项目>/.codex/skills/<name>/` | 两种都支持;用户级有已知发现 bug,装完重启会话,不生效则用项目级 |
| Cursor | — | `<项目>/.cursor/rules/<name>.mdc` | 仅项目级,规则 + 脚本落进项目,可 git 分享 |
| Qoder | — | `<项目>/.qoder/rules/<name>.md` | 仅项目级,Model Decision 触发 |

需要凭据的 skill(jenkinser/langfuser/opser)安装后运行:
```bash
python <克隆目录>/skills/<name>/scripts/setup.py
```

## 当前 Skills

| Skill | 说明 | 触发词 | 状态 |
|---|---|---|---|
| bug-killer | Bug 全链路分析(集成 langfuser/slser/opser) | 定位 bug、根因分析、排查问题 | 已就绪 |
| jenkinser | Jenkins 自动部署 | 部署、deploy、jenkins、构建、发布 | 已就绪 |
| langfuser | Langfuse trace/session 查询分析 | 查 trace、追踪调用链、查 session | 已就绪 |
| opser | Ops 平台部署信息查询 | ops、部署信息、哪个分支、环境 | 已就绪 |
| skills-push | Skill 远程部署 | 推送 skill、部署 skill、push skill | 已就绪 |

## 开发者

新增 skill:在 `skills/` 下建目录,放 `SKILL.md`(含 frontmatter `name`/`description`)+ 可选 `scripts/`。`install.py` 递归自动发现,无需注册。敏感文件(`config.json`/`env-config.json`/`.env`/`credentials.json`)安装时自动排除。

部署到分发库:用 `skills-push` skill(会自动引导多平台安装能力并重生成目标库 README)。

## 依赖

- Python 3.8+
- 各 skill 额外依赖见各自 SKILL.md
````

- [ ] **Step 2: 校验清单与实际一致**

Run: `ls skills/`
Expected: `bug-killer jenkinser langfuser opser skills-push` —— 与 README 表一致。

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: rewrite README for multi-agent install + corrected skill inventory"
```

---

## Task 7: 端到端验证 + 部署到 maycur-skills-repository

> 本任务含**对外推送**(写远程仓库),执行前向用户确认。

**Files:** 无源码改动;操作 `skills-context/repos/maycur-skills-repository/`。

- [ ] **Step 1: 本地项目级冒烟(全部 skill → qoder)**

Run: `python scripts/install.py --all --target qoder --scope project --project /tmp/qoder-smoke`
Expected: 生成 8 个 `.qoder/rules/*.md` + 各 skill 的 `scripts/` 拷入 `/tmp/qoder-smoke/scripts/`(bug-killer 套件无 scripts 则只生成规则);敏感文件未拷贝。

抽查:
Run: `head -5 /tmp/qoder-smoke/.qoder/rules/jenkinser.md`
Expected: frontmatter `description:` + `alwaysApply: false`,无 `<skill-dir>`,路径为 `./scripts/jenkinser/...`。

- [ ] **Step 2: 用户级冒烟(claude,验证脚本随行)**

Run: `python scripts/install.py langfuser --target claude --scope user`
Expected: `~/.claude/skills/langfuser/` 存在且含 `scripts/`。

- [ ] **Step 3: 向用户确认是否部署到 maycur-skills-repository**

部署会推送到远程。**停在此步向用户确认** git URL、分支、是否执行。得到确认后继续。

- [ ] **Step 4: 用增强后的 skills-push 部署**

按 `skills-push` SKILL.md 新流程执行(或手动等价):对 `maycur-skills-repository` 推送全部 skill,触发 ④.a 引导(补 `scripts/install.py`)与 ④.b README 重生成。

手动等价(若不走 skills-push):
```bash
cd skills-context/repos/maycur-skills-repository
mkdir -p scripts
cp ../../../scripts/install.py scripts/install.py   # 引导
# 由 agent 按新 README 结构重生成 README.md(保留 CUSTOM NOTES,若有)
git add skills/ scripts/install.py README.md
git commit -m "feat: multi-platform install bootstrap + README regenerate"
git push origin main
```

- [ ] **Step 5: 验证分发库可用性**

Run: `ls skills-context/repos/maycur-skills-repository/scripts/install.py && head -20 skills-context/repos/maycur-skills-repository/README.md`
Expected: install.py 存在;README 含四平台安装说明 + 真实 skill 清单。

- [ ] **Step 6: 清理冒烟产物**

Run: `rm -rf /tmp/qoder-smoke`
Expected: 无输出。

---

## Self-Review(已执行)

**1. Spec coverage:**
- install.py 探测仓库根 → Task 1(`REPO_ROOT`)。
- skill 递归发现 → Task 1(`discover_skills`)。
- 按平台选级别(claude/codex 询问、cursor/qoder 默认项目级)→ Task 2 + Task 4(`default_scope`/`_pick_scope`)。
- 用户级复制/软链 → Task 3(`install_user_level`,含 repo_root 参数)。
- 项目级:cursor/qoder 渲染规则 + 拷脚本相对路径;claude/codex 拷目录 → Task 3(`install_project_level`)。
- frontmatter 重映射 + `<skill-dir>` 替换 → Task 2(`render_rule`)。
- 无 BOM / 文件名小写 → Task 1(parse 去 BOM)+ Task 4(`test_no_bom_written`);写出用 `write_text(encoding="utf-8")` 默认无 BOM。
- 需求1 自带 scripts 文档化 → Task 5 Step 1。
- 需求2 README 重生成(agent,保留 CUSTOM NOTES)→ Task 5 Step 3。
- 需求3 引导 install.py → Task 5 Step 2。
- 源仓库 README 重写 → Task 6。
- 端到端 + maycur 部署 → Task 7。
- Codex 重启/fallback 注记 → Task 6 README + Task 5 ④.b 模板。

**2. Placeholder scan:** 无 TBD/TODO;Task 3 测试均为可直接运行的完整代码(无占位笔误)。

**3. Type consistency:** `discover_skills(root)→list[Path]`、`parse_skill_md(path)→dict`、`render_rule(skill, scripts_rel)→str`、`default_scope(platform)→str|None`、`install_user_level(skill, platform, repo_root, link=False)→Path`、`install_project_level(skill, platform, project, repo_root)→list[Path]`、`main(argv)→int`——签名跨任务一致;`main` 中以 `REPO_ROOT` 传入两个 install 函数的 `repo_root` 形参,一致。`PLATFORMS` 的键(`proj_skills_subdir`/`rule_subdir`/`ext`/`user_supported`/`family`)在 Task 2 定义、Task 3 消费,一致。
