# bug-killer 编排器重写设计 Spec

> 2026-07-23 · bug-killer 重构 P0 收尾（编排器）

---

## Context

bug-killer 重构（roadmap: `2026-07-21-bug-killer-refactor-roadmap.md`）把旧 bug-analyzer 拆成 4 个 analyzer（P0 已全部落地：bug-clue / log / code / root-cause）。bug-killer 编排器是**链路总调度**——建目录 + 按序调度 4 analyzer + 汇总最终报告。

旧 bug-killer 是厚编排器：维护 context.json 状态机 + 7 个 context-manager 接口 + 8 步手工调度流程，与 context-manager 强耦合。新 bug-killer 是**薄编排器**——不维护状态机，每个 analyzer 自管物料，编排器只检查"物料文件存在"判断完成。

---

## Claude vs 脚本分工

| 角色 | 职责 |
|------|------|
| **Claude**（SKILL.md 流程） | 建 bug 目录 → 按序调度 4 analyzer（用 Skill 工具） → 检查物料完成 → 失败时 AskUserQuestion → 汇总最终报告 |
| **无 Python 脚本** | 编排是 Claude 调度强项，不写脚本 |
| **无 context-manager** | 状态机彻底删除，每个 analyzer 自管物料 |

---

## 编排流程

### ① 单入口，按序调度

```
用户: "bug-killer 查 TB xxx" / "查这个 bug" / "排查 xxx"
bug-killer:
  1. 建 bugs/bug-{yyyyMMdd}-{slug}/ 目录骨架
  2. 按序调度（每步检查产物文件存在再进下一步）：
     bug-clue-analyzer → log-analyzer → code-analyzer → root-cause-analyzer
  3. 全部完成后汇总 reports/01-问题分析报告.md
```

### ② 目录骨架一次性建好

```
bugs/bug-{yyyyMMdd}-{slug}/
├── clue/         ← bug-clue-analyzer 产出
├── logs/         ← log-analyzer 产出
├── code/         ← code-analyzer 产出
├── root-cause/   ← root-cause-analyzer 产出
├── reports/      ← bug-killer 汇总产出
└── repos/        ← code-analyzer 拉代码时建（按需）
```

**bug_id 命名**：`bug-{yyyyMMdd}-{slug}`
- slug 来源：TB 标题前几个字 / 用户描述关键词
- 示例：`bug-20260723-login-npe`

### ③ 物料交接（无状态机）

- **不维护 context.json**（彻底删除）
- 每个 analyzer 读上游物料 / 写自己物料（去中心化）
- bug-killer 只用"物料文件存在"判断完成（不解析内容）：
  - clue 完成 → `clue/clue.md` 存在
  - logs 完成 → `logs/sls-logs.json` + `logs/langfuse-trace.json` 存在
  - code 完成 → `code/code-analysis.md` 存在
  - root-cause 完成 → `root-cause/root-cause.md` 存在

---

## 错误处理：暂停不崩溃

任一 analyzer 失败 → 暂停 + AskUserQuestion 提供选项：

| 选项 | 行为 |
|------|------|
| **重试当前 analyzer** | 重新调度当前 skill |
| **跳过** | 标注缺失物料，下游 analyzer 用独立模式补齐（用户手动输入） |
| **中止** | 停止整条链路，保留已生成物料 |

用户决策后继续。跳过时下游 analyzer 在独立模式下运行，仍可产出（但可能证据不足）。

---

## 最终汇总报告 `reports/01-问题分析报告.md`

```markdown
# Bug 分析报告：bug-{id}

## 线索信息
- **bug_id**: bug-20260723-login-npe
- **来源**: TB / 对话 / 用户描述
- **创建时间**: 2026-07-23T10:00:00
- **现象**: 用户登录报错 NullPointerException
- **entCode**: EC001
- **单据号**: BX20260723001
- **环境**: prod
- **异常关键字**: NullPointerException, Cannot invoke method
- **traceId**: abc123def456abcd
- **时间窗**: 2026-07-21T10:00:00 ~ 2026-07-23T10:00:00

## 摘要
（从 root-cause.md 的"结论摘要"引用：根因 + 置信度 + 影响范围）

## 时间线
- bug-clue: ✅ 完成（→ clue/clue.md）
- log-analyzer: ✅ 完成（→ logs/*.json，N 条日志，M 个 traceId）
- code-analyzer: ✅ 完成（→ code/code-analysis.md，K 个定位点）
- root-cause-analyzer: ✅ 完成（→ root-cause.md，置信度：高）

## 详细结论
### 根因链
（引用 root-cause.md 的根因链）

### 证据矩阵
（引用 root-cause.md 的证据矩阵）

### 解决方案
（引用 root-cause.md 的分级解决方案）

## 原始物料
- [clue/clue.md](../clue/clue.md)
- [logs/langfuse-trace.json](../logs/langfuse-trace.json)
- [logs/sls-logs.json](../logs/sls-logs.json)
- [code/code-analysis.md](../code/code-analysis.md)
- [root-cause/root-cause.md](../root-cause/root-cause.md)
```

**字段说明**：
- **线索信息**（报告开头）：bug 现场基本信息，读者快速确认"这是不是我要找的 bug"
- **摘要**：从 root-cause.md 引用结论，避免重新推理
- **时间线**：4 个 analyzer 的完成状态 + 物料链接
- **详细结论**：引用 root-cause.md 的根因链/证据矩阵/解决方案（不复制全文，用引用块）
- **原始物料**：所有物料的相对路径链接（可追溯）

---

## 用户触点（AskUserQuestion 时机）

| 阶段 | 触点 |
|------|------|
| bug-clue 独立模式 | 收集现象描述 / TB ID |
| log-analyzer | SLS project/logstore 选择（基于环境） |
| code-analyzer | 项目名/环境（若 clue 没给全） |
| 任一 analyzer 失败 | 重试/跳过/中止决策 |

bug-killer 编排器**不替 analyzer 做决策**——只在 skill 需要用户输入时透传 AskUserQuestion。

---

## SKILL.md 流程（Claude 执行）

1. 接收用户触发（TB ID / 现象描述 / bug 关键词）
2. 生成 bug_id：`bug-{yyyyMMdd}-{slug}`
3. 创建目录骨架：`bugs/{bug_id}/{clue,logs,code,root-cause,reports}/`
4. **按序调度**（每步调 Skill 工具）：
   1. `maycur-ai-bug-clue-analyzer` → 检查 `clue/clue.md`
   2. `maycur-ai-log-analyzer` → 检查 `logs/*.json`
   3. `maycur-ai-code-analyzer` → 检查 `code/code-analysis.md`
   4. `maycur-ai-root-cause-analyzer` → 检查 `root-cause/root-cause.md`
5. 任一步失败 → AskUserQuestion（重试/跳过/中止）
6. 全部完成 → 读各物料 → 汇总 `reports/01-问题分析报告.md`
7. 流程结束，告知用户报告路径

**触发词**：bug、报错、异常、traceId、排查、根因分析、bug-killer。

---

## 同步清理

旧组件本次重写一并删除（roadmap 规划）：

| 删除 | 原职责 | 新归属 |
|------|--------|--------|
| `skills/bug-killer/bug-analyzer/` | 单 skill 5 阶段分析 | 拆成 4 个 maycur-ai-analyzer |
| `skills/bug-killer/bug-fix/` | 方案+分支+Edit+commit+push | 拆成 code-manager + code-dever（P1） |
| `skills/bug-killer/context-manager/` | context.json 状态机 | 去中心化（每个 analyzer 自管） |

重写后 `skills/bug-killer/SKILL.md` 为薄编排器（本文档落地）。

---

## 边界（不做）

- 不做业务分析（4 analyzer 职责）
- 不维护状态机（去中心化）
- 不做代码修复（code-dever 职责，P1）
- 不做 git 提交/MR（code-manager 职责，P1）
- 不替 analyzer 做决策（只透传 AskUserQuestion）
- 不写 Python 脚本（纯 Claude 编排）

---

## 依赖

- **bug-clue-analyzer**：阶段 1（信息收集 + 线索提取）
- **log-analyzer**：阶段 2（日志/trace 查询）
- **code-analyzer**：阶段 3（代码定位 + 数据流）
- **root-cause-analyzer**：阶段 4（综合根因 + 方案）
- 无外部 skill 依赖（编排内部 4 analyzer）

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：目录骨架 ↔ 物料交接 ↔ 完成判断 ↔ 汇总报告 互相吻合
- [x] scope：薄编排器单文件，无脚本，无状态机
- [x] 无歧义：调度顺序、完成判断、错误处理、用户触点均已明确
- [x] 报告含线索信息开头（用户要求：记录现场便于确认匹配）
- [x] 与 4 个 analyzer 物料 schema 衔接（引用而非重写）
- [x] 旧组件清理清单明确（roadmap 一致）
