---
name: code-review
description: commit 前的独立代码评审门禁：收集当前改动 diff，派发只读 code-reviewer 子代理做结构化评审，按 PASS/BLOCK 结论决定能否提交。当用户说"/review"、"评审一下改动"、"审查 diff"、"检查完再提交"时使用。
---

# /review — 独立评审门禁

原则：**写码者不自审**。评审必须派独立子代理（`subagent_type: code-reviewer`，tools 仅 Read/Grep/Glob）；若当前会话没有该 agent 类型（旧会话未加载），退化为 general-purpose 子代理并把下方"评审纪律"原样写进 prompt。

## 第一步：收集 diff（按场景选一）

| 场景 | 命令 |
|---|---|
| 工作区未提交改动 | `git diff` + `git status --short`（新增未跟踪文件单独 Read 附内容） |
| 已暂存 | `git diff --cached` |
| 最近一次提交 | `git show HEAD` |
| 指定区间/分支 | `git diff <A>..<B>` |

diff 超过 ~1500 行：先用 `git diff --stat` 摘要，按文件分批派发多次评审（或建议拆 worktree/小 PR——大 diff 是 review 质量差的第一原因）。

## 第二步：派发评审

给 code-reviewer 的 prompt 必须包含：

1. **任务目标原文**：当前任务的目标描述；若走过 spec-first，附 SPEC.md 的"目标与验收清单"原文；
2. **diff 全文**（unified 格式）；
3. **仓库根路径**；
4. 若没有 code-reviewer agent 类型，附评审纪律：只读不改；按意图对齐→正确性→测试断言强度→安全→可维护性顺序审；输出 `[P0-P3] 文件:行 — 问题 — 建议` 逐条清单 + 末行 `VERDICT: {"verdict":"PASS|BLOCK",...}`；AI 写的测试要重点审断言强度；新依赖包名提示人工核对 registry。

## 第三步：按结论处置

- **BLOCK**：把 P0/P1 清单原样汇报给用户，**不 commit**；回到实现会话修复后**重新走 /review**（复审只需针对修复 diff）。循环直到 PASS 或用户明示放行（用户放行要在对话里明确说，不得默认）。
- **PASS**：汇报总评与 P2/P3 遗留项；commit 由用户确认或按用户既有习惯执行。commit message 说清"做什么+为什么"，不写"AI 生成"以外的虚词。

## 红线

- 评审子代理的任何修改请求一律由主会话执行，子代理只出报告。
- 主会话不得替评审"解释掉" P0/P1；要降级结论必须引用用户原话。
- 没跑过测试的改动不进入评审（Stop 门禁与 /review 是两道独立的闸）。
