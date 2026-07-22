# maycur-ai-log-analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 log-analyzer skill——`collect_logs.py` 脚本（clue.md 解析 + traceId 提取 + 物料组装）+ SKILL.md 流程（调度 langfuser/slser 查询）。

**Architecture:** Claude 读 clue.md（或用户输入）→ 调度 langfuser/slser 执行查询（结果存临时文件）→ 调 `collect_logs.py` 组装两份物料 JSON 到 `logs/`。脚本不调 API，只做组装 + 正则提取。

**Tech Stack:** Python 3.8+ stdlib（argparse/json/re/pathlib），无第三方依赖。

## Global Constraints

- 物料统一 schema：`{ query_conditions, discovered_trace_ids, row_count, raw_data }`
- `query_conditions` 字段：trace_id / ent_code / bill_no / env / keywords(list) / time_window{from,to}
- clue.md 解析依赖 bug-clue-analyzer 的固定 schema（`## 关键字段` + `## 时间窗` 节）
- traceId 正则：`[a-f0-9]{16,32}`（宽松匹配，下游验证），从 SLS raw_data 的所有字段值中提取
- `--clue <path>` 和 `--conditions <json>` 二选一（编排模式 vs 独立模式）
- `--langfuse-result` / `--sls-result` 可选（某路径无数据时省略或传空文件）
- 输出：`{output_dir}/langfuse-trace.json` + `{output_dir}/sls-logs.json`
- Windows GBK：`main()` 首行 `sys.stdout.reconfigure(encoding="utf-8")`
- langfuse 物料的 `discovered_trace_ids` 通常为空（langfuse 数据本身是按 traceId 查的，不再提取）；sls 物料的 `discovered_trace_ids` 从日志内容提取

---

### Task 1: parse_clue_md + extract_trace_ids + assemble_artifact 核心工具

**Files:**
- Create: `skills/maycur-ai-analyzer/log-analyzer/scripts/collect_logs.py`
- Test: `tests/test_collect_logs.py`

**Interfaces:**
- `parse_clue_md(path: str) -> dict` —— 解析 clue.md → query_conditions
- `extract_trace_ids(logs: list[dict]) -> list[str]` —— 从 SLS raw_data 提取去重 traceId
- `assemble_artifact(conditions: dict, raw_data: list, extract_ids: bool = False) -> dict` —— 组装单个物料 JSON

**parse_clue_md 关键逻辑:**
- 读文件，按行匹配：
  - `## 关键字段` 节内：`- entCode: ...` / `- 单据号: ...` / `- 环境: ...` / `- 异常代码: ...` / `- 异常提示: ...` / `- traceId: ...`
  - `## 时间窗` 节内：`- from: ...  to: ...`（同行或分两行都支持）
- 字段缺失填空串/空数组
- keywords = [异常代码, 异常提示]（非空项）

**extract_trace_ids 关键逻辑:**
- 遍历 raw_data 的每个 dict，对所有字符串值跑正则 `re.findall(r'\b[a-f0-9]{16,32}\b', value)`
- 去重 + 保序（首次出现顺序）

**assemble_artifact 关键逻辑:**
- 组装 `{ query_conditions, discovered_trace_ids, row_count, raw_data }`
- `extract_ids=True` 时调 extract_trace_ids（sls 物料），False 时返回空列表（langfuse 物料）

**测试要点（TDD）:**
- `parse_clue_md`：造完整 clue.md → 验证所有字段；造缺失字段的 clue.md → 空值兜底
- `extract_trace_ids`：造日志（含 16/32 位 hex）→ 提取 + 去重；无 traceId 的日志 → 空列表
- `assemble_artifact`：验证结构 + row_count + discovered_trace_ids 开关

---

### Task 2: main CLI 串联 + 写物料

**Files:**
- Modify: `skills/maycur-ai-analyzer/log-analyzer/scripts/collect_logs.py`
- Test: `tests/test_collect_logs.py`（追加）

**Interfaces:**
- `main(argv: list[str] | None) -> int`
- 参数：`--clue <path>` | `--conditions <json>`（二选一）、`--langfuse-result <path>`（可选）、`--sls-result <path>`（可选）、`--output-dir <path>`（必填）

**处理流程:**
1. 解析参数；`--clue` 和 `--conditions` 互斥校验（都传或都不传 → 报错）
2. 获取 query_conditions：从 clue.md 解析 或 conditions JSON 反序列化
3. 读 langfuse_result（文件不存在/空 → raw=[]）；读 sls_result（同上）
4. 组装两份物料（langfuse 不提 traceId，sls 提取）
5. 写 `{output_dir}/langfuse-trace.json` + `{output_dir}/sls-logs.json`
6. stdout 打印摘要

**测试要点:**
- 编排模式（--clue）+ 两份结果 → 两份物料生成
- 独立模式（--conditions）+ 只 sls 结果 → 只 sls 物料有数据，langfuse row_count=0
- 结果文件省略 → raw=[] 兜底
- --clue 和 --conditions 同时传 → exit 1

---

### Task 3: SKILL.md 流程文档

**Files:**
- Create: `skills/maycur-ai-analyzer/log-analyzer/SKILL.md`

**内容:**
- frontmatter（name: maycur-ai-log-analyzer，触发词）
- 单一路径说明（路径 A 有 traceId / 路径 B 无 traceId）
- Claude vs 脚本分工
- 执行流程（编排模式 + 独立模式）
- collect_logs.py 调用示例
- 物料产出说明
- 依赖（slser sls_query.py / langfuser langfuse_query.py / collect_logs.py）
- 边界（不做的事）

---

## 验证清单

```bash
# 1. 全部单测
python -m pytest tests/test_collect_logs.py -v   # 全 PASS

# 2. 端到端（编排模式）
# 造 clue.md + 两个临时结果文件 → 调 collect_logs.py → 检查 logs/*.json 结构

# 3. 独立模式
python collect_logs.py --conditions '{...}' --sls-result <sls.json> --output-dir /tmp/logs

# 4. 缺省场景（无 langfuse 结果）
python collect_logs.py --clue <clue.md> --sls-result <sls.json> --output-dir /tmp/logs
# → langfuse-trace.json 的 row_count=0
```

## 自审

- [x] spec 覆盖：clue.md 解析 ✓ / traceId 提取 ✓ / 物料 schema ✓ / 两种模式 ✓ / 单一路径 ✓
- [x] 无占位符：每个函数有完整接口 + 测试要点
- [x] 类型一致：parse_clue_md / extract_trace_ids / assemble_artifact / main 在各 task 一致
- [x] 不调 API：collect_logs.py 只做组装，查询归 Claude + langfuser/slser
- [x] 物料含 query_conditions + discovered_trace_ids（用户要求）
- [x] 与 bug-clue 物料风格一致（JSON 结构化，不产 markdown 摘要）
