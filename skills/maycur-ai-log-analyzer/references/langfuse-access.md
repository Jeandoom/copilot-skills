# Langfuse 取数单一事实源（maycur 自托管）

> 本文件是 bug-killer 套件内 Langfuse 知识的**唯一权威**。其它 skill（bug-killer-ai-audit-agent、
> bug-killer-native 等）只保留 3 行速查 + 指向本文件；如发现某处描述与本文件冲突，以本文件为准，
> 并把本文件的「口径变更记录」补一行。

## 1. 实例与项目矩阵

**实例（2026-11-10 起）**：新实例 `https://langfuse.maycur.com`（用户更新凭证，PROD 流量迁入）与旧实例
`https://langfuse-uat.maycur.com` 并行。**双实例并行期查历史工单按时间窗双查**——实证：同一租户
11-03 的审核 trace 在旧实例、11-05 起在新实例。两实例均为 v4.33 events_only，端点可用性相同（第 2 节）。

### 旧实例 langfuse-uat.maycur.com（项目名与 pk 前缀）

| 项目 | pk 前缀 | 对应链路 | 说明 |
|------|---------|----------|------|
| `aix-py` | `pk-lf-9b265621` | PROD 共享 AI 链（自定义校验链，Python） | `credentials_cli env langfuse` 默认导出的就是它 |
| `ai-audit` | `pk-lf-37114698` | TS 审核专家链（maycur-ai-audit monorepo） | 审核执行问题专项用 |

- 名字带 uat，但共享云 PROD 也写这里，勿按名字臆断环境。2026-11-10 凭证轮换后旧 key 仍有效（FB-144285 实测），随迁移推进可能被吊销——401 时不要反复重试，转新实例。
- ⚠️ **2026-11-10 15:3x 实测：旧实例 v2 observations 恒截断 10 行且无 meta.cursor**（含 traceId 级查询；当天上午同窗口还能正常分页拉 1.7 万条，疑为迁移期降级）——旧实例当前**仅剩小窗口粗查价值**（≤10 行），深度取数（scan/配对/按 traceId 全量）一律转新实例；旧实例独有的历史 trace 若需全量，等实例侧恢复或平台侧导出。用前先快速探测（limit=1000 看是否仍截断），恢复后撤下本条。

### 新实例 langfuse.maycur.com（项目名与 pk 前缀）

| 项目 | pk 前缀 | 对应链路 | 说明 |
|------|---------|----------|------|
| `aix-py` | `pk-lf-af26f0f6` | 同旧实例 aix-py | 2026-11-10 用户更新 |
| `ai-audit` | `pk-lf-db966b6e` | 同旧实例 ai-audit | 2026-11-10 用户更新 |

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

### 运行耗时配对（与调用方超时阈值比大小定性）

- 按内部标识扫 observations（fields=core,basic,io,metadata，client 侧过滤 blob），取**运行根单元**
  （每轮执行的顶层节点，如工作流根节点）的 `startTime`/`endTime` 配对出每轮耗时、level、statusMessage。
- 与调用方超时阈值比大小：成功轮耗时**全部 ≥ 阈值** ⇒ 结构性错配（重试无意义，调阈值/改异步）；
  耗时分布横跨阈值两侧 ⇒ 偶发慢（看触发条件）。`langfuse_api.py pair` 子命令可一键输出该表。
- 双侧时间轴对齐：调用方日志记录的「第 N 次尝试」时刻多为**失败时刻 = 真实发送时刻 + 超时阈值**；
  「失败时刻 − 阈值」与对侧根单元 startTime 秒级对齐即可逐轮配对（FB-144285 实证 5/5 对齐）。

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
5. Langfuse 零命中的排查顺序：**先做 0 命中三步验证（键空间验证 → 换键 → 对照实验，见
   SKILL.md「检索键纪律」节）** → pk 前缀是否用对项目（第 1 节坑）→ 时间窗 → name 过滤 →
   all-node 兜底 → 回 SLS ai-prod 找 `br.traceId` / 报错堆栈自带的 traceId。

## 6. 可执行脚本索引

| 脚本 | 用途 |
|------|------|
| `../scripts/langfuse_api.py`（log-analyzer） | `observations`（按 traceId 全量拉取，cursor 续页+完整性断言）/ `scan`（按单据号兜底扫描）/ `pair`（运行耗时配对，默认项目 aix-py） |
| `bug-killer-ai-audit-agent/scripts/fetch_trace.py` | ai-audit 专项客户端（默认项目 ai-audit，节点树打印）；直调 = observations 模式（兼容旧用法），另有 `pair` 子命令（与 langfuse_api.py 同构） |

两脚本同构实现第 3 节口径；**修改分页/字段逻辑时必须同时改两处**，并跑一遍对拍：
① 同一 traceId 用 `--limit 1000` 与 `--limit 5` 各拉一次，总条数与逐条内容必须一致；
② pair 同参数（contains/窗口/project）各跑一次，扫描条数与逐轮（traceId/start/end/耗时/level/nodes）必须一致。

## 7. 口径变更记录

- 2026-09：langfuse-cli --api-version 3.150.0 方案废弃（实例升 v4.33 后全 404）。
- 2026-10-16：实测 v2 分页为 `meta.cursor` 续页、`page` 参数无效；`fields=io` 必带。
- 2026-10-23：本文件建立为单一事实源（此前分散在 3 个 skill 且已出现 nextPage/cursor 两种口径）。
- 2026-11-10：新实例 `langfuse.maycur.com` 上线（新凭证，PROD 流量自 11-05 前后迁入，与旧实例并行，
  历史工单按时间窗双查）；第 3 节新增「运行耗时配对」技法；第 5 节降级顺序前插 0 命中三步验证。
- 2026-11-10（同日晚些）：旧实例 v2 observations 恒截断 10 行无 cursor（traceId 级同样，见第 1 节），
  深度取数转新实例；`langfuse_api.py` 新增 `pair` 子命令（运行耗时配对）、`sls_query.py query`
  支持 `--from/--to` 绝对时间窗。
- 2026-11-11：`fetch_trace.py` 补齐 `pair` 同构子命令（直调旧用法不变），分页循环与
  `langfuse_api.py` 统一为 `_get`/`_iter_pages` 同构实现；第 6 节对拍口径扩为两条（分页 + pair 逐轮）。
