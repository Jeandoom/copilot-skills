---
name: langfuser
description: Langfuse LLM 可观测性查询与分析。通过 trace 追踪、session 查询、错误定位、性能指标分析，帮助快速定位 LLM 应用问题。触发词：查 trace、追踪调用链、查 session、对话历史、LLM 报错、模型异常、token 用量、LLM 延迟。
---

# Langfuser — Langfuse LLM 可观测性查询

通过 Langfuse Python SDK 查询 trace、session、observation 等数据，支持关键字搜索、metadata 过滤、性能指标分析，帮助快速定位 LLM 应用问题。

## 触发条件

- 用户提到"查 trace"、"追踪调用链"、"traceId"
- 用户提到"查 session"、"对话历史"、"会话回放"
- 用户提到"LLM 报错"、"模型异常"、"模型超时"、"调用失败"
- 用户提到"token 用量"、"LLM 延迟"、"模型性能"、"费用统计"
- 用户提供了 traceId / sessionId 要求查询

## 前置条件

使用本 skill 需要：

1. 已运行 `python <skill-dir>/scripts/setup.py` 完成配置
2. `langfuse` Python SDK 已安装（首次使用时自动安装）
3. config.json 中有有效的凭据

**首次使用检查**：

- [ ] 读取 `skills/langfuser/config.json` 获取配置
- [ ] 检查 `langfuse` SDK 是否已安装，未安装则执行 `pip install langfuse`
- [ ] 用配置初始化 Langfuse 客户端，验证连通性

## 常用查询脚本（优先用它，省 token + 避免踩坑）

`langfuse_query.py` 封装了 4 场景查询的 SDK 样板（凭据加载/翻页/ERROR 检测/环境过滤），**优先用它**，勿手敲 SDK：

```bash
# 场景 1：单 trace 详情（含 observations + usage）
python <skill-dir>/scripts/langfuse_query.py trace --id <trace_id>

# 列 trace（自动翻页 + 环境过滤）
python <skill-dir>/scripts/langfuse_query.py traces --from <ISO> --to <ISO> \
    [--env SIT] [--name smart-filler] [--tag audit] \
    [--session <id>] [--user <id>] [--limit 100] \
    [--with-observations]  # 逐条 trace.get 拉 observation 详情（N 次 API 调用，慢）
# 默认 list 只回字符串 ID（踩坑 #10）。要看 observation name/status/usage 映射代码函数时加该 flag。

# 场景 3：错误定位（list + 逐条 trace.get + ERROR 检测 + 环境过滤）
python <skill-dir>/scripts/langfuse_query.py errors --from <ISO> --to <ISO> \
    [--env SIT] [--limit 50]

# 场景 2：session 查询（按时间排序）
python <skill-dir>/scripts/langfuse_query.py session --id <session_id> [--limit 50]
```

`--from`/`--to` 接 ISO 字符串（如 `2026-07-20T00:00:00`），naive 自动加 UTC。输出 JSON。

**何时直接用 SDK**：场景 4（性能指标 SQL）、脚本覆盖不了的特殊查询（自定义 metrics）、需要观察 API 原始返回调试时。下方「可用查询方式」列出 SDK API 供此场景参考。

## 可用查询方式

通过 `langfuse` Python SDK 的 API 客户端查询：

| API | 用途 |
|-----|------|
| `lf.api.trace.list()` | 查询 trace 列表（支持 name、user_id、session_id、tags、from_timestamp、to_timestamp） |
| `lf.api.trace.get(trace_id=)` | 获取单个 trace 详情（含嵌入的 observations） |
| `lf.api.sessions.list()` | 列出 sessions |
| `lf.api.sessions.get()` | 获取 session 详情 |

> **注意**: `lf.api.observations.get_many()`（v2 API）在自托管 Langfuse 上不可用（返回 404），该 API 仅 Langfuse Cloud 支持。获取 observations 必须通过 `lf.api.trace.get(trace_id=)` 返回的 `trace.observations` 嵌套字段。

## 执行流程

收到查询请求后，先判断场景类型，再执行对应流程。

### 场景判断

| 用户输入特征 | 场景 |
|-------------|------|
| 包含 traceId、要求追踪调用链、查某次调用 | 场景 1：Trace 追踪 |
| 包含 sessionId、查对话历史、会话回放 | 场景 2：Session 查询 |
| LLM 报错、模型异常、调用失败、超时 | 场景 3：错误定位 |
| token 用量、LLM 延迟、费用统计、性能 | 场景 4：性能指标 |

如果无法判断，**主动询问用户**想查什么。

---

### 场景 1：Trace 追踪查询

**适用**: 用户给出 traceId 或要求查看某次调用的完整链路

- [ ] 确定查询条件（以下方式之一）：
  - **traceId**: 直接用 ID 查询
  - **关键字**: 用 `name` 或 `tags` 过滤
  - **metadata**: 用 `metadata` 字段过滤（如 entCode、formDataCode 等业务字段）
  - **user_id**: 按用户过滤
- [ ] 构建查询：
  ```python
  from langfuse import Langfuse
  from datetime import datetime, timezone

  lf = Langfuse(
      public_key=config["langfuse_public_key"],
      secret_key=config["langfuse_secret_key"],
      host=config["langfuse_host"]
  )

  # 按 traceId（注意参数名是 trace_id 不是 id）
  trace = lf.api.trace.get(trace_id="trace-xxx")
  # trace.observations 包含所有子节点

  # 按关键字 + 时间范围（from_timestamp/to_timestamp 必须是 datetime 对象，不能传字符串）
  traces = lf.api.trace.list(
      name="smart-filler",
      from_timestamp=datetime(2026, 6, 1, tzinfo=timezone.utc),
      to_timestamp=datetime(2026, 6, 6, tzinfo=timezone.utc),
      limit=20
  )

  # 按 tags
  traces = lf.api.trace.list(tags=["audit"], limit=50)
  # 按 session_id
  traces = lf.api.trace.list(session_id="session-xxx", limit=50)
  # 按 user_id
  traces = lf.api.trace.list(user_id="user-xxx", limit=50)
  ```
- [ ] 获取 trace 下所有 observations（`trace.observations`），构建调用树
- [ ] 呈现结果：
  - **调用树**: 按层级展示 span → generation 嵌套关系
  - **耗时分析**: 每个节点的 latency
  - **输入输出**: generation 的 input/output 摘要
  - **Token 用量**: prompt_tokens + completion_tokens
  - **模型信息**: 使用的模型名称
- [ ] 询问用户是否需要查看某个 observation 的完整输入输出

---

### 场景 2：Session 会话查询

**适用**: 用户要求查看某个会话的完整对话历史

- [ ] 确定查询条件：
  - **sessionId**: 直接查询
  - **user_id**: 查询某用户的所有 session
  - **时间范围**: 限定查询时段
- [ ] 构建查询：
  ```python
  # 按 session_id
  traces = lf.api.trace.list(session_id="session-xxx", limit=50)
  # 列出 sessions
  sessions = lf.api.sessions.list(limit=20)
  ```
- [ ] 呈现结果：
  - **时间线**: 按时间排列的多轮 trace
  - **每轮摘要**: trace name + 状态 + 耗时
  - **对话内容**: 提取每轮的用户输入和模型输出
- [ ] 询问用户是否需要深入查看某轮 trace → 进入场景 1

---

### 场景 3：错误定位排查

**适用**: LLM 调用失败、超时、输出异常

- [ ] 确定时间范围（默认最近 24 小时）
- [ ] 查询失败的 traces（遍历 observations 检查 ERROR）：
  ```python
  # 列出 traces，逐个检查 observations 的 status
  result = lf.api.trace.list(
      from_timestamp=start_time,
      to_timestamp=end_time,
      limit=100
  )
  traces = result.data if hasattr(result, 'data') else result

  # 按 environment 过滤
  target_env = "SIT"  # 用户指定的环境
  for t in traces:
      env = ''
      if hasattr(t, 'metadata') and t.metadata:
          ra = t.metadata.get('resourceAttributes', {})
          env = ra.get('langfuse.environment', '')
      if env != target_env:
          continue
      # 检查 observations 中是否有 ERROR
      if hasattr(t, 'observations') and t.observations:
          for obs in t.observations:
              if getattr(obs, 'status', '') == 'ERROR':
                  print(f"Trace {t.id}: {obs.name} - {getattr(obs, 'status_message', '')}")
  ```
- [ ] 呈现分析结果：
  - **错误总数**: 时间范围内的失败调用数
  - **错误类型分布**: 按错误消息分组 Top N
  - **按模型分布**: 哪些模型出错最多
  - **时间分布**: 错误集中在哪些时段
- [ ] 询问用户选择某个错误深入 → 进入场景 1（用该 traceId 查询完整链路）
- [ ] 可传递错误信息给 bug-fixer/localizer 定位代码

---

### 场景 4：性能指标分析

**适用**: 查看 LLM 调用的延迟、token 消耗、费用等

- [ ] 确定时间范围（默认最近 7 天）
- [ ] 确定分析维度：按模型、按用户、按场景
- [ ] 构建查询：
  ```python
  metrics = langfuse.api.metrics.get(query=json.dumps({
      "view": "observations",
      "metrics": [
          {"measure": "totalCost", "aggregation": "sum"},
          {"measure": "latency", "aggregation": "p50"},
          {"measure": "latency", "aggregation": "p99"},
      ],
      "dimensions": [{"field": "providedModelName"}],
      "filters": [],
      "fromTimestamp": "2026-05-30T00:00:00Z",
      "toTimestamp": "2026-06-06T00:00:00Z"
  }))
  ```
- [ ] 呈现结果：
  - **按模型统计**: token 用量、平均延迟、费用
  - **趋势变化**: 时间维度的指标变化
  - **Top 消费**: 最耗 token/cost 的调用
  - **异常检测**: 延迟突增或 token 异常飙升

---

## 输出格式

所有场景使用统一输出格式：

```markdown
## 🔍 Langfuse 查询结果

**查询时间**: YYYY-MM-DD HH:MM:SS
**时间范围**: YYYY-MM-DD HH:MM:SS ~ YYYY-MM-DD HH:MM:SS
**Langfuse 环境**: host / environment
**查询条件**: 查询描述

### 查询摘要
- 匹配数: N 条
- 关键指标: latency / tokens / cost

### 关键发现
1. **发现类型**: 具体内容
   - 详情...

### 明细
| 字段1 | 字段2 | 字段3 |
|-------|-------|-------|

### 下一步建议
- [ ] 操作建议 1
- [ ] 操作建议 2
```

## 通用交互规则

1. **首次使用**: 先检查 config.json 和 SDK 可用性，不可用则提示运行 scripts/setup.py
2. **时间范围**: 默认最近 1 小时，每次查询前确认或提示
3. **禁止自主扩大范围**: 查询无结果或结果过少时，**不得自主扩大搜索范围**（包括但不限于：扩大时间范围、放宽关键字、切换 environment、调整过滤条件）。必须先向用户说明情况，提出扩大范围的建议，**等用户确认后再执行**。
4. **结果分页**: 大量结果展示 Top 20，提示用户可查看更多
5. **敏感信息**: generation 的 input/output 可能包含用户数据，展示时注意脱敏
6. **SDK 初始化**: 每次查询前从 config.json 读取配置初始化客户端

## 与其他 Skill 的协作

- **sls-explorer**: 从 SLS 日志中获取 traceId → 用 langfuser 查询完整 LLM 调用链
- **bug-fixer/localizer**: 从 langfuse trace 中获取错误信息 → 传递给 localizer 定位代码行
- 建议串联："先用 sls-explorer 查日志 → 拿 traceId → 用 langfuser 查 LLM 调用详情 → 再用 bug-fixer 定位代码"

## 依赖

- Python SDK: `langfuse`（pip install langfuse）
- 配置: `skills/langfuser/config.json`（通过 scripts/setup.py 配置）
- 无前置 skill 依赖（可独立使用）

## SDK 踩坑记录（自托管 Langfuse）

以下是实际使用中验证过的 SDK 行为，写代码时务必遵守：

### 1. 客户端初始化

```python
# ✅ 正确：直接用 Langfuse 类，传入凭据
from langfuse import Langfuse
lf = Langfuse(public_key="pk-...", secret_key="sk-...", host="https://langfuse-uat.maycur.com")

# ❌ 错误：get_client() 依赖环境变量，在 Claude Code 中不可控
from langfuse import get_client
lf = get_client()
```

### 2. API 路径是单数不是复数

```python
# ✅ 正确：trace（单数）
lf.api.trace.list(...)
lf.api.trace.get(trace_id="...")

# ❌ 错误：traces（复数）
lf.api.traces.list(...)
```

### 3. trace.get() 参数名是 trace_id

```python
# ✅ 正确
trace = lf.api.trace.get(trace_id="abc123")

# ❌ 错误：参数名不是 id
trace = lf.api.trace.get(id="abc123")
```

### 4. from_timestamp / to_timestamp 必须是 datetime 对象

```python
# ✅ 正确：带时区的 datetime 对象
from datetime import datetime, timezone
lf.api.trace.list(
    from_timestamp=datetime(2026, 6, 1, tzinfo=timezone.utc),
    to_timestamp=datetime(2026, 6, 6, tzinfo=timezone.utc),
)

# ❌ 错误：字符串不行
lf.api.trace.list(from_timestamp="2026-06-01T00:00:00Z")
```

### 5. observations v2 API 自托管不可用

```python
# ❌ 自托管 Langfuse 返回 404（仅 Langfuse Cloud 支持）
lf.api.observations.get_many(type="generation", status="error")

# ✅ 正确：通过 trace 获取嵌入的 observations
trace = lf.api.trace.get(trace_id="xxx")
for obs in trace.observations:
    print(obs.name, obs.status)
```

**影响**：场景 3（错误定位）不能用 observations API 直接过滤 ERROR，必须先 list traces，再遍历 `trace.observations` 检查 status。

### 6. Usage 对象是 Pydantic Model，不是 dict

```python
# ✅ 正确：用 getattr 或属性访问
usage = obs.usage
prompt_tokens = getattr(usage, 'prompt_tokens', 0) or getattr(usage, 'promptTokens', 0)

# ❌ 错误：usage 不是 dict，不能 .get()
usage.get('prompt_tokens')
```

### 7. 环境境标识在 metadata 嵌套路径中

```python
# ✅ 正确：环境在 resourceAttributes 下
env = trace.metadata.get('resourceAttributes', {}).get('langfuse.environment', '')

# ❌ 错误：不在顶层
env = trace.metadata.get('environment', '')  # 只有部分 trace 有
```

环境名称为：**PROD**、**UAT**、**SIT**、**DEV**、**local**（注意 local 是全小写）。

### 8. 分页必须用 page=N 整数翻页，不能用 next_page_token

**这是最大的坑**。`lf.api.trace.list(limit=100)` 即使传了 `from_timestamp`/`to_timestamp`，也只返回**最新的一页**（100 条），不会自动过滤到时间范围内的所有数据。`result.meta.next_page_token` 始终为 `None`，但 `result.meta.total_pages` 可能是几十页。

```python
# ❌ 错误：next_page_token 始终 None，只能拿到最新 100 条
result = lf.api.trace.list(limit=100, from_timestamp=start, to_timestamp=end)
# result.meta.total_pages 可能是 43，但 next_page_token 是 None

# ✅ 正确：用 page=N（整数页码）循环翻页
all_traces = []
page_num = 0
total_pages = 1  # 先设 1，第一次请求后更新

while page_num < total_pages:
    page_num += 1
    result = lf.api.trace.list(
        limit=100,
        from_timestamp=start,
        to_timestamp=end,
        page=page_num
    )
    traces = result.data
    all_traces.extend(traces)

    # 从 meta 获取总页数
    if hasattr(result, 'meta') and result.meta:
        total_pages = getattr(result.meta, 'total_pages', 1)
        # total_items = getattr(result.meta, 'total_items', 0)

    if not traces:
        break
```

**实际案例**：查本周 trace，`total_items=4294, total_pages=43`，但第一页只返回最新 100 条（6月5-6日），必须翻 43 页才能看到所有环境（PROD/SIT/UAT/DEV/local）的数据。

### 9. Windows 环境 python3 不是真正的 Python

```bash
# ✅ 正确：Windows 上用 python（实际安装的 CPython）
python -c "import langfuse; print('ok')"

# ❌ 错误：python3 是 Windows Store 重定向，找不到已安装的包
python3 -c "import langfuse"
```

### 10. list 返回的 observations 是 ID 字符串，不是对象

**这是第二个大坑**。`lf.api.trace.list()` 返回的 `trace.observations` 是 **observation ID 字符串列表**，不是 Observation 对象。直接遍历检查 `obs.status` 会跳过所有项（因为 `isinstance(obs, str)` 为 True，没有 `.status` 属性），导致错误检测漏报。

```python
# ❌ 错误：list 返回的 observations 是字符串，没有 status 属性
result = lf.api.trace.list(limit=100)
for t in result.data:
    for obs in t.observations:
        # obs 是 "80c6ca996caa6cf4" 这样的字符串，不是对象！
        if obs.status == 'ERROR':  # AttributeError: 'str' object has no attribute 'status'
            pass

# ✅ 正确：必须用 trace.get() 获取完整 observation 对象
detail = lf.api.trace.get(trace_id=t.id)
for obs in detail.observations:
    # obs 现在是 Observation 对象，有 name、status、status_message 等属性
    if getattr(obs, 'status', '') == 'ERROR':
        print(obs.status_message)
```

**影响**：所有需要检查 observation 状态（错误检测、性能分析）的场景，都必须用 `trace.get(trace_id=...)` 逐条获取详情。`list` 返回的 observations 无法用于任何属性访问。大量 trace 时需注意 API 调用频率。
