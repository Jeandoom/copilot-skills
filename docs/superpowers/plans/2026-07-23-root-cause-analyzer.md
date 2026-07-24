# maycur-ai-root-cause-analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 root-cause-analyzer skill——纯文档型 SKILL.md，描述证据矩阵 + 根因链 + 分级解决方案的综合推理流程。无 Python 脚本、无单测。

**Architecture:** Claude 读 clue.md + logs/*.json + code-analysis.md → 对每个疑似根因点交叉验证（✅/⚠️/❌）→ 构建根因链 → 给分级方案 → 产出 root-cause/root-cause.md。

**Tech Stack:** 纯 Markdown（SKILL.md），无外部依赖。

## Global Constraints

- 无 Python 脚本：综合推理、证据交叉验证都是 Claude 强项
- 不重新查日志/代码：只用上游物料（clue/logs/code-analysis）
- 三态标准：✅ 确认（双重证据）/ ⚠️ 待证（单一证据）/ ❌ 排除（证据反驳）
- 根因链：触发→传播→爆发，每环节标证据来源
- 物料 schema：结论摘要 / 根因链 / 证据矩阵 / 解决方案（分级）/ 缺失信息 / 复盘建议（可选）
- 独立模式探测：检查 `{bug_dir}/code/code-analysis.md`

---

### Task 1: 写 SKILL.md

**Files:**
- Create: `skills/maycur-ai-analyzer/root-cause-analyzer/SKILL.md`

**内容（按 spec 落地）：**
- frontmatter（name: maycur-ai-root-cause-analyzer，触发词）
- Claude vs 脚本分工（无脚本）
- 输入源（clue/logs/code-analysis/用户输入）
- 核心推理流程（证据矩阵 + 根因链 + 分级方案）
- 三态标准（✅/⚠️/❌）
- 编排模式 + 独立模式
- 物料 schema（root-cause.md）
- 依赖（上游 analyzer）
- 边界

---

## 验证清单

```bash
# 1. 文档自检：SKILL.md 覆盖 spec 全部要点
# 2. 流程可走通（手工 dry-run）：
#    - 造 clue.md + logs/*.json + code-analysis.md 三份物料
#    - 按 SKILL.md 流程推理 → 检查 root-cause.md 结构完整性
# 3. 与 bug-clue / log-analyzer / code-analyzer 物料风格一致
```

## 自审

- [x] spec 覆盖：证据矩阵 ✓ / 根因链 ✓ / 分级方案 ✓ / 独立模式 ✓
- [x] 无占位符
- [x] 与 spec 一致
- [x] 无脚本设计（纯文档 skill）
