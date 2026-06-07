---
name: slser
description: 阿里云 SLS 日志查询与分析。通过自然语言查询线上日志、分析错误趋势、追踪日志上下文，用于定位生产环境 Bug。触发词：查日志、看日志、SLS、日志分析、错误趋势、线上报错。
---

# SLS Explorer — 阿里云日志查询与分析

通过 MCP Server 连接阿里云 SLS 日志服务，支持关键字搜索、错误趋势分析、日志上下文追踪、自然语言查询，帮助快速定位生产环境 Bug。

## 触发条件

- 用户提到"查日志"、"看日志"、"线上报错"、"查 SLS"、"日志分析"、"错误趋势"
- 用户提供了错误信息并要求查线上日志
- 用户描述了线上异常行为，需要从日志角度排查
- 用户要求查看某个时间段的服务状态或错误分布

## 前置条件

使用本 skill 需要：

1. 已运行 `python skills/sls-explorer/setup.py` 完成 MCP Server 配置
2. 已重启 Claude Code 使 MCP Server 生效
3. MCP 工具可用：`list_logstores`、`query_logs`、`analyze_errors`、`search_keyword`

**如果 MCP 工具不可用**，提示用户：

```
⚠️ SLS MCP Server 未检测到。请先运行配置脚本：
  python skills/sls-explorer/setup.py
然后重启 Claude Code。
```

## 输入

- **必须**: 查询意图（至少包含以下之一）：
  - 关键字或错误信息
  - 时间范围描述
  - 自然语言查询需求
- **可选**: Logstore 名称、时间范围、过滤条件

## 可用 MCP 工具

| 工具 | 用途 | 关键参数 |
|------|------|---------|
| `list_logstores` | 列出 Project 下所有日志库 | 无 |
| `query_logs` | 执行 SLS 查询（支持 SQL 聚合） | `query`, `time_range` |
| `analyze_errors` | 分析错误日志分布 | `time_range` |
| `search_keyword` | 按关键字搜索日志（支持分页） | `keyword`, `time_range` |

## 执行流程

收到查询请求后，先判断场景类型，再执行对应流程。

### 首次使用检查

- [ ] 检测 MCP 工具是否可用（尝试调用 `list_logstores`）
- [ ] 如果不可用 → 提示用户运行 setup.py
- [ ] 如果可用 → 展示可用的日志库列表，确认目标 Logstore

### 场景判断

根据用户输入判断场景：

| 用户输入特征 | 场景 |
|-------------|------|
| 包含具体关键字、错误信息、ID | 场景 1：关键字搜索 |
| "趋势"、"分布"、"统计"、"错误率" | 场景 2：错误趋势分析 |
| "前后"、"上下文"、"之前"、"之后"、"追踪" | 场景 3：日志上下文追踪 |
| 自然语言描述，无明显关键字 | 场景 4：自然语言查询 |

如果无法判断，**主动询问用户**想查什么。

---

### 场景 1：关键字搜索日志

**适用**: 用户给出具体关键字或错误信息

- [ ] 确定时间范围（默认最近 1 小时，用户可指定）
- [ ] 构建搜索关键字：
  - 如果用户给出了明确的搜索词 → 直接使用
  - 如果是错误描述 → 提取关键错误信息 + AND ERROR
  - 如果是请求 ID / 用户 ID → 直接搜索
- [ ] 调用 `search_keyword(keyword=搜索关键字, time_range=时间范围)`
- [ ] 呈现搜索结果：
  - 匹配总数
  - Top 20 日志摘要（时间 + 级别 + 关键字段 + 来源 IP）
  - 时间分布概况
- [ ] 如果无结果 → 建议扩大时间范围或调整关键字
- [ ] 询问用户是否需要查看某条日志的上下文 → 进入场景 3

---

### 场景 2：错误趋势分析

**适用**: 用户要求查看错误趋势、错误分布

- [ ] 确定时间范围（默认最近 24 小时）
- [ ] 调用 `analyze_errors(time_range=时间范围)` 获取错误分布
- [ ] 调用 `query_logs(query="* | SELECT date_trunc('hour', __time__) as t, count(*) as cnt, error_type GROUP BY t, error_type ORDER BY t", time_range=时间范围)` 获取时间维度聚合
- [ ] 呈现分析结果：
  - **趋势表格**: 按小时统计的错误数量变化
  - **错误 Top N**: 出现次数最多的错误类型及占比
  - **异常峰值**: 标注错误数突增的时间段
  - **涉及机器**: 错误分布的来源 IP
- [ ] 询问用户选择某个错误类型深入 → 进入场景 1（用该错误类型作为关键字）

---

### 场景 3：日志上下文追踪

**适用**: 用户要求查看某条日志前后发生了什么

- [ ] 提取目标日志的标识信息：
  - `__source__`（来源机器 IP）
  - `__time__`（日志时间戳）
  - 其他唯一标识（如 request_id、trace_id）
- [ ] 确定上下文范围（默认 ±5 分钟，用户可调整）
- [ ] 构建上下文查询：
  - 按同一 `__source__` + 时间范围过滤
  - 如果有 request_id/trace_id → 优先按 ID 追踪跨机器调用链
- [ ] 调用 `query_logs(query=上下文查询条件, time_range=上下文时间范围)`
- [ ] 呈现上下文日志流：
  - 按时间顺序排列所有日志
  - 高亮标记目标日志行
  - 标注 INFO/WARN/ERROR 级别
- [ ] 询问用户是否需要：
  - 扩大时间范围继续追踪
  - 切换到其他 `__source__` 追踪
  - 基于日志内容进入 bug-killer/bug-analyzer 进行全链路分析

---

### 场景 4：自然语言查询

**适用**: 用户用自然语言描述查询需求，无明确关键字

- [ ] 解析自然语言意图，提取：
  - **时间范围**: "最近半小时" → 30m、"今天" → today、"昨天下午" → yesterday 12:00-18:00
  - **过滤条件**: "支付接口" → api: /payment/*、"响应超时" → response_time > threshold
  - **关注字段**: 接口名、响应时间、错误码、用户 ID 等
  - **聚合需求**: "统计"、"趋势"、"Top" → 需要 SQL 聚合
- [ ] 将意图转为 SLS 查询语句：
  - 简单查询: `keyword1 AND keyword2 AND level: ERROR`
  - 聚合查询: `* | SELECT field, count(*) GROUP BY field ORDER BY count(*) DESC`
  - 时间范围过滤: `__time__ > to_unixtime(current_timestamp - interval '30' minute)`
- [ ] 向用户展示转换后的查询语句，确认后执行
- [ ] 调用 `query_logs(query=SLS查询语句, time_range=时间范围)`
- [ ] 呈现结果，解释查询条件和匹配情况
- [ ] 用户追问时 → 修正查询条件或切换到其他场景

---

## 输出格式

所有场景使用统一输出格式：

```markdown
## 📋 SLS 日志查询结果

**查询时间**: YYYY-MM-DD HH:MM:SS
**时间范围**: YYYY-MM-DD HH:MM:SS ~ YYYY-MM-DD HH:MM:SS（描述）
**日志库**: project / logstore
**查询条件**: `SLS 查询语句`

### 查询摘要
- 匹配日志数: N 条
- 涉及机器: N 台（IP 列表）
- 时间分布: 集中在 XX:XX-XX:XX（峰值）

### 关键发现
1. **发现类型**: 具体内容（次数）
   - 详情...
2. ...

### Top N 日志
| 时间 | 级别 | 关键信息 | 来源 |
|------|------|---------|------|

### 下一步建议
- [ ] 操作建议 1
- [ ] 操作建议 2
```

## 通用交互规则

1. **首次使用**: 先调 `list_logstores` 展示可用日志库，让用户确认目标
2. **时间范围**: 默认最近 1 小时，每次查询前确认或提示
3. **结果分页**: 大量结果展示 Top 20，提示用户可翻页查看更多
4. **错误兜底**: MCP 工具调用失败时：
   - 检查是否已运行 setup.py
   - 提示检查网络连通性（SLS Endpoint 是否可达）
   - 建议验证 AK/SK 是否有效
   - 提供重新运行 setup.py 的命令

## 与其他 Skill 的协作

- **bug-killer/bug-analyzer**: 查到错误日志后，可将日志+traceId 传递给 bug-analyzer 进行全链路分析
- 建议串联使用："先用 slser 查日志拿到 traceId → 用 langfuser 查 LLM 链路 → 用 bug-killer/bug-analyzer 综合分析"

## 依赖

- MCP Server: `@dong_tech/aliyun-sls-mcp`（通过 setup.py 自动配置）
- 工具: `list_logstores`、`query_logs`、`analyze_errors`、`search_keyword`
- 无前置 skill 依赖（可独立使用）
