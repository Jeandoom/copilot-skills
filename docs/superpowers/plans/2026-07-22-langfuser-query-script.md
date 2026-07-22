# langfuser 查询脚本 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 langfuser 加 `langfuse_query.py` CLI 脚本，封装 SKILL.md 里的 4 场景查询逻辑（trace/traces/errors/session），省 token + 避免重复踩 SDK 坑。

**Architecture:** 共享 .env 读凭据 → `Langfuse` 客户端 → 4 子命令（trace/traces/errors/session）→ JSON 输出到 stdout。下游 log-analyzer 直调此脚本，不再让 Claude 手敲 Python。

**Tech Stack:** Python 3.8+ stdlib（argparse/json/datetime/pathlib）+ `langfuse` SDK（已有依赖）。

## Global Constraints（SDK 踩坑，必须遵守）

1. 客户端初始化用 `Langfuse(public_key=..., secret_key=..., host=...)`，**不**用 `get_client()`（依赖环境变量不可控）
2. 凭据从共享 .env 读：`LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST`（走 `scripts.credentials.store.get_credential`）
3. `lf.api.trace.get(trace_id=...)` —— 参数名是 `trace_id`，不是 `id`
4. `lf.api.trace.list(from_timestamp=datetime, to_timestamp=datetime)` —— 必须是带时区的 datetime 对象，不能传字符串
5. **翻页用 `page=N`**（整数），不用 `next_page_token`（始终为 None）。`total_pages` 从 `result.meta.total_pages` 读
6. **list 返回的 `trace.observations` 是字符串 ID 列表**，不是对象——要逐条 `trace.get(trace_id=...)` 拿 Observation 对象才能访问 `.status`/`.name` 等属性
7. 环境过滤：`trace.metadata.get('resourceAttributes', {}).get('langfuse.environment', '')`（嵌套路径，不在顶层）
8. ERROR 检测：`getattr(obs, 'status', '') == 'ERROR'`（用 getattr 防 None）
9. Windows GBK：`main()` 首行 `sys.stdout.reconfigure(encoding="utf-8")`
10. `--from`/`--to` 接 **ISO 字符串**（如 `2026-07-20T00:00:00`），脚本内部转 datetime；用户不传 datetime 对象

---

### Task 1: 基础工具 init_client + parse_iso_range + extract_env

**Files:**
- Create: `skills/langfuser/scripts/langfuse_query.py`
- Test: `tests/test_langfuse_query.py`

**Interfaces:**
- `init_client()` → `Langfuse`（从共享 .env 读凭据）
- `parse_iso_range(frm: str, to: str)` → `tuple[datetime, datetime]`（带 UTC 时区）
- `extract_env(trace)` → `str`（从 trace.metadata 嵌套路径取环境）

**关键逻辑:**
- `init_client`：`get_credential("LANGFUSE", "PUBLIC_KEY")` 等 3 个字段，组装 `Langfuse(...)`
- `parse_iso_range`：`datetime.fromisoformat(s)` + `timezone.utc`（若 naive）
- `extract_env`：防御性 `trace.metadata or {} → .get('resourceAttributes', {}) → .get('langfuse.environment', '')`

**测试要点（TDD）:**
- `parse_iso_range` 转换正确 + naive 输入加 UTC
- `extract_env` 从嵌套 dict 取值 + 缺失字段返回空串
- `init_client` mock `get_credential`，验证传给 `Langfuse` 的参数

---

### Task 2: cmd_trace 单 trace 详情（场景 1）

**Files:**
- Modify: `skills/langfuser/scripts/langfuse_query.py`
- Test: `tests/test_langfuse_query.py`（追加）

**Interfaces:**
- `cmd_trace(args)` → 打印 JSON（trace + observations 详情）

**关键逻辑:**
- `lf.api.trace.get(trace_id=args.id)`
- 提取：id / name / session_id / user_id / timestamp / metadata(环境) / observations 列表
- 每个 observation：id / name / type / status / start_time / end_time / level / status_message / usage(tokens)
- 输出 JSON（结构化，不格式化为 markdown——下游脚本消费）

**测试要点:**
- mock `lf.api.trace.get` 返回固定 trace，验证输出 JSON 结构
- observation 为空时正常处理

---

### Task 3: cmd_traces 列 trace 自动翻页

**Files:**
- Modify: `skills/langfuser/scripts/langfuse_query.py`
- Test: `tests/test_langfuse_query.py`（追加）

**Interfaces:**
- `cmd_traces(args)` → 打印 JSON（trace 列表，自动翻页直到取完或达 limit）

**参数:**
- `--from` / `--to`（ISO，必填）
- `--env`（可选，如 SIT/PROD/UAT）
- `--name`（可选，按 trace name 过滤）
- `--tag`（可选）
- `--session`（可选，session_id）
- `--user`（可选，user_id）
- `--limit`（默认 100，总上限）

**关键逻辑:**
- 循环 `page=1,2,...`，每页 `limit=100`
- `total_pages = result.meta.total_pages`（首次请求后更新）
- 每条 trace 用 `extract_env` 过滤环境（跳过不匹配的）
- 累积到 `--limit` 即停
- 输出：`{ "total": N, "traces": [...] }`（trace 简版：id/name/timestamp/env/status）

**测试要点:**
- mock api 返回多页（meta.total_pages=3），验证翻页正确
- 环境过滤：mock 3 条 trace（SIT/PROD/UAT），`--env SIT` 只返回 1 条
- limit 截断

---

### Task 4: cmd_errors 错误定位（场景 3）

**Files:**
- Modify: `skills/langfuser/scripts/langfuse_query.py`
- Test: `tests/test_langfuse_query.py`（追加）

**Interfaces:**
- `cmd_errors(args)` → 打印 JSON（含 ERROR observation 的 trace 列表）

**参数:** `--from` / `--to` / `--env` / `--limit`（默认 50）

**关键逻辑:**
- 先 list traces（翻页），对每条 `trace.get(trace_id=...)` 拿完整 observations
- 遍历 observations 检查 `status == 'ERROR'`
- 输出：`{ "total_errors": N, "errors": [{ trace_id, trace_name, obs_name, status_message, env, timestamp }] }`
- 按 trace 内首个 ERROR 的 timestamp 排序

**测试要点:**
- mock list 返回 2 个 trace_id，trace.get 分别返回（1 个有 ERROR / 1 个全 OK）
- 验证只输出有 ERROR 的
- `status_message` 字段正确提取

---

### Task 5: cmd_session + main CLI + SKILL.md 更新

**Files:**
- Modify: `skills/langfuser/scripts/langfuse_query.py`
- Modify: `skills/langfuser/SKILL.md`（更新「常用查询脚本」节，指向新脚本）
- Test: `tests/test_langfuse_query.py`（追加）

**Interfaces:**
- `cmd_session(args)` → 打印 JSON（session 内所有 trace）
- `main(argv)` → int（argparse + 子命令分发）

**session 逻辑:**
- `lf.api.trace.list(session_id=args.id, limit=args.limit, from_timestamp=?, to_timestamp=?)`
- 按 timestamp 排序
- 输出：`{ "session_id": ..., "traces": [...] }`

**SKILL.md 更新:**
- 新增「常用查询脚本（直接调用，勿手敲 SDK）」节，列 4 个子命令 + 示例
- 保留原 4 场景判断逻辑（场景 4 性能指标暂不封装，仍走 SDK）
- 「踩坑记录」节保留（知识沉淀，不删）

**测试要点:**
- `cmd_session` mock list 返回，验证按 timestamp 排序
- `main(["trace", "--id", "xxx"])` 正确分发
- `main(["errors", "--from", "...", "--to", "..."])` 正确分发

---

## 验证清单

```bash
# 1. 全部单测
python -m pytest tests/test_langfuse_query.py -v   # 全 PASS

# 2. 真实查询（单 trace）
python skills/langfuser/scripts/langfuse_query.py trace --id <real_trace_id>

# 3. 列 trace
python skills/langfuser/scripts/langfuse_query.py traces --from 2026-07-20T00:00:00 --to 2026-07-21T00:00:00 --env SIT --limit 10

# 4. 错误定位
python skills/langfuser/scripts/langfuse_query.py errors --from 2026-07-20T00:00:00 --to 2026-07-21T00:00:00 --env SIT
```

## 自审

- [x] 覆盖 4 场景中的 3 个（trace/traces/errors/session）；场景 4（性能指标）暂不封装（复杂 SQL，使用频率低，YAGNI）
- [x] 每个 task 有明确接口 + 测试要点
- [x] SDK 10 条踩坑都在 Global Constraints 体现
- [x] 输出 JSON 不格式化 markdown——下游 log-analyzer 消费 JSON，markdown 是重复劳动
- [x] 与 sls_query.py 风格一致（子命令 / main 返回 int / Windows GBK 修复）
