# Langfuse 取数单一事实源（maycur 自托管）

> 本文件是 bug-killer 套件内 Langfuse 知识的**唯一权威**。其它 skill（bug-killer-ai-audit-agent、
> bug-killer-native 等）只保留 3 行速查 + 指向本文件；如发现某处描述与本文件冲突，以本文件为准，
> 并把本文件的「口径变更记录」补一行。

## 1. 实例与项目矩阵

| 项目 | pk 前缀 | 对应链路 | 说明 |
|------|---------|----------|------|
| `aix-py` | `pk-lf-9b265621` | PROD 共享 AI 链（自定义校验链，Python） | `credentials_cli env langfuse` 默认导出的就是它 |
| `ai-audit` | `pk-lf-37114698` | TS 审核专家链（maycur-ai-audit monorepo） | 审核执行问题专项用 |

- 实例：`https://langfuse-uat.maycur.com` —— **名字带 uat，但共享云 PROD 也写这里**，勿按名字臆断环境。
- 凭据文件：`~/.langfuse/credentials.json`，结构 `{"projects": {"<项目名>": {host, public_key, secret_key}}}`。
  项目级取数**一律读它**；`credentials_cli.py env langfuse` 只有单组 `LANGFUSE_*`（= aix-py），
  拿它查 ai-audit 会静默零命中——这是已知坑，不是权限问题。
- 脚本通用读取方式见 `../scripts/langfuse_api.py` 的 `load_credentials()`（audit-agent 的 fetch_trace.py 同构）。

## 2. 端点可用性（v4.33 events_only，2026-10 基线）

| 路径 | 状态 |
|------|------|
| `GET /api/public/v2/observations?traceId=<id>` | ✅ 唯一幸存取数路径 |
| `GET /api/public/v2/traces/*`、v1 `/api/public/traces`、v1 `/api/public/observations` | ❌ 404 |
| langfuse-cli（**任意** api-version，含 3.150.0） | ❌ 全部 404，勿再尝试 |
| v2 metrics（`providedModelName` 维度） | ✅ 确认模型名用 |

**CLI 被封 ≠ REST v2 被封**，两者必须分开实测（FB-142808 教训）。

## 3. v2 observations 取数规范

```
GET /api/public/v2/observations
    ?traceId=<id>
    &fields=core,basic,io,usage,metadata
    &fromStartTime=<ISO>&toStartTime=<ISO>
    &limit=1000
Authorization: Basic base64(pk:sk)
```

- **`fields=io` 必带**，否则响应里没有 input/output。
- **分页（2026-10-16 实测）**：响应 `meta.cursor` 传回 `cursor` 参数续页；**`page` 参数无效**
  ——用 page 翻页只会反复拿第一页且不报错。停止条件：本页条数 < limit 或无 cursor。
  已知陷阱：超过 1000 条时按 page 取数会**静默丢证据**。
- 结果按 `startTime` 降序 → limit 截断丢的是窗口**较早**部分，大窗口必须游标翻页。
- **model 字段恒 null**（v2 不返回）；确认模型名看 metadata 的 `ls_model_name`，或 v2 metrics。
- 失败 run 可能只摄入部分 GENERATION（错误终止中断上报）——"trace 里节点少"不一定是没执行。
- GENERATION output 形如 `{"role":"assistant","content":"<模型原文>"}`；content 内裸控制字符
  即 json 解析类报错的直接证据（`char N` 为 0 基偏移，对照 `content[N-5:N+5]` 定位）。
- input/output 为原始字符串时尽力 `json.loads`，失败保留原字符串。
- 图片 `@@@langfuseMedia:...@@@` 占位符 = 摄入时抽成 media 资产；「加载失败」多为实例媒体
  未落 blob（实例侧问题），对模型无影响，回看原始文件走业务 OSS URL。

## 4. traceId 三体系（勿混用）

| 体系 | 形态 | 用途 |
|------|------|------|
| aix-python 日志 `traceId` 字段 | 32 位 hex | **= Langfuse trace id**（aix-py 项目，FB-142808 实证）；全文检索拉全 run 最稳 |
| ai-dispatcher `br.traceId=` | 32 位 hex（Java/SkyWalking） | 只关联 Java 侧日志，**不能**喂给 Langfuse |
| Langfuse 每节点 trace | LangGraph 节点可碎片化 | 用 v2 observations?traceId= 聚合视图看整树 |

## 5. 兜底扫描（无 traceId 时）与降级路径

按单据号/租户号扫描（参数见 `../scripts/langfuse_api.py scan`）：

1. **name 过滤**：aix-py 链 `name=fetch_reimburse`（input 含 formDataCode）；
   ai-audit 链 `name=audit-task-agent`（input 含单据大聚合）。
2. 单据号与租户号双匹配。
3. 仍 0 命中 → 无 name 过滤的 all-node 扫描兜底。
4. **独立版租户**：客户的审批流/maycur 平台在专属部署环境（destCluster=NG），但 **AI 审核执行
   在共享 PROD aix-py**——SLS `maycur-ai/ai-prod` 有全量日志（entCode/traceId 可检索），
   **不要**因"独立版"跳过共享面查询。「独立版三路全死路」的旧结论已被证伪
   （FB-142688 零命中的真实成因是 v4 封端点 + 检索键不对）。
5. Langfuse 零命中的排查顺序：pk 前缀是否用对项目（第 1 节坑）→ 时间窗 → name 过滤 →
   all-node 兜底 → 回 SLS ai-prod 找 `br.traceId` / 报错堆栈自带的 traceId。

## 6. 可执行脚本索引

| 脚本 | 用途 |
|------|------|
| `../scripts/langfuse_api.py`（log-analyzer） | `observations`（按 traceId 全量拉取，cursor 续页+完整性断言）/ `scan`（按单据号兜底扫描） |
| `bug-killer-ai-audit-agent/scripts/fetch_trace.py` | ai-audit 专项客户端（默认项目 ai-audit，节点树打印） |

两脚本同构实现第 3 节口径；**修改分页/字段逻辑时必须同时改两处**，并跑一遍对拍：
同一 traceId 用 `--limit 1000` 与 `--limit 5` 各拉一次，总条数与逐条内容必须一致。

## 7. 口径变更记录

- 2026-09：langfuse-cli --api-version 3.150.0 方案废弃（实例升 v4.33 后全 404）。
- 2026-10-16：实测 v2 分页为 `meta.cursor` 续页、`page` 参数无效；`fields=io` 必带。
- 2026-10-23：本文件建立为单一事实源（此前分散在 3 个 skill 且已出现 nextPage/cursor 两种口径）。
