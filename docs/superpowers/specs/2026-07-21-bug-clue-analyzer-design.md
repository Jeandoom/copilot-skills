# maycur-ai-bug-clue-analyzer 设计 Spec

> 2026-07-21 · bug-killer 重构 P0 第一个 skill

---

## Context

bug-killer 重构（roadmap: `2026-07-21-bug-killer-refactor-roadmap.md`）把旧 bug-analyzer 拆成 4 个 analyzer。bug-clue-analyzer 是**链路起点**——从用户输入或 TB 提取缺陷线索，产出 `clue/clue.md`，指引下游 log-analyzer 查日志。

旧 bug-analyzer 阶段1（信息收集）只解析对话输入，无 TB 集成、无必填校验、无时间窗计算。新 skill 强化这三点，并产出结构化线索供下游消费。

**不支持独立使用**——只在 bug-killer 编排下跑，但仍会与用户对话收集信息。

---

## 信息收集：两种方式

| 方式 | 触发 | 流程 |
|------|------|------|
| **TB 方式** | 用户提供 tb id | Claude 调 tb skill `QueryTaskV3` 获取 TB 详情 → 从 TB 内容提取字段 + 推断环境 |
| **对话方式** | 无 tb id | 与用户连续对话提取 + 推断环境 |

**收集优先级**：
1. 若对话或 TB 信息中出现 **traceId** → 立即结束收集，直接进日志分析（不多轮对话）
2. 若有 TB → 重点提取：异常代码/异常提示（便于日志查询）→ 其次 entCode/单据号/环境（唯一性 + 日志定位）
3. 以上都没有 → 向用户索取

---

## Claude vs 脚本分工

tb 是 MCP skill（Claude 调 `QueryTaskV3`），Python 脚本调不了 MCP。分工：

| 角色 | 职责 |
|------|------|
| **Claude**（SKILL.md 流程） | 调 tb skill 查 TB；从 TB/对话**语义提取**字段（异常代码、异常提示、entCode、单据号、环境、traceId、发生时间） |
| **脚本 `collect_clue.py`** | 接收 Claude 提取的字段（JSON）+ TB 原始信息（JSON，可选）→ **必填校验** + **时间窗计算** + 生成 `clue.md`（+ `{tb_id}.md`） |

脚本做确定性逻辑（校验/时间窗/格式化），Claude 做语义提取——解耦。

---

## 字段集

| 字段 | 来源 | 用途 | 必填条件 |
|------|------|------|---------|
| tb_id | 用户提供 | TB 方式标识，产 `{tb_id}.md` | TB 方式时 |
| entCode（企业号）| TB/对话 | 日志范围+关键字查询 | 无 traceId 时必须 |
| 单据号 | TB/对话 | 唯一性日志定位 | 无 traceId 时（与异常信息二选一） |
| 环境 | TB/对话推断 | 日志 logstore 选择 | 无 traceId 时必须 |
| 异常代码 | TB/对话语义提取 | 日志关键字（重点） | 无 traceId 时（与单据号二选一） |
| 异常提示 | TB/对话语义提取 | 日志关键字（重点） | 同上 |
| traceId | TB/对话 | 有则直接跳日志分析 | 有则免其余 |
| 发生时间 | TB 自定义字段/创建时间 | 时间窗计算 | TB 方式时 |
| 时间窗 | 脚本计算 | 日志查询范围 | 脚本产出 |

---

## 必填校验（脚本核心逻辑）

```
若 traceId 存在（非空）        → 校验通过
否则必须同时满足:
  entCode 非空
  AND 环境 非空
  AND (单据号 非空 OR 异常信息(异常代码+异常提示) 非空)
不满足 → 脚本退出码 1，stderr 列出缺失字段，提示 Claude 向用户索取
```

---

## 时间窗计算（脚本）

| 场景 | from | to |
|------|------|-----|
| 有 TB（发生时间 = TB 自定义字段优先，回退创建时间） | `TB发生时间 - 1天` | `TB发生时间` |
| 无 TB | `now - 48h` | `now` |

理由：问题发生后用户当天才创建 TB，查询起点提前 1 天覆盖问题发生时段。

---

## 脚本接口 `collect_clue.py`

**位置**：`skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`

**输入**：Claude 提取的字段，通过 JSON 文件或 stdin 传入：

```json
{
  "bug_id": "bug-20260721-xxx",
  "source": "tb",
  "tb_id": "12345",
  "tb_raw": { ... QueryTaskV3 完整返回 ... },
  "fields": {
    "entCode": "EC001",
    "单据号": "BX20260721001",
    "环境": "prod",
    "异常代码": "NullPointerException",
    "异常提示": "Cannot invoke method on null",
    "traceId": "",
    "发生时间": "2026-07-20T14:30:00"
  },
  "output_dir": "bugs/bug-20260721-xxx/clue"
}
```

（`source`: "tb" 或 "dialogue"；`tb_raw`/`tb_id`/`发生时间` 仅 TB 方式有）

**处理**：
1. 必填校验（上述规则），不通过 → exit 1 + 缺失字段列表
2. 时间窗计算
3. 写 `{output_dir}/clue.md`（按 schema）
4. 若 `source=tb` 且有 `tb_raw` → 写 `{output_dir}/{tb_id}.md`（TB 完整信息 markdown）

**输出**：clue.md（+ {tb_id}.md），stdout 打印校验结果 + 时间窗摘要。

---

## clue.md schema

```markdown
# Bug 线索：{一句话简述}

## 元信息
- bug_id: {bug_id}
- created_at: {ISO}
- 来源: {TB:{tb_id} | 对话}

## 现象
{用户/TB 描述摘要}

## 关键字段
- entCode: {企业号}
- 单据号: {单据号或"无"}
- 环境: {prod/sit/uat}  推断来源: {用户明确/TB字段/堆栈推断}
- 异常代码: {...}
- 异常提示: {...}
- traceId: {有则填，无则"无"}

## 时间窗
- from: {ISO}  to: {ISO}
- 计算依据: {TB发生时间-1天 | 默认48h}

## 日志查询建议
- 路径: 查日志（sls + langfuser）
- 主关键字: {entCode/单据号/异常代码，按查询价值排序}
- 备注: {如"有 traceId，优先按 traceId 查 langfuser+sls"}

## 缺失信息
{需用户补充的，无则"无"}
```

---

## {tb_id}.md（TB 方式额外产出）

由脚本基于 `tb_raw`（QueryTaskV3 返回）生成，TB 完整信息的 markdown 文档：任务标题、描述、自定义字段、备注、状态、创建/更新时间等。供人类查阅 + 留档。

---

## SKILL.md 流程（Claude 执行）

1. 接收 bug-killer 编排器传入的 `{bug_dir, 用户原始输入}`
2. 判断信息来源：
   - 输入含 tb id → TB 方式：调 tb skill `QueryTaskV3` 拿 TB 详情
   - 否则 → 对话方式：AskUserQuestion 收集（是否给 traceId？entCode？单据号？环境？异常？）
3. 语义提取字段（entCode/单据号/环境/异常代码/异常提示/traceId/发生时间）
4. 检查 traceId：若已有 → 跳过进一步收集
5. 组装 JSON 传给 `collect_clue.py`（bug_dir/clue/ 为 output_dir）
6. 脚本校验失败 → 读 stderr 缺失字段 → AskUserQuestion 补 → 重新调脚本
7. 脚本成功 → `clue/clue.md`（+ `{tb_id}.md`）生成，流程结束

**触发词**：由 bug-killer 编排器调度（链路起点），不独立触发。

---

## 依赖

- **tb skill**（TB 方式）：`QueryTaskV3` 获取 TB 详情
- **collect_clue.py**（自带脚本）：校验 + 时间窗 + 产出
- 无 analyzer 内部依赖（链路起点）

---

## 边界（不做）

- 不查日志（log-analyzer 职责）
- 不调 opser 确认 repo/branch（code-manager 职责）
- 不做代码分析（code-analyzer 职责）
- 不独立使用（只在 bug-killer 编排下跑）
- 不做多路径选择（单一路径"查日志"）

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：分工、校验、时间窗、schema 互相吻合
- [x] scope：单个 skill，一个脚本，可独立实现
- [x] 无歧义：必填条件、时间窗来源、{tb_id}.md 由脚本写均已明确
