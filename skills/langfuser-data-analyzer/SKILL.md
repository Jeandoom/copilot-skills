---
name: langfuser-data-analyzer
description: Maycur 自托管 Langfuse 的 trace/token 高性能统计分析工具。凡用户提到 Langfuse 数据拉取或分析——如"统计某项目 prod 环境最近 N 天每个 trace name 的 token 量"、"分析 LLM 用量/成本/趋势"、"看下 ai-audit 的 trace 数据"、"导出 trace 明细"、"token 花在哪了"——即使只说"查一下 langfuse 用量"也应使用本 skill。解耦项目/环境/时间窗, 采用 v1 metrics API 服务端聚合(比逐页爬 observations 快约 2000 倍), 产出 trace/session/LLM 三维度数据 + 趋势图 + Excel 报告。
---

# Langfuse 数据分析 (langfuser-data-analyzer)

高性能拉取并分析自托管 Langfuse 的 trace 数据。核心原则:**永远不要逐页爬 observations/traces 列表做统计**(每页仅 100 条, 两个月数据需数千页、数小时); 用 v1 metrics API 的服务端 GROUP BY(见 scripts/langfuse_client.py), 126 个请求 6 秒可完成两个月 3 万 trace 的逐 trace 聚合。

## 1. 凭据(按项目解耦)

凭据存于 `~/.langfuse/credentials.json`, 按项目名组织。已配置项目用以下命令查看:

```bash
python <skill-dir>/scripts/langfuse_client.py creds-list
```

新项目配置(向用户要 public_key/secret_key, 或参考记忆中的 [[langfuse-credentials]]):

```bash
python <skill-dir>/scripts/langfuse_client.py creds-set \
  --project <项目名> --host https://langfuse-uat.maycur.com \
  --public-key pk-lf-xxx --secret-key sk-lf-xxx
```

密钥等价于账号凭据: 不要写进任何会提交仓库的文件, 不要在回复中完整回显。

## 2. 标准流程

### 第一步: 明确参数(缺省时按合理默认, 不要反问阻塞)

| 参数 | 缺省 | 说明 |
|---|---|---|
| 项目 `--project` | 无,需确认或从上下文推断 | 凭据 key |
| 环境 `--env` | 全部环境 | 如 prod/uat; 不确定时先跑 `envs` 子命令看有哪些 |
| 时间窗 | 近 60 天 | `--days N` 或 `--from/--to YYYY-MM-DD`(UTC, 含 to 当天) |
| 输出目录 `--outdir` | `./langfuse_<project>_data` | 分析产物目录 |

### 第二步: 探查环境(不确定环境时)

```bash
python <skill-dir>/scripts/langfuse_client.py envs --project aix-py --days 7
```

### 第三步: 全维度拉取

```bash
python <skill-dir>/scripts/langfuse_client.py analyze \
  --project aix-py --env prod --days 60 \
  [--outdir D] [--workers 3] [--slice-hours 12] [--with-traces-list]
```

产出(写入 outdir): `per_trace.jsonl`(逐trace)、`per_session.jsonl`(逐会话)、`by_name.json`(按traceName权威口径)、`by_model.json`、`name_model.json`(name×模型)、`daily_name.json`/`daily_model.json`(日趋势)、`summary.json`。

性能机制(改动前先理解): 12h 时间切片 + 服务端 GROUP BY, 每片触顶 1000 行自动对半分裂(防截断), 切片边界 -1ms 防重; `--workers` 控制并发(用户要求过 3, 勿擅自调大)。`--with-traces-list` 会额外逐页抓 trace 元数据(timestamp/latency/sessionId), 慢(数百页), 仅当用户明确要逐 trace 的时间戳/端到端时延时使用。

### 第四步: 生成 Excel

```bash
python <skill-dir>/scripts/build_excel.py --outdir <outdir> --project <项目名> \
  [--findings findings.json]
```

生成 7 sheet 工作簿: 分析(KPI+结论) / 趋势(日粒度+3折线图) / Trace维度 / Session维度 / LLM维度(含模型饼图+name×模型矩阵) / TraceName汇总(含条形图) / 来源(含口径与局限)。`--findings` 传入 `[{"title":..., "body":...}]` 追加自己撰写的结论。

### 第五步: 阅读数据、撰写分析

Excel 里的结论是模板自动算的数字; 你必须打开 by_name.json / summary.json 核对数据后, 在最终回复里给出**有观点的分析**(结构占比、input:output 比的含义、成本热点、异常与数据质量问题), 必要时用 `--findings` 补进 Excel。分析页 KPI 为准的口径: token 总量为全窗口一次聚合(by_name/by_model); 逐 trace/session 明细为切片聚合, 两者存在 <0.05% 毫秒边界差, 已在「来源」注明。

## 3. 口径与已知坑(写分析前必读)

- token 仅统计 `type=GENERATION` 的 observation; 无 GENERATION 的 trace(健康检查/失败请求)不出现在逐 trace 表。
- 全部时间 UTC; `--to` 含当天。
- `environment` 是 trace 级字段; observations 视图经 metrics API 过滤环境已验证与 traces 列表一致。
- Session 维度受 sessionId 覆盖率限制(有的服务不传 sessionId, 如 aix-py 的 audit 接口); build_excel 会在页首标注覆盖率, 分析时不要把 session 结论外推到未覆盖的接口。
- `avg latency` 是 observation 级时长均值, 不是 trace 端到端时延。
- 成本(totalCost)是 Langfuse 内置单价的测算值, 不是账单。
- 若某数据 oddly 为 0: 先想到 usage 未上报(观测到过 deepseek 110 次调用 usage=0)。
- v2 metrics API(`/api/public/v2/metrics`)仅 Langfuse Cloud 提供; `POST /metrics` 405(必须 GET); ClickHouse 直查最快但需要运维给 `CLICKHOUSE_*` 凭据, 本 skill 不依赖。

## 4. 常见问法 → 参数对照

| 用户说 | 参数 |
|---|---|
| "统计 aix-py prod 近两个月每个 trace name 的 token" | `--project aix-py --env prod --days 60` |
| "看下 ai-audit 最近一周情况" | `--project ai-audit --days 7`(env 不确定先跑 envs) |
| "对比 prod 和 uat" | 跑两次 analyze 分别 `--env prod` / `--env uat`, 对比 by_name.json |
| "导出逐 trace 明细要带时间戳" | analyze 加 `--with-traces-list` |
| "只要总数不要明细" | 仍用 analyze(秒级), 忽略明细文件, 基于 by_name/by_model 回答 |

## 平台适配注记（donger 沙箱运行时；与上文冲突处以本节为准）

1. **凭据**：donger 平台沙箱无 `~/.langfuse/credentials.json`。平台凭证 `langfuse-ai-audit` / `langfuse-aix-py` 以环境变量注入沙箱（变量名以实际注入为准）。首次使用按第 1 节 `creds-set` 把值落盘（项目名分别取 `ai-audit` / `aix-py`）；沙箱 home 不持久则每会话首用重复落盘。密钥不回显、不落仓。
2. **产物路径**：`--outdir` 用当前会话工作区相对路径（如 `./langfuse_<project>_data`）。
