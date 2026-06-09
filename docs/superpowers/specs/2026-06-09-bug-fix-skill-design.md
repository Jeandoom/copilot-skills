# Design: bug-fix skill 实现

## 背景

bug-killer 套件的 `bug-fix` 子 skill 当前是占位符状态（仅含框架）。需要实现完整的 bug 修复流程：方案确认 → 分支创建 → 代码变更 → commit → 推送/合并 → 修复报告。

## 目标

实现 bug-fix skill，接管编排器步骤 ⑧ 的修复逻辑，支持：
- 基于分析报告确认修复方案（用户选择）
- 自动创建 bugfix 分支
- 本地代码变更 + commit
- 用户确认后推送/合并
- 生成修复报告

## 变更范围

| 文件 | 操作 |
|------|------|
| `bug-killer/bug-fix/SKILL.md` | **重写** — 从占位符变为完整 skill |
| `bug-killer/SKILL.md`（编排器） | **微调** — 步骤 ⑧ 细化调用方式 |

## 详细设计

### bug-fix SKILL.md

**Frontmatter**:
```yaml
---
name: bug-killer/bug-fix
description: Bug 修复执行器 — 根据分析报告确认方案、创建 bugfix 分支、执行代码变更、推送合并、生成修复报告。由 bug-killer 编排器在步骤 ⑧ 调用。
---
```

**执行流程（6 步）**:

---

#### 步骤 ①：确认修复方案

- 读取 `bugs/{bug_id}/01-问题分析报告.md` 中的建议解决方案
- 对每个方案补充说明：
  - **优缺点**：该方案的优势和不足
  - **风险点**：可能引入的回归风险、上下游影响
  - **影响范围**：涉及文件数、改动行数预估
- 用 AskUserQuestion 让用户选择方案
- 用户确认后，确定最终修改文件列表和变更内容

---

#### 步骤 ②：创建 bugfix 分支

- 从 context.json 获取项目的本地路径（`repos/{project}/` 或本地已有路径）和当前分支
- 根据日期和 bug 描述生成分支名：`bugfix-{yyyyMMdd}-{英文简述}`
  - 英文简述从 bug 描述提取关键词，kebab-case 格式，如 `mcp-error-none`
  - 向用户展示分支名，确认后创建
- 执行：
  ```bash
  cd <project_path>
  git checkout <current_branch>
  git pull origin <current_branch>
  git checkout -b bugfix-{yyyyMMdd}-{slug}
  ```

---

#### 步骤 ③：执行代码变更

- 按确认的方案，在本地项目目录使用 Edit 工具修改代码
- 变更严格限定在方案描述范围内，不做额外重构
- 每个文件变更后简要说明改了什么

---

#### 步骤 ④：本地 commit

- 变更完成后执行本地 commit：
  ```bash
  cd <project_path>
  git add <changed_files>
  git commit -m "fix: <简短描述>

  <详细说明问题、原因、修复方式>

  Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
  ```
- commit message 包含：问题描述、根因、修复方式

---

#### 步骤 ⑤：推送/合并（用户确认）

- 向用户展示变更摘要（文件列表 + diff 统计）
- 用 AskUserQuestion 询问用户需要的操作：

| 选项 | 操作 |
|------|------|
| 仅推送 | `git push origin <bugfix-branch>` |
| 推送 + 创建 MR | push 后用 gitlaber 创建 Merge Request |
| 暂不操作 | 仅保留本地 commit，不推送 |

**推送执行**：
- 用 Bash 执行 `git push`
- 创建 MR 时优先用 gitlaber skill

**权限处理规则**：
- gitlaber 的 write 操作（创建 MR 等）返回权限不足时：
  1. 向用户说明：**"GitLab API 权限不足，无法执行 {操作名}（原因：{具体错误}）。是否改用本地 git 命令或提供其他方式？"**
  2. 用户同意替代方案 → 执行
  3. 用户不同意 → 停止该操作，记录到修复报告中
- **不强制执行任何用户不同意的操作**

---

#### 步骤 ⑥：生成修复报告

- 收集修复数据：
  - 选择的方案及理由
  - 实际代码变更（文件列表、diff）
  - commit hash
  - 推送状态（已推送 / 未推送 / MR 链接）
- 调用 `context-manager.generate_report("fix", data)` 生成 `02-修复报告.md`
- 展示报告内容给用户确认
- 调用 `context-manager.update_status("fix_report")`

---

### 编排器步骤 ⑧ 微调

当前：
```markdown
### 步骤 ⑧：修复（如有）

如果用户要求修复：
1. 调用 `bug-killer/bug-fix` 执行修复
2. 调用 `context-manager.generate_report("fix", data)` 生成 02-修复报告.md
3. 调用 `context-manager.update_status("fix_report")`
```

调整为：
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
```

## 依赖

- 工具：Edit（代码变更）、Bash（git 操作）、Read（读取报告）
- 前置：`bug-killer/bug-analyzer`（分析报告）、`bug-killer/context-manager`（报告生成）
- 协作：gitlaber（MR 创建，可选，权限不足时回退）
- 数据：context.json（项目路径、分支信息）、01-问题分析报告.md（解决方案）

## 验证方式

1. 使用 bug-killer 处理一个已知 bug，走到步骤 ⑧
2. 确认方案选择流程正确展示选项
3. 确认 bugfix 分支正确创建
4. 确认代码变更与选定方案一致
5. 确认推送前有用户确认步骤
6. 确认权限不足时正确回退
7. 确认 02-修复报告.md 正确生成
