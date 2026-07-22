# maycur-ai-log-analyzer 设计 Spec

> 2026-07-22 · bug-killer 重构 P0 第二个 skill

---

## Context

bug-killer 重构（roadmap: `2026-07-21-bug-killer-refactor-roadmap.md`）把旧 bug-analyzer 拆成 4 个 analyzer。log-analyzer 是**链路第二环**——消费 bug-clue-analyzer 的 `clue/clue.md`，按线索查 SLS 日志 + Langfuse trace，产出 `logs/*.json` 供下游 code-analyzer/root-cause-analyzer 消费。

旧 bug-analyzer 阶段2（日志采集）有 A/B/C/D 多路径，复杂且易出错。新 skill **单一路径**——按 clue.md 的关键字/traceId 组织查询，简化决策。

复用已升级的 `langfuser/scripts/langfuse_query.py`（4 子命令）和 `slser/scripts/sls_query.py`（errors/query 子命令），不重写查询逻辑。

---

## Claude vs 脚本分工

| 角色 | 职责 |
|------|------|
| **Claude**（SKILL.md 流程） | 读 clue.md 提取查询条件；调度 langfuser/slser skill 执行查询（结果存临时文件）；调 collect_logs.py 组装物料 |
| **脚本 `collect_logs.py`** | 读 clue.md + 查询结果文件 → 组装 `logs/*.json`（query_conditions + discovered_trace_ids + raw_data） |

collect_logs.py **不调任何外部 API**——只做组装 + 正则提取 traceId。职责单一，可独立测试。

---

## 物料 JSON Schema（两份物料统一结构）

`logs/langfuse-trace.json` 和 `logs/sls-logs.json` 都用这个结构：

```json
{
  "query_conditions": {
    "trace_id": "上游传入的 traceId（空串表示无）",
    "ent_code": "EC001",
    "bill_no": "BX20260721001",
    "env": "prod",
    "keywords": ["NullPointerException", "Cannot invoke method"],
    "time_window": { "from": "2026-07-19T14:30:00", "to": "2026-07-20T14:30:00" }
  },
  "discovered_trace_ids": ["从日志/trace 中正则提取的 traceId 去重列表"],
  "row_count": 42,
  "raw_data": [ ... 原始查询结果数组 ... ]
}
```

**字段说明**：
- `query_conditions`：本次查询用了什么条件（从 clue.md 提取 + 查询时补充的 project/logstore）
- `discovered_trace_ids`：从 raw_data 正则提取的 traceId（`[a-f0-9]{16,32}` 格式），去重
- `row_count`：raw_data 的条数
- `raw_data`：langfuse_query.py / sls_query.py 的原始 JSON 输出

**为什么包含 query_conditions**：下游 code-analyzer/root-cause-analyzer 需要知道"这些日志是用什么条件查出来的"，避免脱离上下文误判。

**为什么包含 discovered_trace_ids**：无 traceId 查询路径中，从 SLS 日志提取的 traceId 可能用于关联 langfuse 数据；下游也可用此列表做跨系统关联。

---

## collect_logs.py 接口

**位置**：`skills/maycur-ai-analyzer/log-analyzer/scripts/collect_logs.py`

**调用方式**：

```bash
python <skill-dir>/scripts/collect_logs.py \
  --clue <bug_dir>/clue/clue.md \
  --langfuse-result <tmp>/langfuse_raw.json \
  --sls-result <tmp>/sls_raw.json \
  --output-dir <bug_dir>/logs
```

（`--langfuse-result` 和 `--sls-result` 都可选——某一路径无数据时传空文件或省略）

**处理流程**：
1. 解析 clue.md → 提取 query_conditions（entCode/单据号/环境/异常代码/异常提示/traceId/时间窗）
2. 读 langfuse_result + sls_result JSON（若文件不存在或为空 → raw_data=[], row_count=0）
3. 从 sls_result.raw_data 的日志 content 字段正则提取 traceId（`[a-f0-9]{16,32}`）→ discovered_trace_ids（去重）
4. 写 `{output_dir}/langfuse-trace.json` + `{output_dir}/sls-logs.json`

**输出**：两份物料 JSON，stdout 打印摘要（`✅ logs/langfuse-trace.json (N rows, M traceIds) / logs/sls-logs.json (...)`）

---

## 查询单一路径

### 路径 A：有 traceId（clue.md 提供）

```
① Claude 调 langfuser（直调脚本，不走 skill 包装）:
   python langfuse_query.py trace --id <traceId>
   → 结果存 <tmp>/langfuse_raw.json

② Claude 调 slser（或直调 sls_query.py）:
   python sls_query.py query --project <P> --logstore <L> \
     --query "traceId:<traceId>" --range <from>/<to>
   → 结果存 <tmp>/sls_raw.json

③ Claude 调 collect_logs.py 组装两份物料
```

### 路径 B：无 traceId

```
① Claude 调 slser 按 entCode+单据号+异常关键字+时间窗查:
   python sls_query.py query --project <P> --logstore <L> \
     --query "<entCode> and <单据号> and <异常关键字>" \
     --range <from>/<to>
   → 结果存 <tmp>/sls_raw.json

② collect_logs.py 从 SLS 结果提取 discovered_trace_ids

③ 若 discovered_trace_ids 非空:
   → Claude 取第一个 traceId 调 langfuser
   → langfuse 物料有数据
   若为空:
   → langfuse 物料 row_count=0（无 LLM 调用链）

④ Claude 调 collect_logs.py 组装两份物料
```

**SLS project/logstore 来源**：Claude 读 clue.md 的 `环境` 字段 → 调 slser skill 列项目/logstore（动态发现，不预设映射）→ AskUserQuestion 让用户选（若 clue.md 没环境字段）。

---

## clue.md 解析（collect_logs.py）

collect_logs.py 解析 clue.md 的 `## 关键字段` + `## 时间窗` 节提取 query_conditions。

依赖 bug-clue-analyzer 的 clue.md schema（字段固定）：
- `## 关键字段` 节：`- entCode: ...` / `- 单据号: ...` / `- 环境: ...` / `- 异常代码: ...` / `- 异常提示: ...` / `- traceId: ...`
- `## 时间窗` 节：`- from: ...  to: ...`

解析用简单的正则/行匹配（不引入 markdown 解析依赖）。字段缺失时填空串/空数组。

---

## 独立模式

log-analyzer 支持独立模式（bug-clue 除外，其余 skill 都支持）：

| 模式 | 触发 | 输入来源 |
|------|------|---------|
| **编排模式** | bug-killer 调度 | 读 `bugs/bug-{id}/clue/clue.md` |
| **独立模式** | 用户单独调用 | 用户直接给 traceId 或 entCode+环境+时间窗 |

**探测约定**：启动时检查 `{bug_dir}/clue/clue.md` 是否存在：
- 存在 → 编排模式，读 clue.md
- 不存在 → 独立模式，AskUserQuestion 收集查询参数（traceId？entCode？环境？时间窗？异常关键字？），跳过 collect_logs.py 的 clue.md 解析（直接用用户给的参数当 query_conditions）

独立模式时 collect_logs.py 接收 `--conditions <json>` 替代 `--clue <path>`：

```bash
python collect_logs.py \
  --conditions '{"trace_id":"abc","ent_code":"EC1","env":"prod",...}' \
  --langfuse-result <tmp>/lf.json \
  --sls-result <tmp>/sls.json \
  --output-dir ./logs
```

---

## SKILL.md 流程（Claude 执行）

1. 接收 bug-killer 编排器传入 `{bug_dir}` 或独立模式用户输入
2. 探测 `{bug_dir}/clue/clue.md`：
   - 存在 → 编排模式
   - 不存在 → 独立模式（AskUserQuestion 收集参数）
3. 从 clue.md（或用户输入）提取 query_conditions
4. 判断路径：
   - traceId 非空 → 路径 A
   - traceId 为空 → 路径 B
5. 执行查询（调度 langfuser + slser，结果存临时文件）
6. 调 collect_logs.py 组装物料
7. 物料生成完毕，流程结束

**触发词**：日志分析、查 trace、查 SLS、log-analyzer。

---

## 依赖

- **slser**（sls_query.py）：SLS 日志查询（errors/query 子命令）
- **langfuser**（langfuse_query.py）：Langfuse trace 查询（trace/traces/errors/session 子命令）
- **collect_logs.py**（自带脚本）：clue.md 解析 + traceId 提取 + 物料组装
- 无 analyzer 内部依赖（消费上游 clue.md，不依赖其他 analyzer）

---

## 边界（不做）

- 不做 clue 信息收集（bug-clue-analyzer 职责）
- 不做代码分析（code-analyzer 职责）
- 不做根因综合（root-cause-analyzer 职责）
- 不做 A/B/C/D 多路径（单一路径）
- collect_logs.py 不调外部 API（Claude 调度查询）

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：物料 schema、collect_logs 职责、查询路径、独立模式互相吻合
- [x] scope：单个 skill，一个脚本（collect_logs.py），复用 langfuser/slser
- [x] 无歧义：物料 schema 字段、collect_logs 接口、查询路径判断条件均已明确
- [x] 物料包含 query_conditions + discovered_trace_ids（用户要求）
- [x] collect_logs.py 不调 API（职责单一，可独立测试）
