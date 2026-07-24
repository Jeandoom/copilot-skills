# maycur-ai-code-analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 code-analyzer skill——纯文档型 SKILL.md，描述代码准备流程（opser+gitlaber+codegraph）+ 分析流程（Claude 综合 clue/logs 产出 code-analysis.md）。无 Python 脚本、无单测。

**Architecture:** Claude 读 clue.md + logs/*.json 提取项目线索 → 对每个项目 opser 确认分支 → gitlaber fetch/pull 到 repos/ → codegraph init -i（若可用）→ Claude 用 codegraph（首选）/Read+Grep（fallback）分析 → 产出 code/code-analysis.md。

**Tech Stack:** 纯 Markdown（SKILL.md），依赖现有 opser / gitlaber / codegraph MCP。

## Global Constraints

- 无 Python 脚本：代码语义分析、数据流梳理、疑似根因点定位都是 Claude 强项
- 分支真相源：opser git-info 返回的真实分支（基于 Ops 部署信息）
- 强制本地化：禁止 `gitlaber file` / `gitlaber commits` 在线查询
- 工具优先级：codegraph MCP > Read/Grep
- 物料 schema：涉及项目 / 定位文件 / 数据流 / 疑似根因点（分级）/ 查询记录
- 独立模式探测：检查 `{bug_dir}/clue/clue.md` 和 `{bug_dir}/logs/` 是否存在

---

### Task 1: 写 SKILL.md

**Files:**
- Create: `skills/maycur-ai-analyzer/code-analyzer/SKILL.md`

**内容（按 spec 落地）：**
- frontmatter（name: maycur-ai-code-analyzer，触发词）
- Claude vs 脚本分工（无脚本）
- 代码准备流程（opser → gitlaber fetch → codegraph init）
- 分析优先级（codegraph > Read/Grep）
- 输入源（clue.md / logs / 用户输入）
- 编排模式 + 独立模式
- 物料 schema（code-analysis.md）
- 依赖（opser / gitlaber / codegraph / 上游 analyzer）
- 边界

---

## 验证清单

```bash
# 1. 文档自检：SKILL.md 覆盖 spec 全部要点
# 2. 流程可走通（手工 dry-run）：
#    - opser git-info --project X --env Y 能返回分支
#    - gitlaber fetch <repo> --branch <branch> 能拉代码
#    - codegraph init -i 在 repos/{project}/ 能构建索引
# 3. 与 bug-clue / log-analyzer 物料风格一致
```

## 自审

- [x] spec 覆盖：opser+gitlaber+codegraph 流程 ✓ / 物料 schema ✓ / 独立模式 ✓ / 输入源 ✓
- [x] 无占位符
- [x] 与 spec 一致
- [x] 无脚本设计（纯文档 skill）
