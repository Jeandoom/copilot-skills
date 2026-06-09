# Bug-Fix Skill 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现完整的 bug-fix skill，支持方案确认 → bugfix 分支创建 → 代码变更 → commit → 推送/合并 → 修复报告的全流程。

**Architecture:** 重写 bug-killer/bug-fix/SKILL.md 占位符为完整 skill 定义，微调编排器步骤 ⑧ 的调用描述。纯文档变更，无代码。

**Tech Stack:** Markdown SKILL.md 文档

---

### Task 1: 重写 bug-fix SKILL.md

**Files:**
- Rewrite: `C:/Users/admin/.claude/skills/bug-killer/bug-fix/SKILL.md`

- [ ] **Step 1: 用完整 skill 内容替换占位符文件**

将整个文件内容替换为以下完整 SKILL.md：

```markdown
---
name: bug-killer/bug-fix
description: Bug 修复执行器 — 根据分析报告确认方案、创建 bugfix 分支、执行代码变更、推送合并、生成修复报告。由 bug-killer 编排器在步骤 ⑧ 调用。触发词：修复 bug、写修复代码、fix bug。
---

# Bug Fix（Bug 修复器）

基于分析报告，确认修复方案、执行代码变更、推送合并、生成修复报告。

## 触发条件

- 由 `bug-killer` 编排器在步骤 ⑧ 调用
- 用户要求修复 bug
- 用户说"帮我修这个 bug"、"写修复代码"

## 输入

- **必须**：问题分析报告（`bugs/{bug_id}/01-问题分析报告.md`）
- **必须**：bug 上下文目录路径（包含 context.json 和 repos/）
- **必须**：context.json 中有项目的本地路径和当前分支信息

## 执行流程（6 步）

---

### 步骤 ①：确认修复方案

从分析报告中提取建议的解决方案，展示给用户选择。

**执行步骤**：

1. 读取 `bugs/{bug_id}/01-问题分析报告.md`
2. 提取"建议解决方案"部分
3. 对每个方案补充分析：

| 维度 | 说明 |
|------|------|
| 描述 | 方案的核心思路 |
| 优点 | 该方案的优势 |
| 缺点 | 该方案的不足 |
| 风险点 | 可能引入的回归风险、上下游影响 |
| 影响范围 | 涉及文件数、改动行数预估 |

4. 用 AskUserQuestion 让用户选择方案
5. 用户确认后，确定最终修改文件列表和变更内容

---

### 步骤 ②：创建 bugfix 分支

从 context.json 获取项目信息，创建修复分支。

**分支命名规则**：`bugfix-{yyyyMMdd}-{英文简述}`
- 日期：当天日期
- 英文简述：从 bug 描述提取关键词，kebab-case 格式，如 `mcp-error-none`、`timeout-retry`
- 向用户展示分支名，确认后创建

**执行命令**：

```bash
cd <project_path>
git checkout <current_branch>
git pull origin <current_branch>
git checkout -b bugfix-{yyyyMMdd}-{slug}
```

**失败处理**：

| 错误 | 处理 |
|------|------|
| 当前分支有未提交更改 | `git stash` 暂存后创建分支 |
| 远程分支已存在 | 提示用户，确认是否复用或换名 |
| 网络问题 | 重试 `git pull` 一次 |

---

### 步骤 ③：执行代码变更

按确认方案修改代码。

**执行规则**：

- 使用 Edit 工具在本地项目目录修改代码
- 变更严格限定在方案描述范围内，不做额外重构
- 每个文件变更后简要说明改了什么
- 如果涉及多个项目，每个项目分别变更

---

### 步骤 ④：本地 commit

变更完成后执行本地提交。

**commit message 格式**：

```
fix: <简短描述>

问题描述: <用户看到的现象>
根因: <根因分析>
修复方式: <如何修复>

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
```

**执行命令**：

```bash
cd <project_path>
git add <changed_files>
git status --short  # 确认变更文件列表
git commit -m "<commit_message>"
```

---

### 步骤 ⑤：推送/合并（用户确认）

向用户展示变更并询问后续操作。

**展示内容**：
- 变更文件列表
- `git diff --stat` 输出（变更统计）
- commit message

**用 AskUserQuestion 询问用户**：

| 选项 | 操作 |
|------|------|
| 仅推送 | `git push origin <bugfix-branch>` |
| 推送 + 创建 MR | push 后用 gitlaber 创建 Merge Request |
| 暂不操作 | 仅保留本地 commit |

**推送执行**：

- 用 Bash 执行 `git push origin <bugfix-branch>`
- 如需创建 MR，调用 gitlaber skill

**GitLab 权限处理规则**：

当 gitlaber 的 write 操作（创建 MR 等）返回权限不足时：

1. 向用户说明：**"GitLab API 权限不足，无法执行 {操作名}（原因：{具体错误}）。是否改用本地 git 命令或提供其他方式完成此操作？"**
2. 用户同意替代方案 → 执行
3. 用户不同意 → 停止该操作，记录到修复报告中，流程继续

**不强制执行任何用户不同意的操作。**

---

### 步骤 ⑥：生成修复报告

收集修复数据，调用 context-manager 生成报告。

**收集数据**：
- 选择的方案及选择理由
- 实际代码变更（文件列表、diff）
- commit hash（`git rev-parse HEAD`）
- 推送状态：已推送 / 未推送 / MR 链接
- bugfix 分支名

**调用 context-manager**：
- `context-manager.generate_report("fix", data)` → 生成 `02-修复报告.md`
- `context-manager.update_status("fix_report")` → 更新进度

**展示报告**：
- 将报告内容展示给用户确认
- 用户可要求修改报告内容

---

## 断点续查

如果修复流程中断，可通过 context.json 的 `steps_completed` 恢复：

| 已完成步骤 | 恢复点 |
|-----------|--------|
| `["fix_confirm"]` | 方案已确认，从步骤 ② 继续（创建分支） |
| `["fix_confirm", "fix_branch"]` | 分支已创建，从步骤 ③ 继续（代码变更） |
| `["fix_confirm", "fix_branch", "fix_code"]` | 代码已变更，从步骤 ④ 继续（commit） |
| `["fix_confirm", "fix_branch", "fix_code", "fix_commit"]` | 已 commit，从步骤 ⑤ 继续（推送） |

## 输出

- 修复代码变更（本地 bugfix 分支）
- `bugs/{bug_id}/02-修复报告.md`
- 推送状态记录在 context.json

## 依赖

- 工具：Edit（代码变更）、Bash（git 操作）、Read（读取报告）
- 前置：`bug-killer/bug-analyzer`（分析报告）
- 协作：`bug-killer/context-manager`（报告生成、状态更新）
- 协作：gitlaber（MR 创建，可选，权限不足时回退）
- 数据：context.json（项目路径、分支）、01-问题分析报告.md（解决方案）
```

- [ ] **Step 2: 验证文件写入正确**

Read 文件确认内容完整，frontmatter 正确。

---

### Task 2: 微调编排器步骤 ⑧

**Files:**
- Modify: `C:/Users/admin/.claude/skills/bug-killer/SKILL.md`

- [ ] **Step 1: 替换步骤 ⑧ 内容**

找到步骤 ⑧ 的完整内容（从 `### 步骤 ⑧` 到该 section 结束）：

```markdown
### 步骤 ⑧：修复（如有）

如果用户要求修复：
1. 调用 `bug-killer/bug-fix` 执行修复
2. 调用 `context-manager.generate_report("fix", data)` 生成 02-修复报告.md
3. 调用 `context-manager.update_status("fix_report")`

如果用户只要求分析，到此结束。
```

替换为：

```markdown
### 步骤 ⑧：修复（如有）

如果用户要求修复，调用 `bug-killer/bug-fix` 执行完整修复流程：
1. 确认修复方案（用户选择）
2. 创建 bugfix 分支
3. 执行代码变更
4. 本地 commit
5. 推送/合并（用户确认）
6. 生成修复报告并展示

bug-fix 内部会调用 context-manager.generate_report() 和 update_status()，编排器无需重复调用。

如果用户只要求分析，到此结束。
```

- [ ] **Step 2: 验证编排器文件一致性**

Read 文件确认步骤 ⑧ 改动正确，与其他步骤的格式一致。

---

### Task 3: 提交

- [ ] **Step 1: 提交设计文档和计划**

```bash
cd D:/git/copilot-skills
git add docs/superpowers/specs/2026-06-09-bug-fix-skill-design.md
git add docs/superpowers/plans/2026-06-09-bug-fix-skill.md
git commit -m "docs: add bug-fix skill design spec and implementation plan"
```

注意：bug-fix SKILL.md 和编排器 SKILL.md 位于全局 `C:/Users/admin/.claude/skills/`，不在 git 管理范围内，无需 git commit。只需验证文件内容正确。
