# Qoder 安装改用 skill 家族设计（修复 `/` 命令不可调用）

- 日期：2026-06-15
- 状态：已批准（设计阶段）
- 前置设计：[2026-06-12 多 Agent Skill 安装适配设计](2026-06-12-multi-agent-skill-install-design.md)

## 1. 背景

`install.py` 当前把 Qoder 归为 `family: "rule"`，安装为 `.qoder/rules/<flat>.md` 规则文件。原设计（见前置设计第 2 节）假设 Qoder 规则靠 "Model Decision" 激活即可等价于 skill。

实测发现该假设不成立：Qoder 规则是**基于上下文自动加载**的注入文本，**不支持 `/` 命令显式调用**。用户安装 `tb`、`yuquer`、`bug-killer` 等 skill 后无法用 `/tb`、`/yuquer` 触发，只能被动等模型根据上下文判断是否引用——不符合 skill 的使用预期。

Qoder 的 `.qoder/skills/` 目录消费原生 `SKILL.md`，支持 `/` 命令显式调用，与 Claude / Codex 同机制。

## 2. 目标与非目标

### 目标

- Qoder 安装改为 `family: "skill"`，落到 `.qoder/skills/<rel>/`，使 `/tb`、`/yuquer` 等命令可正常调用。
- 安装时自动清理旧版 rule 安装遗留的 `.qoder/rules/<flat>.md`，避免无功能的陈旧规则文件残留。
- 同步更新被波及的测试（5 个用例断言了旧的 qoder-rule 行为）。
- 修复提交进分发仓库 `maycur-skills-repository`（用户 clone 的源头），同时同步 dev 仓库 `copilot-skills` 的 `install.py`。

### 非目标

- 不自动清理 `scripts/<flat>/` 旧目录（见第 6 节已知限制）。
- 不为 Qoder 开启用户级安装（维持 `user_supported: False`，仅项目级）。
- 不改动 Cursor（仍为 rule 家族，唯一保留 rule 路径的平台）。

## 3. 关键事实（已调研确认）

- 嵌套 skill 的 `name` 用斜杠全路径（`bug-killer/bug-analyzer`），`flat = name.replace("/","-")` → `bug-killer-bug-analyzer.md`，与旧 rule 文件名一一对应。
- `install_project_level` 在 `family == "skill"` 分支：`dest = project / cfg["proj_skills_subdir"] / rel`，`rel` 为 skill 目录相对 `skills/` 的路径。嵌套结构原样保留（`bug-killer/bug-analyzer/SKILL.md`），`<skill-dir>/scripts` 引用就地成立（scripts 随目录整拷）。
- `render_rule` 改后仅 Cursor 使用；`.qoder/rules/` 是 Qoder 专属命名空间，Cursor 用 `.cursor/rules/`，二者不交叉。
- targets 执行顺序固定为 `claude, codex, cursor, qoder`（qoder 最后跑）。

## 4. 设计

### 4.1 配置变更（`PLATFORMS`）

```python
# 改前
"qoder": {"family": "rule",  "user_supported": False, "rule_subdir": ".qoder/rules",  "ext": ".md"},
# 改后
"qoder": {"family": "skill", "user_supported": False, "proj_skills_subdir": ".qoder/skills"},
```

`user_supported` 保持 `False`，`default_scope` 仍返回 `"project"`，无需改 `_pick_scope`。

### 4.2 清理旧 rule 遗留

新增辅助函数，在 `install_project_level` 的 qoder 分支调用：

```python
def _cleanup_legacy_qoder_rules(skill: dict, project: Path) -> None:
    """删除旧版 rule-family 安装遗留的 .qoder/rules/<flat>.md（已改用 skill 家族）。"""
    flat = skill["name"].replace("/", "-")
    stale = project / ".qoder" / "rules" / f"{flat}.md"
    if stale.is_file():
        stale.unlink()
```

- 仅删 `.qoder/rules/<flat>.md`，逐 skill 精准匹配；不删非本仓库 skill 的规则文件（如用户自有的 `superpowers-zh.md`）。
- 调用点：`install_project_level` 中改后 qoder 与 claude/codex 共用 `family == "skill"` 分支（注释由 `# claude/codex` 改为 `# claude/codex/qoder`）。在该分支内，仅当 `platform == "qoder"` 时、整目录拷贝**之后**调用清理——语义为「新结构就位，再清旧结构」，对 claude/codex 无副作用。

### 4.3 文档润色

`render_rule` docstring 由 "Cursor/Qoder" 改为 "Cursor"（该函数现为 Cursor 专属）。

## 5. 测试变更（`tests/test_install.py`，dev 仓库）

| 用例 | 变更 |
|---|---|
| `test_install_project_level_rule_copies_scripts_relative` | 平台由 `qoder` → `cursor`（保留 rule 路径 + `scripts/<flat>/` 相对路径覆盖，现仅 cursor 走此路） |
| `test_install_project_level_idempotent_overwrite` | qoder 断言由 `.qoder/rules/jenkinser.md` → `.qoder/skills/jenkinser/SKILL.md`（整目录覆盖） |
| `test_install_project_level_nested_slash_name` | qoder 断言由 `.qoder/rules/bug-killer-bug-analyzer.md` → `.qoder/skills/bug-killer/bug-analyzer/SKILL.md`（嵌套结构保留） |
| `test_no_bom_written` | 平台由 `qoder` → `cursor`（rule 文件 BOM 检查现属 cursor） |
| `test_install_excludes_teambition_credentials` 第二段 | qoder 的「scripts 拷贝路径」断言由 `project/scripts/tb/` → `project/.qoder/skills/tb/scripts/`（整目录拷贝含 scripts 在内） |

新增：

- `test_qoder_installs_as_skill`：断言 `.qoder/skills/jenkinser/SKILL.md` + `scripts/jenkinser.py` 在内，且不创建 `.qoder/rules/`。
- `test_qoder_cleanup_removes_legacy_rule`：预置 `.qoder/rules/jenkinser.md` 与无关的 `.qoder/rules/superpowers-zh.md`，安装后前者被删、后者保留。

## 6. 已知限制

旧版 rule 安装还会在项目根 `scripts/<flat>/` 留下扁平脚本目录。改用 skill 家族后 Qoder 不再创建它，但**不自动清理**：

- 该目录与 Cursor 共享命名空间（Cursor 仍 rule 家族，也写 `scripts/<flat>/`）。
- targets 顺序 `…, cursor, qoder`，若 qoder 无脑删 `scripts/<flat>/` 会误删紧邻创建的 Cursor 目录。
- 该遗留仅为磁盘冗余，不影响 Qoder 或 Cursor 功能。

一次性手动清理建议（仅在未同时安装 Cursor 时）：`rm -rf scripts/<flat>`。

## 7. 落地与提交

- dev 仓库 `copilot-skills`：改 `scripts/install.py` + `tests/test_install.py`，跑 `pytest`。
- 分发仓库 `maycur-skills-repository`（`skills-context/repos/maycur-skills-repository/`）：同步 `scripts/install.py` 同一改动并 `git commit`（用户 clone 的源头）。该仓库无 tests/。
- 验证：`python scripts/install.py --target qoder --project <tmp> --all --dry-run` 路径打印正确；实跑后 `.qoder/skills/` 出现 SKILL.md、`.qoder/rules/` 旧文件被清。

## 8. 回滚

仅需把 qoder 配置行还原为 `family: "rule"`。清理函数对不存在文件无副作用，保留无害。
