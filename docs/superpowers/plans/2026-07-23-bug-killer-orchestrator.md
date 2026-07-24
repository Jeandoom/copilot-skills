# bug-killer 编排器重写 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重写 bug-killer 为薄编排器——建目录 + 按序调度 4 analyzer + 汇总报告。删除 context.json 状态机。

**Architecture:** 用户触发 → 生成 bug_id → 建目录骨架 → 按序调 4 analyzer（每步检查物料文件存在） → 失败时 AskUserQuestion（重试/跳过/中止） → 汇总 `reports/01-问题分析报告.md`。

**Tech Stack:** 纯 Markdown（SKILL.md），无 Python 脚本。

## Global Constraints

- 无 Python 脚本：编排是 Claude 调度强项
- 无 context.json：彻底删除状态机，每个 analyzer 自管物料
- 完成判断：只检查物料文件存在（不解析内容）
- 错误处理：暂停 + AskUserQuestion（重试/跳过/中止），不崩溃
- 报告 schema：线索信息（开头） + 摘要 + 时间线 + 详细结论（引用） + 原始物料
- bug_id 格式：`bug-{yyyyMMdd}-{slug}`
- 目录骨架：`bugs/{bug_id}/{clue,logs,code,root-cause,reports}/`

---

### Task 1: 重写 `skills/bug-killer/SKILL.md`（覆盖）

**Files:**
- Modify: `skills/bug-killer/SKILL.md`（覆盖原厚编排器）

**内容（按 spec 落地）：**
- frontmatter（name: bug-killer，触发词不变）
- Claude vs 脚本分工（无脚本，无 context-manager）
- 编排流程（建目录 → 按序调度 4 analyzer → 汇总）
- 目录骨架（bug_id 命名 + 完整结构）
- 物料交接（无状态机，检查文件存在）
- 错误处理（暂停 + AskUserQuestion 三选项）
- 最终报告 schema（含线索信息开头）
- 用户触点（AskUserQuestion 时机）
- 依赖（4 analyzer）
- 边界

---

### Task 2（可选，需用户确认）: 清理旧组件

**Files:**
- Delete: `skills/bug-killer/bug-analyzer/`（拆成 maycur-ai-analyzer 4 skill）
- Delete: `skills/bug-killer/bug-fix/`（拆成 code-manager + code-dever，P1）
- Delete: `skills/bug-killer/context-manager/`（去中心化）

**注意**：删除前用户显式确认；若用户想保留作参考则跳过此 task。

---

## 验证清单

```bash
# 1. 文档自检：新 SKILL.md 覆盖 spec 全部要点
# 2. 流程可走通（手工 dry-run）：
#    - 用户给 TB ID 或现象描述
#    - 按新 SKILL.md 调度 4 analyzer（用 Skill 工具）
#    - 检查 reports/01-问题分析报告.md 结构（含线索信息开头）
# 3. 与 4 个 analyzer 物料 schema 衔接一致
```

## 自审

- [x] spec 覆盖：建目录 ✓ / 按序调度 ✓ / 完成判断 ✓ / 错误处理 ✓ / 报告 schema ✓
- [x] 无占位符
- [x] 与 spec 一致
- [x] 旧组件清理单独列 Task（需用户确认，不自动删）
