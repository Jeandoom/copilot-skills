# maycur-ai-code-manager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 code-manager skill——纯文档型 SKILL.md，描述 git 操作流程（opser+gitlaber fetch → 切 bugfix 分支 → commit/push/MR），所有写操作经用户确认。

**Architecture:** 复用 code-analyzer 的 repos/ → 切 bugfix 分支（origin/master 起点）→ 移交 code-dever → 回流后 commit/push/MR（全部 AskUserQuestion）。

**Tech Stack:** 纯 Markdown（SKILL.md），复用 opser/gitlaber，无 Python 脚本。

## Global Constraints

- 无 Python 脚本：编排 git 操作是 Claude 调度强项
- 双重分支模型：opser 部署分支用于读懂生产代码；bugfix 起点 origin/master
- 分支命名：`bugfix-{tbId?-2-5-单词-slug}`（tbId 可选，从 clue.md 读）
- 硬约束：commit/push/MR/merge **全部** AskUserQuestion 确认（拒绝即暂停）
- 复用 code-analyzer 的 repos/（不重复拉代码）
- 阶段 ② 完成后移交 code-dever（明确暂停点）

---

### Task 1: 写 SKILL.md

**Files:**
- Create: `skills/maycur-ai-coder/code-manager/SKILL.md`

**内容（按 spec 落地）：**
- frontmatter（name: maycur-ai-code-manager，触发词）
- Claude vs 脚本分工（无脚本，无 context-manager）
- 双重分支模型（部署分支 vs bugfix 分支）
- bugfix 命名规范（`bugfix-{tbId?-2-5-单词-slug}`）
- 6 阶段流程（含每阶段确认点）
- 用户确认清单（commit/push/MR/merge）
- 独立模式探测（检查 `root-cause/root-cause.md`）
- 边界
- 依赖

---

## 验证清单

```bash
# 1. 文档自检：SKILL.md 覆盖 spec 全部要点
# 2. 流程可走通（手工 dry-run）：
#    - opser git-info 能拿部署分支
#    - gitlaber fetch 能拉代码（复用 code-analyzer repos/）
#    - git checkout -b bugfix-xxx origin/master 能切分支
#    - commit/push/MR 各阶段 AskUserQuestion 能暂停
# 3. 与 code-analyzer 衔接（复用 repos/，不重复拉）
# 4. 与 code-dever 协作（阶段 ② 后移交）
```

## 自审

- [x] spec 覆盖：双重分支模型 ✓ / 命名规范（含 tbId?）✓ / 6 阶段流程 ✓ / 确认点 ✓ / 独立模式 ✓
- [x] 无占位符
- [x] 与 spec 一致
- [x] 无脚本设计（纯文档 skill）
