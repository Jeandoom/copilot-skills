# Qoder 安装改用 skill 家族 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `install.py` 的 Qoder 安装从 `family: "rule"`（`.qoder/rules/*.md`）改为 `family: "skill"`（`.qoder/skills/`），使 `/tb`、`/yuquer` 等 `/` 命令可显式调用；并自动清理旧版 rule 遗留文件。

**Architecture:** 1 行 `PLATFORMS` 配置改动让 qoder 走现有 skill 家族分支（整目录拷贝到 `.qoder/skills/<rel>/`）；新增 `_cleanup_legacy_qoder_rules` 在 qoder 安装时删除 `.qoder/rules/<flat>.md` 旧遗留；同步更新 5 个被波及的测试 + 新增 2 个测试；同一改动同步到分发仓库 `maycur-skills-repository` 并提交。

**Tech Stack:** Python 3（pathlib / argparse / shutil），pytest。无新依赖。

**Spec:** `docs/superpowers/specs/2026-06-15-qoder-skill-family-install-design.md`

---

## 涉及文件

- **修改（dev 仓库 `D:\git\copilot-skills`）：**
  - `scripts/install.py` — qoder `PLATFORMS` 配置、新增清理函数、skill 分支调用、render_rule docstring
  - `tests/test_install.py` — 5 个用例改断言、2 个新增用例
- **修改（分发仓库 `D:\git\copilot-skills\skills-context\repos\maycur-skills-repository`）：**
  - `scripts/install.py` — 同一组 install.py 改动（该仓库无 tests/）

---

## Task 1: 更新/新增测试到新契约（RED）

**Files:**
- Modify: `tests/test_install.py`

本任务只动测试，不改 `install.py`。改完后所有 qoder 相关测试应失败（期望 RED），因为代码仍是 rule 家族。

- [ ] **Step 1: 把 rule 路径覆盖用例从 qoder 切到 cursor**

把 `test_install_project_level_rule_copies_scripts_relative`（约 L91-100）整体替换为：

```python
def test_install_project_level_rule_copies_scripts_relative(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    written = install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    rule = project / ".cursor" / "rules" / "jenkinser.mdc"
    assert rule.is_file()
    assert "./scripts/jenkinser/jenkinser.py" in rule.read_text(encoding="utf-8")
    assert (project / "scripts" / "jenkinser" / "jenkinser.py").is_file()
    assert not (project / "scripts" / "jenkinser" / "config.json").exists()  # 排敏
    assert rule in written
```

- [ ] **Step 2: qoder 幂等覆盖用例改断言到 skill 目录**

把 `test_install_project_level_idempotent_overwrite`（约 L118-126）替换为：

```python
def test_install_project_level_idempotent_overwrite(sample_repo: Path):
    """重复安装到同一目标必须干净覆盖(覆盖 dest 清理路径),敏感文件仍排除。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)  # 第二次走清理路径
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "jenkinser.py").is_file()
    assert not (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "config.json").exists()
```

- [ ] **Step 3: 嵌套斜杠名用例改断言到 skill 嵌套目录**

把 `test_install_project_level_nested_slash_name`（约 L129-146）的尾部断言（安装调用之后的部分）替换为：

```python
    install.install_project_level(
        install.parse_skill_md(sk / "SKILL.md"), "qoder", project, repo_root=tmp_path
    )
    # skill 家族保留嵌套结构:bug-killer/bug-analyzer → .qoder/skills/bug-killer/bug-analyzer/
    assert (project / ".qoder" / "skills" / "bug-killer" / "bug-analyzer" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "bug-killer" / "bug-analyzer" / "scripts" / "tool.py").is_file()
```

（用例前半段造 `sk` 目录 + 写 SKILL.md 的 setup 代码保持不变。）

- [ ] **Step 4: BOM 用例从 qoder 切到 cursor**

把 `test_no_bom_written`（约 L149-154）替换为：

```python
def test_no_bom_written(sample_repo: Path):
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    install.install_project_level(skill, "cursor", project, repo_root=sample_repo)
    raw = (project / ".cursor" / "rules" / "jenkinser.mdc").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")  # 无 UTF-8 BOM
```

- [ ] **Step 5: teambition 排敏用例第二段改断言到 skill 整目录拷贝**

把 `test_install_excludes_teambition_credentials`（约 L222-225）的第二段（qoder 项目级那 4 行注释+断言）替换为：

```python
    # 整目录拷贝路径(qoder 项目级,skill 家族):scripts/ 内的 .teambition-token 必须排除
    install.install_project_level(skill, "qoder", project, repo_root=tmp_path)
    assert (project / ".qoder" / "skills" / "tb" / "scripts" / "tb.py").is_file()
    assert not (project / ".qoder" / "skills" / "tb" / "scripts" / ".teambition-token").exists()
```

（该用例第一段 claude 断言保持不变。）

- [ ] **Step 6: 新增两个 qoder-skill 用例**

在文件末尾追加：

```python
def test_qoder_installs_as_skill(sample_repo: Path):
    """qoder 改用 skill 家族:整目录拷到 .qoder/skills/<rel>/,scripts 随行,不建 .qoder/rules/。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    written = install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
    assert (project / ".qoder" / "skills" / "jenkinser" / "scripts" / "jenkinser.py").is_file()
    assert not (project / ".qoder" / "rules").is_dir()
    assert (project / ".qoder" / "skills" / "jenkinser") in written


def test_qoder_cleanup_removes_legacy_rule(sample_repo: Path):
    """安装 qoder skill 时清理旧版 rule 遗留 .qoder/rules/<flat>.md,但保留无关规则文件。"""
    skill = install.parse_skill_md(sample_repo / "skills" / "jenkinser" / "SKILL.md")
    project = sample_repo / "myapp"
    rules_dir = project / ".qoder" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "jenkinser.md").write_text("# stale rule", encoding="utf-8")
    (rules_dir / "superpowers-zh.md").write_text("# keep me", encoding="utf-8")
    install.install_project_level(skill, "qoder", project, repo_root=sample_repo)
    assert not (rules_dir / "jenkinser.md").exists()        # 旧 rule 已清
    assert (rules_dir / "superpowers-zh.md").is_file()      # 无关规则保留
    assert (project / ".qoder" / "skills" / "jenkinser" / "SKILL.md").is_file()
```

- [ ] **Step 7: 跑测试,确认 RED**

Run: `python -m pytest tests/test_install.py -v`
Expected RED（5 个 qoder-skill 用例）：
- `test_install_project_level_idempotent_overwrite`
- `test_install_project_level_nested_slash_name`
- `test_install_excludes_teambition_credentials`（qoder 第二段失败→整用例失败）
- `test_qoder_installs_as_skill`（新增）
- `test_qoder_cleanup_removes_legacy_rule`（新增）

Expected PASS（切到 cursor 的 2 个用例,因 cursor 仍是 rule 家族,旧代码即可满足）：
- `test_install_project_level_rule_copies_scripts_relative`
- `test_no_bom_written`

其余用例（discover/parse/render_rule/default_scope/install_user_level/codex/cli）仍 PASS。

---

## Task 2: 实现 config 改动 + 清理函数（GREEN）

**Files:**
- Modify: `scripts/install.py`

- [ ] **Step 1: 改 qoder PLATFORMS 配置行**

把 `scripts/install.py` 中（约 L27）：

```python
    "qoder":  {"family": "rule",  "user_supported": False, "rule_subdir": ".qoder/rules",  "ext": ".md"},
```

替换为：

```python
    "qoder":  {"family": "skill", "user_supported": False, "proj_skills_subdir": ".qoder/skills"},
```

- [ ] **Step 2: 新增清理函数**

在 `_copy_skill_dir` 函数定义之后（约 L92 后，`install_user_level` 之前）插入：

```python
def _cleanup_legacy_qoder_rules(skill: dict, project: Path) -> None:
    """删除旧版 rule-family 安装遗留的 .qoder/rules/<flat>.md(已改用 skill 家族)。"""
    flat = skill["name"].replace("/", "-")
    stale = project / ".qoder" / "rules" / f"{flat}.md"
    if stale.is_file():
        stale.unlink()
```

- [ ] **Step 3: 在 skill 分支调用清理（仅 qoder）+ 更新注释**

把 `install_project_level` 中（约 L120-124）：

```python
    if cfg["family"] == "skill":  # claude/codex
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
```

替换为：

```python
    if cfg["family"] == "skill":  # claude/codex/qoder
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
        if platform == "qoder":
            _cleanup_legacy_qoder_rules(skill, project)
```

- [ ] **Step 4: 更新 render_rule docstring（Cursor 专属）**

把 `render_rule` 的 docstring 首行（约 L60）：

```python
    """把 skill 渲染成 Cursor/Qoder 规则文本。
```

替换为：

```python
    """把 skill 渲染成 Cursor 规则文本。
```

- [ ] **Step 5: 跑全套测试,确认 GREEN**

Run: `python -m pytest tests/test_install.py -v`
Expected: 全部 PASS（13→15 个用例）。

- [ ] **Step 6: 实跑验证（dry-run + 落盘）**

Run:
```bash
python scripts/install.py --target qoder --project /tmp/qoder-verify --all --dry-run
python scripts/install.py --target qoder --project /tmp/qoder-verify --all
```
Expected: dry-run 打印 `→ qoder (project)`；落盘后 `ls /tmp/qoder-verify/.qoder/skills/` 出现各 skill 目录（含 SKILL.md），`.qoder/rules/` 不被本仓库 skill 创建。

清理: `rm -rf /tmp/qoder-verify`

- [ ] **Step 7: 提交（dev 仓库）**

```bash
git add scripts/install.py tests/test_install.py
git commit -m "$(cat <<'EOF'
fix(install): Qoder 改用 skill 家族,支持 / 命令显式调用

Qoder 规则(.qoder/rules/)基于上下文自动加载,不支持 / 命令调用。改用
.qoder/skills/ 消费原生 SKILL.md,使 /tb /yuquer 等可正常触发。安装时
清理旧版 rule 遗留 .qoder/rules/<flat>.md。

Co-Authored-By: Claude <noreply@anthropic.com>
EOF
)"
```

---

## Task 3: 同步到分发仓库 maycur-skills-repository 并提交

**Files:**
- Modify: `skills-context/repos/maycur-skills-repository/scripts/install.py`

该仓库的 `install.py` 与 dev 仓库几乎一致（仅 `SENSITIVE` 集合少了 `.teambition` 两项,与本次无关）。应用同一组改动。

- [ ] **Step 1: 改 qoder PLATFORMS 配置行**

文件 `skills-context/repos/maycur-skills-repository/scripts/install.py` 中（约 L24）：

```python
    "qoder":  {"family": "rule",  "user_supported": False, "rule_subdir": ".qoder/rules",  "ext": ".md"},
```

替换为：

```python
    "qoder":  {"family": "skill", "user_supported": False, "proj_skills_subdir": ".qoder/skills"},
```

- [ ] **Step 2: 新增清理函数**

在 `_copy_skill_dir` 之后（约 L88 后）插入：

```python
def _cleanup_legacy_qoder_rules(skill: dict, project: Path) -> None:
    """删除旧版 rule-family 安装遗留的 .qoder/rules/<flat>.md(已改用 skill 家族)。"""
    flat = skill["name"].replace("/", "-")
    stale = project / ".qoder" / "rules" / f"{flat}.md"
    if stale.is_file():
        stale.unlink()
```

- [ ] **Step 3: skill 分支调用清理 + 注释**

`install_project_level` 中（约 L117-121）：

```python
    if cfg["family"] == "skill":  # claude/codex
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
```

替换为：

```python
    if cfg["family"] == "skill":  # claude/codex/qoder
        rel = skill["dir"].relative_to(repo_root / "skills")
        dest = project / cfg["proj_skills_subdir"] / rel
        _copy_skill_dir(skill["dir"], dest)
        written.append(dest)
        if platform == "qoder":
            _cleanup_legacy_qoder_rules(skill, project)
```

- [ ] **Step 4: 更新 render_rule docstring**

`render_rule` docstring 首行（约 L60）`Cursor/Qoder` → `Cursor`：

```python
    """把 skill 渲染成 Cursor 规则文本。
```

- [ ] **Step 5: 语法自检（该仓库无 tests/）**

Run:
```bash
cd skills-context/repos/maycur-skills-repository
python -c "import ast; ast.parse(open('scripts/install.py', encoding='utf-8').read()); print('syntax OK')"
python scripts/install.py --target qoder --project /tmp/qoder-verify2 --all --dry-run
```
Expected: `syntax OK`；dry-run 打印各 skill `→ qoder (project)`。
清理: `rm -rf /tmp/qoder-verify2`

- [ ] **Step 6: 提交（分发仓库）**

```bash
cd skills-context/repos/maycur-skills-repository
git add scripts/install.py
git commit -m "$(cat <<'EOF'
fix(install): Qoder 改用 skill 家族,支持 / 命令显式调用

Qoder 规则(.qoder/rules/)基于上下文自动加载,不支持 / 命令调用。改用
.qoder/skills/ 消费原生 SKILL.md,使 /tb /yuquer 等可正常触发。安装时
清理旧版 rule 遗留 .qoder/rules/<flat>.md。

Co-Authored-By: Claude <noreply@anthropic.com>
EOF
)"
```

- [ ] **Step 7: 报告 push 状态（不自动 push）**

两个仓库均为本地 commit。**不要自动 push**——向用户报告 dev 仓库与分发仓库各自的 commit hash，询问是否 push（分发仓库 push 后用户 clone/pull 即生效）。

---

## 自检（Self-Review）

- **Spec 覆盖**: §4.1 配置变更 → Task2 Step1/Task3 Step1 ✓；§4.2 清理函数 → Task2 Step2-3/Task3 Step2-3 ✓；§4.3 docstring → Task2 Step4/Task3 Step4 ✓；§5 测试变更表 5 改 + 2 新 → Task1 ✓；§7 提交两个仓库 → Task2 Step7/Task3 Step6 ✓。
- **占位符扫描**: 无 TBD/TODO；每个代码步骤都给了完整代码。
- **类型/命名一致**: 函数名 `_cleanup_legacy_qoder_rules`、参数 `(skill, project)`、`flat = skill["name"].replace("/", "-")`、`stale` 路径在 Task2 与 Task3 一致；测试断言路径 `.qoder/skills/<rel>/...` 与实现 `proj_skills_subdir` 一致。
