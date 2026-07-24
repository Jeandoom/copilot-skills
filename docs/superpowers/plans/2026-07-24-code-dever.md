# maycur-ai-code-dever Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 code-dever skill——纯文档型 SKILL.md，描述半自动 Edit 流程（置信度门槛 → 方案选择 → 用户确认 Edit → Read 验证 → 写 02-修复报告）。

**Architecture:** code-manager 阶段 ② 完成（bugfix 分支就绪）→ code-dever 读 root-cause.md 拿方案 → 用户选 → 半自动 Edit（每步确认 + Read 验证）→ 写 02-修复报告 → 回流 code-manager 阶段 ③ commit。

**Tech Stack:** 纯 Markdown（SKILL.md），无 Python 脚本。

## Global Constraints

- 无 Python 脚本：代码 Edit 是 Claude 强项
- 置信度门槛：root-cause.md = 低 → 拒绝执行
- 硬约束：每个 Edit AskUserQuestion 确认 + Read 验证；同模式可批量
- Edit 失败回滚该次改动 + 询问用户
- 物料 schema：修复概要 / 变更清单 / 验证记录 / MR 描述（自动生成）
- 独立模式探测：检查 `{bug_dir}/code/code-analysis.md` + 当前工作区分支

---

### Task 1: 写 SKILL.md

**Files:**
- Create: `skills/maycur-ai-coder/code-dever/SKILL.md`

**内容（按 spec 落地）：**
- frontmatter（name: maycur-ai-code-dever，触发词）
- Claude vs 脚本分工（无脚本）
- 输入源（root-cause.md 为核心 + code-analysis.md 定位 + repos/ 工作区）
- 半自动 Edit 安全闸（置信度门槛 + 每步确认 + 同模式批量 + Read 验证）
- 方案选择流程（用户决策应用哪些方案）
- 独立模式探测
- 物料 schema（02-修复报告.md）
- 与 code-manager 协作（移交点 + 回流点）
- 边界
- 依赖

---

## 验证清单

```bash
# 1. 文档自检：SKILL.md 覆盖 spec 全部要点
# 2. 流程可走通（手工 dry-run）：
#    - code-manager 切好 bugfix 分支
#    - 读 root-cause.md 拿方案 + 置信度
#    - 置信度=低 → 拒绝（验证门槛）
#    - 置信度=高 → AskUserQuestion 选方案 → Edit → Read 验证 → 写 02-修复报告
# 3. 与 code-manager 协作衔接（阶段 ② 移交 → 阶段 ③ 回流）
```

## 自审

- [x] spec 覆盖：置信度门槛 ✓ / 方案选择 ✓ / Edit 安全闸 ✓ / 物料 schema ✓ / 独立模式 ✓
- [x] 无占位符
- [x] 与 spec 一致
- [x] 无脚本设计（纯文档 skill）
