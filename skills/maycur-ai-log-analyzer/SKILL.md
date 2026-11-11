---
name: maycur-ai-log-analyzer
description: 日志分析（AI 平台）。消费 bug-clue 的 clue.md，按线索调度 slser + langfuse skill 查 SLS 日志和 Langfuse trace，产出 logs/*.json 物料（含查询条件 + 提取的 traceId）。由 bug-killer 编排器调度，也支持独立模式。触发词：日志分析、查 trace、查 SLS、log-analyzer。
---

# maycur-ai-log-analyzer — 日志分析

链路第二环：消费 `clue/clue.md` 的查询条件，调度 slser + langfuse skill 查日志/trace，产出 `logs/*.json` 供下游 code-analyzer / root-cause-analyzer 消费。

## Claude vs 脚本分工

| 角色 | 职责 |
|------|------|
| **Claude** | 读 clue.md 提取条件；调度 langfuse skill/slser 查询（结果存临时文件）；调 collect_logs.py 组装 |
| **collect_logs.py** | 读 clue.md + 查询结果文件 → 组装 `logs/*.json`（query_conditions + discovered_trace_ids + raw_data）。**不调 API** |

## 前置 gate：先判环境形态（2026-10-16 FB-142808 修正版）

扫描前先看线索来源的**客户版本**（TB 工单 customfield「客户版本」）：

- **旗舰版(独立版)** = 客户的**审批流/maycur 平台**在专属部署环境（destCluster=NG），但 **AI 审核执行在共享 PROD aix-py**（专属环境 ai-dispatcher 经 `aix-py.maycur.com` 调共享 AI 平台）——**SLS `maycur-ai/ai-prod` 照样有全量日志**（entCode/traceId 可检索，FB-142808 绿茶 EC210728RHX7QV3 实证）。直接按路径 B 查，不要跳过。
  - ⚠️ 本节曾写「独立版三路全死路」（FB-142688 韩泰沉淀），已被证伪：当时 Langfuse 零命中的真实成因是 v4 events_only 封端点 + 检索键不对，**不是**日志不在共享面。
- 共享云租户 → 同样走路径 A/B，无差别。
- `maycur-audit*` MCP（audit_list_tasks 等）token 按租户隔离（只见内部测试租户），**不能**用作客户单据的排查入口——仍然成立。
- Langfuse 明细：v1 端点与 langfuse-cli 被 events_only 封禁，但**裸 REST `/api/public/v2/observations?traceId=` 幸存**（见路径 A ①，CLI 被封 ≠ REST v2 被封，必须分开实测）。

## 检索键纪律与 0 命中处理（先于一切查询）

**键形态分类**——检索前先判定手上的键属于哪一类：
- `对外业务编号`（工单/前端展示的业务单号）：**不得直接**作为技术系统日志检索键——先映射为系统内部标识再查（映射来源：clue.md「工单历史线索」节 / 调用方日志 / 对侧 trace 内业务数据）
- `系统内部标识`（formDataCode 类内部编码）：可直接查 SLS / Langfuse
- `运行标识`（traceId / 调度 taskId）：traceId 走路径 A；调度 taskId 通常只关联调用方侧日志

**0 命中三步验证**——任何键查 0 命中时，先走这三步再做降级/下结论：
1. **键空间验证**：该键属于目标日志系统的键空间吗（按上面形态分类核对）——「0 命中」最常见成因是键错，不是没发生（FB-144285：对外单号直查 AI 侧恒 0，实际执行了 5 轮）
2. **换键重试**：换内部标识 / entCode / 异常关键字英文特征串
3. **对照实验**：查一张同租户同单型的**正常样本**——对照也 0 命中 ⇒ 键或可见性问题，**禁止**对该单下「未发生/未到达」结论

**触顶即切片**：返回条数 = `--line` 上限时，分布不可信（只代表窗口一端），按时间切片重查或换更独特关键字。

## 验证模式（历史结论已存在时，判定在本 skill 内部）

- **触发条件（从严）**：clue.md「工单历史线索」节含历史排查结论**且自带可复核证据引用**（日志原文 / traceId / 耗时数字 / SQL）
- **动作**：不重跑全量查询；拉**对侧观测面**证据独立复算（如调用方超时结论 → 对侧 trace 配对每轮耗时），并至少复核历史结论的**一个量化预测**；产出照常走 collect_logs.py，raw_data 注明「验证模式」
- **复核不通过 / 证据引用缺失 ⇒ 退回全量模式**——验证不是背书（防锚定偏差）

## 查询单一路径

### 路径 A：clue.md 有 traceId（或需 LLM 调用链）

> **Langfuse 取数口径单一事实源：`references/langfuse-access.md`**（实例与项目矩阵、
> 端点可用性、fields/分页/字段读数、traceId 三体系、兜底扫描与降级路径）。下文只保留操作主线，
> 有冲突以该文件为准。

```
① Langfuse v2 API（⚠️ 实例已升 v4.33 events_only：langfuse-cli 任意 api-version、
   v1 /api/public/traces、/v2/traces 全部 404，勿再尝试；CLI 被封 ≠ REST v2 被封）:

   python <skill-dir>/scripts/langfuse_api.py observations \
     --trace-id <id> --project aix-py --days 7 --out <tmp>/langfuse_raw.json
   （脚本内置凭据读取 + cursor 分页 + 完整性断言；项目矩阵见 references 第 1 节，
     ai-audit 链传 --project ai-audit；也可 Claude 直调 REST，口径照 references 第 3 节）

   无 traceId 且 SLS 无日志时的兜底扫描（按单据号/租户号）:
   python <skill-dir>/scripts/langfuse_api.py scan \
     --name fetch_reimburse --contains <单据号> --ent <entCode> --days 7 --out <tmp>/lf_scan.json
   （ai-audit 链 name 用 audit-task-agent；仍 0 命中按 references 第 5 节降级顺序走）

② slser 按 traceId 查 SLS:
   python skills/slser/scripts/sls_query.py query --project <P> --logstore <L> \
     --query "<traceId>" --range <from>/<to>
   → 结果存 <tmp>/sls_raw.json

③ collect_logs.py 组装两份物料
```

### 路径 B：clue.md 无 traceId

```
① SLS 按单据号查——共享云 PROD AI 审核单首选 maycur-ai/ai-prod（2026-10-16
   BX250172456493409294 验证：一条关键字查询即可还原是否跑过/哪个链路/租户/规则/时间线）:
   python skills/slser/scripts/sls_query.py query --project maycur-ai --logstore ai-prod \
     --query "<单据号>" --range 720h
   （无日期线索时 range 用大 NNh 窗口，如 720h=30 天）
   → 结果存 <tmp>/sls_raw.json

   命中行解读（aix-py PROD 链日志就在此 logstore）:
   - __tag__:__path__=.../aix-python/app.log（Python 链本体）
     · `[api=audit] start, req = {...}` → formDataCode + customRuleCodes（规则编码）
     · `cApi REQ POST .../AIX/aiAudit/formData headers={'entCode': ...}` → 租户 entCode
     · DEBUG `Request options ... /chat/completions` → LLM 并发批（预清洗+规则审核）
   - __tag__:__path__=.../ai-dispatcher/ai-dispatcher.log（Java 调度侧）
     · 任务 insert / AgentHttpInvoker(entCode, features=[AI_AUDIT])
     · streaming `node_finished` 事件（fetch_reimburse、dispatch_expense…执行进度）
     · `br.traceId=<32位hex>` → discovered_trace_ids 的主要来源
   ⚠️ 单据号直查不是万能键（FB-142808 反例）：BX 报销单（BX250172456493409294）可直查，
      MK 申请单（MK26109731）全窗 0 命中——单号 0 命中时立即换
      `entCode + 异常关键字英文特征串 + 时间窗`，报错堆栈行自带结构化 traceId 字段。
   ⚠️ 自噪声：排查者本人对 capi-proxy 的裸探测也会被 DEBUG 记录（日志带 entCode header），
      按 __time__ 与自己操作时间比对甄别（FB-142688 曾误命中 4 条）。
   ⚠️ 关键字视图局限：只命中携带单号的行——LLM 结果与最终审核结论不带单号，
      需按命中时间窗（不带关键字）补捞，才能拿到执行结局与重跑原因。

② collect_logs.py 从 SLS 结果提取 discovered_trace_ids（自动，
   正则 [a-f0-9]{16,32} 可同时命中 br.traceId= 与 JSON "traceId" 字段）

③ 若 discovered_trace_ids 非空:
   → Claude 取 traceId 按路径 A ① 的 v2 observations 查询
   → langfuse 物料有数据
   若为空:
   → langfuse 物料 row_count=0（无 LLM 调用链）；共享云单据可继续做 Langfuse 兜底扫描

④ collect_logs.py 组装两份物料
```

## traceId 获取实战动线（2026-10-16 FB-142808 沉淀，报错类工单首选）

无 traceId 且单据号 0 命中时的标准四步（SLS 定位 → traceId 贯穿 → Langfuse 取实物 → 字段级归因）：

```
① 定位报错行：SLS ai-prod，query = "<entCode>" + 异常关键字英文特征串
   （如 "Invalid control character"；英文串比中文节点名更不易被分词稀释）
   + 绝对时间窗 → 堆栈全文 + 结构化 traceId 字段
② 拉 run 时间线：query = "<traceId>"（全文检索，结构化字段值可直接搜）
   → 节点启动/完成序列、并行度、失败轮 vs 前后成功轮（概率性证据）
③ Langfuse 取 LLM 原始 I/O：v2 observations（路径 A ①），traceId 即 Langfuse trace id
④ 字段级归因：GENERATION output 实物 + 堆栈 char/line 位置互证 → 定位到具体字段与字符
```

**traceId 三体系**（勿混用）：
| 体系 | 形态 | 用途 |
|------|------|------|
| aix-python 日志 `traceId` 字段 | 32 位 hex | **= Langfuse trace id**（aix-py 项目，FB-142808 实证）；全文检索拉全 run 最稳 |
| ai-dispatcher `br.traceId=` | 32 位 hex（Java/SkyWalking） | 另一体系，只关联 Java 侧日志，**不能**喂给 Langfuse |
| Langfuse 每节点 trace | LangGraph 节点可碎片化 | 用 v2 observations?traceId= 聚合视图看整树 |

**查询语法坑**：
- 绝对时间窗：`sls_query.py query --from "2026-11-03 09:00" --to "2026-11-03 10:30"`（历史工单首选；`--range` 只支持相对 today/NNh/H-H）`
- 返回结构是 `{"data":[...]}` 非裸数组；`--line` 封顶（默认 100），宽窗+高频关键字必截断——收窄窗口或换更独特关键字
- Java 侧 SSE 消费 DEBUG 行（WebClientConfig/httpcore READ）是噪音：加 `and "aix-python"` 或按 `__tag__:__path__` 甄别

**dispatcher 重试语义**（读时间线必备）：失败重试间隔分钟级，**5 连败后静默放弃不补跑**——同窗口多轮 run 是重试不是多张单；「后续轮成功」不能证明问题单自愈（单据号不落日志，归属无法确认）；工单隔天仍卡单 ≈ 重试已耗尽。

**v2 observations 读数**：`fields` 规范、分页、model 字段缺失、失败 run 部分摄入、
GENERATION output 结构、媒体占位符等读数口径统一见 `references/langfuse-access.md` 第 3 节（与 ai-audit 技能共通）。

## SLS project/logstore 发现

Claude 读 clue.md 的 `环境` 字段 → 调 slser skill 列项目/logstore（动态发现，不预设环境→资源映射）→ AskUserQuestion 让用户选。若 clue.md 没环境字段，直接问用户。

AI 链路已知映射（动态发现的前提下的捷径，2026-10-16 验证）：
- **PROD AI 审核链**：project=`maycur-ai`，logstore=`ai-prod`（aix-python + ai-dispatcher 日志都在这里；**独立版租户同样全量在册**，见前置 gate）
- 共享 Langfuse：实例与项目矩阵的**唯一权威**见 `references/langfuse-access.md` 第 1 节（凭据 `~/.langfuse/credentials.json`；明细只走 v2 observations，见路径 A ①）
- 已知死路：ai-audit **TS 链**在 maycur-ai 各 logstore 均无日志（SLS 只有 aix-py 链）

## collect_logs.py 调用

**编排模式**（bug-killer 调度，读 clue.md）：

```bash
python <skill-dir>/scripts/collect_logs.py \
  --clue <bug_dir>/clue/clue.md \
  --langfuse-result <tmp>/langfuse_raw.json \
  --sls-result <tmp>/sls_raw.json \
  --output-dir <bug_dir>/logs
```

**独立模式**（用户单独调用，直接给查询条件）：

```bash
python <skill-dir>/scripts/collect_logs.py \
  --conditions '{"trace_id":"","ent_code":"EC1","bill_no":"BX1","env":"prod","keywords":["NPE"],"time_window":{"from":"...","to":"..."}}' \
  --sls-result <tmp>/sls_raw.json \
  --output-dir ./logs
```

`--langfuse-result` / `--sls-result` 都可选（某路径无数据时省略，raw_data 自动为空）。

## 执行流程

1. 探测 `{bug_dir}/clue/clue.md`：
   - 存在 → 编排模式
   - 不存在 → 独立模式（AskUserQuestion 收集 traceId/entCode/环境/时间窗/异常关键字）
2. 编排模式下先看 clue.md「工单历史线索」节：自带可复核证据 → 考虑**验证模式**（见上节）；同时提取 ID 映射关系供检索键归一
3. 检索键纪律判定：对每个检索键做键形态分类（对外编号先映射为内部标识）
4. 判断路径：traceId 非空 → 路径 A；traceId 为空 → 路径 B
5. 执行查询（调度 langfuse + slser，结果存临时文件；0 命中走三步验证）
6. 调 collect_logs.py 组装物料
7. 物料生成完毕，流程结束

## 物料产出

两份 JSON，统一 schema：

```json
{
  "query_conditions": {
    "trace_id": "...", "ent_code": "...", "bill_no": "...",
    "env": "...", "keywords": [...],
    "time_window": { "from": "...", "to": "..." }
  },
  "discovered_trace_ids": ["从日志提取的 traceId 去重列表"],
  "row_count": 42,
  "raw_data": [ ... 原始查询结果 ... ]
}
```

- `logs/langfuse-trace.json`：Langfuse trace 数据（discovered_trace_ids 为空，本身按 traceId 查）
- `logs/sls-logs.json`：SLS 日志数据（discovered_trace_ids 从日志内容正则提取）

## 边界

- 不做 clue 信息收集（bug-clue-analyzer 职责）
- 不做代码分析（code-analyzer 职责）
- 不做根因综合（root-cause-analyzer 职责）
- 不做 A/B/C/D 多路径（单一路径）
- collect_logs.py 不调 API（Claude 调度查询）

## 依赖

- **slser**（`sls_query.py`）：SLS 日志查询（query 子命令）
- **Langfuse**（`langfuse_api.py` + v2 REST）：凭据 `~/.langfuse/credentials.json`；实例 langfuse-uat.maycur.com 已升 v4.33，langfuse-cli 不可用——全部口径见 `references/langfuse-access.md`
- **collect_logs.py**（自带脚本）：物料组装
