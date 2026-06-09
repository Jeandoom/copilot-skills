# Bug-Killer opser 必须依赖升级 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 bug-killer 流程中 opser 从"可选"升级为"必须"依赖，使仓库地址和分支确认以 opser 为核心路径。

**Architecture:** 修改 3 个 SKILL.md 文件（编排器 + bug-analyzer + context-manager），调整步骤 ④ 环境确认的流程结构和描述文字，opser 失败时提供安装引导或手动输入选项。

**Tech Stack:** Markdown skill 文档编辑

---

### Task 1: 更新 context-manager SKILL.md

**Files:**
- Modify: `C:/Users/admin/.claude/skills/bug-killer/context-manager/SKILL.md`

- [ ] **Step 1: 更新前置条件**

找到第 37 行：
```
- `opser` skill 可用（用于查询线上部署信息，可选）
```
替换为：
```
- `opser` skill 可用（**必须**，用于查询 git 仓库地址和分支）
```

- [ ] **Step 2: 重写 confirm_environment 操作流程**

找到 `confirm_environment` 操作的流程描述（约第 79-89 行），将：
```
1. 如果传入了 trace_data，尝试从 `resourceAttributes.langfuse.environment` 提取环境
2. 如果有环境信息，尝试调用 `opser` 查询该环境部署的项目、分支信息
3. 如果 opser 不可用或无法推断，使用 AskUserQuestion 向用户确认以下信息：
```
替换为：
```
1. 从 trace_data 或 SLS 数据提取环境标识（`resourceAttributes.langfuse.environment`）
   - 无法提取 → AskUserQuestion 确认环境
2. 检查 opser skill 可用性
   - 不可用 → AskUserQuestion：
     - 选项 A："安装 opser skill"（引导：`cp -r skills/opser ~/.claude/skills/opser`）
     - 选项 B："手动输入仓库和分支"
3. 调用 `opser git-info --project <name> --env <env>` 查询：
   - git 仓库地址
   - 当前部署的分支
4. opser 查询失败 → AskUserQuestion（重试 / 手动输入仓库和分支）
5. 更新 context.json 的 projects 和 environment
```

- [ ] **Step 3: 更新依赖描述**

找到第 362 行：
```
- 协作 skill：opser（部署信息查询，可选）
```
替换为：
```
- 协作 skill：opser（部署信息查询，**必须** — 确认 git 仓库地址和分支）
```

- [ ] **Step 4: 验证文件一致性**

Read 文件确认三处改动都已生效，无残留的"可选"描述。

---

### Task 2: 更新编排器 SKILL.md

**Files:**
- Modify: `C:/Users/admin/.claude/skills/bug-killer/SKILL.md`

- [ ] **Step 1: 重写步骤 ④ 环境确认**

找到步骤 ④ 的内容（约第 93-108 行），将整个环境推断逻辑替换为：

```markdown
### 步骤 ④：环境确认

调用 `bug-killer/context-manager` 的 `confirm_environment` 操作：

**④-a 环境推断**（从日志数据）：
1. 从 Langfuse trace metadata `resourceAttributes.langfuse.environment` 提取
2. 从 SLS 日志提取环境标识
3. 以上均无 → AskUserQuestion 确认环境

**④-b 仓库+分支确认**（opser 必须）：
1. 检查 opser skill 可用性
2. 可用 → 调用 `opser git-info --project <name> --env <env>` 获取仓库地址和分支
3. opser 查询成功 → 更新 context.json 的 projects 列表
4. opser 不可用或查询失败 → AskUserQuestion：
   - 选项 A："安装 opser skill"（引导用户安装）
   - 选项 B："手动输入仓库和分支"
5. 调用 `context-manager.update_status("env")`
```

- [ ] **Step 2: 更新依赖列表**

找到依赖部分（约第 215 行）：
```
- 数据源 skill：langfuser、slser、opser（由 bug-analyzer 间接使用）
```
替换为：
```
- 数据源 skill：langfuser、slser、opser（**必须** — opser 确认 git 仓库和分支）
```

- [ ] **Step 3: 更新经验教训中的 opser 描述**

找到第 180 行：
```
4. **opser 依赖**：确保 opser skill 已全局安装（`cp -r skills/opser ~/.claude/skills/opser`），否则环境确认步骤会中断
```
替换为：
```
4. **opser 依赖（必须）**：opser 是步骤 ④ 仓库确认的核心手段，不可跳过。确保 opser skill 已全局安装（`cp -r skills/opser ~/.claude/skills/opser`），不可用时需引导用户安装或手动输入仓库和分支
```

- [ ] **Step 4: 验证文件一致性**

Read 文件确认所有改动生效，无残留的旧描述。

---

### Task 3: 更新 bug-analyzer SKILL.md

**Files:**
- Modify: `C:/Users/admin/.claude/skills/bug-killer/bug-analyzer/SKILL.md`

- [ ] **Step 1: 更新智能调度表**

找到智能调度规则表（约第 139-145 行），确保所有场景均启用 opser。将 "这个 API 返回 500" 行从：
```
| "这个 API 返回 500，堆栈如下" | gitlaber/repos (+ opser 如提到环境) | slser, langfuser |
```
替换为：
```
| "这个 API 返回 500，堆栈如下" | opser + gitlaber/repos | slser, langfuser |
```

- [ ] **Step 2: 更新依赖描述**

找到第 204 行：
```
- 数据源 skill：slser、langfuser、opser（由编排器调度，bug-analyzer 不直接调用）
```
替换为：
```
- 数据源 skill：slser、langfuser、opser（**必须** — opser 由编排器在步骤 ④ 调用确认仓库和分支）
```

- [ ] **Step 3: 验证文件一致性**

Read 文件确认改动生效。

---

### Task 4: 提交

- [ ] **Step 1: 提交全局 skills 中的 3 个文件**

注意：bug-killer 存在于全局 `C:/Users/admin/.claude/skills/bug-killer/`，不在项目 `skills/` 目录中。这 3 个文件不在 git 管理范围内，无需 git commit。

确认 3 个文件均已更新：
```bash
grep -n "必须" C:/Users/admin/.claude/skills/bug-killer/SKILL.md | head -5
grep -n "必须" C:/Users/admin/.claude/skills/bug-killer/context-manager/SKILL.md | head -5
grep -n "必须" C:/Users/admin/.claude/skills/bug-killer/bug-analyzer/SKILL.md | head -5
```

Expected: 每个文件至少有一行包含"必须"且关联 opser。

- [ ] **Step 2: 同步到项目 docs**

设计文档已在 Task 0 中提交。如需同步更新项目 `skills/` 中的副本（如果存在），另行处理。
