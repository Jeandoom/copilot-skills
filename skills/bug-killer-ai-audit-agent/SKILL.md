---
name: bug-killer-ai-audit-agent
description: ai-audit（maycur-ai-audit）审核 agent 执行问题专项分析 — 给定 Langfuse traceId，按固定节点链（清洗→字段选择→取值→附件解析→审核→评分→汇总）逐层取证，判定元数据配置/业务数据/节点取值三类问题，内置已知误判模式库（字段选择误选、附件解析空转等）与本地代码交叉验证路径。触发词：ai-audit、审核 trace、审核 agent、字段没取到、字段值不对、规则误判、误驳回、CF 字段、行程单附件、REJECT 分析、审核结果不对。
---

# bug-killer-ai-audit-agent — ai-audit 审核 agent 执行专项分析

针对 **ai-audit 项目**（Langfuse 项目 `ai-audit`，发送方 = maycur-ai-audit TS monorepo）的审核 agent 执行问题做专项根因分析。输入一个 Langfuse traceId + 现象描述，按本 skill 固化的节点链知识、取数方法和误判模式库直接分析，**不走 bug-killer 的通用 4-analyzer 编排**（本 skill 是该链路的项目专家版，单 skill 端到端产出报告）。分析完成后用户显式说"修复"时，修复阶段交回 bug-killer 修复链路（code-manager + code-dever）。

## 环境事实（硬编码，勿再探测）

| 事项 | 事实 |
|------|------|
| Langfuse 取数口径 | **权威见 `maycur-ai-log-analyzer/references/langfuse-access.md`**（同库部署；实例与项目矩阵、双实例并行期双查规则以该文件第 1 节为准）。速查：v4.33 events_only，v1/langfuse-cli 全 404；唯一取数路径 `GET /api/public/v2/observations?traceId=...&fields=core,basic,io,usage,metadata`（`fields=io` 必带）；分页 `meta.cursor` 续页（**page 参数无效**，10-16 实测） |
| 凭据 | `~/.langfuse/credentials.json` 的 `projects/ai-audit`（pk 前缀 `pk-lf-37114698`）。⚠️ `credentials_cli.py env langfuse` 默认导出的是 **aix-py**（pk-lf-9b265621），别用错项目 |
| model 字段 | v2 observations **不返回 model**（modelId 恒 null）；确认模型名看 metadata 的 `ls_model_name`，或 v2 metrics 的 `providedModelName` 维度 |
| SLS | **ai-audit TS 链无日志**（maycur-ai 各 logstore 均无），不要为 TS 链查 SLS。但 **aix-py 链的 PROD 日志在 `maycur-ai/ai-prod`**（`aix-python/app.log` + `ai-dispatcher`，按单据号直查可得 entCode/customRuleCodes/节点事件/`br.traceId`，2026-10-16 验证）——共享云单据先查它判断走的哪条链 |
| 代码仓库 | 本地克隆 `E:\gitRepositories\maycur-ai\maycur-ai-audit`（TypeScript pnpm monorepo）；搜索用 `git grep <词> origin/main`，不要用 GNU grep --include |
| 部署分支 | opser **无** maycur-ai-audit 记录；UAT 走 `release/YYYYMMDD` 分支 → deploy-uat → release tag。代码分析基于 origin/main，在报告中标注版本口径 |
| prompt 版本定位 | observation metadata / promptName 可判断链路版本；字段选择 prompt 当前 `audit/rule-field-evidence`（`local-2026-09-20-parent-label-field-ref-v4`，dense-reference 候选表语法，分组路径带（字段名称：…）父字段中文尾注） |

## 执行流程

```
用户: "bug-killer-ai-audit-agent 查 trace <id>（现象：...）"
  ⓪ 输入：traceId 必需；现象描述可选（缺省 = 全链路体检）。
     无 traceId 时用 pair 子命令按内部标识兜底定位（先过检索键键空间验证，
     对外业务编号不得直查——见 log-analyzer「检索键纪律」节）
  ① 拉 trace：
     python <skill-dir>/scripts/fetch_trace.py --trace-id <id> \
       --out <工作目录>/ai-audit-analysis-<traceId前8>/logs/langfuse-trace.json
     （脚本内置 ai-audit 凭据 + v2 API + cursor 分页 + io 解析 + 节点树打印；
       超 1000 条 observation 自动续页，完整性断言防静默丢页）
     无 traceId 兜底：fetch_trace.py pair --contains <内部标识> [--name <根单元名>] \
       [--days N | --from ISO --to ISO] --out <工作目录>/logs/pair-runs.json
     （输出每轮运行 start/end/耗时/level，与调用方超时阈值比大小定性；
       口径见 langfuse-access.md 第 3 节「运行耗时配对」）
  ② 节点树概览：对照"标准节点链"确认链路完整性与实际形态（缺哪个环节本身就是线索）
  ③ 分层检查（见"分层检查清单"，从数据层往执行层走）
  ④ 已知误判模式匹配（见"误判模式库"）
  ⑤ 代码交叉验证：按结论 git grep origin/main 读对应实现（关键文件见"代码地图"）
  ⑥ 输出报告 reports/analysis-report.md（结构见"报告格式"）
```

## 标准节点链（UAT 实测形态）

```
adapter-data-cleaning-agent（根 SPAN，清洗）
├─ 数据清洗执行
│  ├─ 数据清洗前原始单据 JSON          ← 原始业务数据（判定"业务数据是否正确提供"的第一手证据）
│  ├─ 数据清洗并发分块 → 分块 #i/N → 数据清洗模型/字段选择(GENERATION) + maycur_clean_fields(TOOL)
└─ audit-task-agent（审核主 SPAN；input = 单据+字段定义+pretranslatedFieldLabels+全字段预取+规则 大聚合）
   ├─ 专业数据获取（专业术语召回Embedding + 向量检索）
   ├─ 规则审核批处理节点
   │  ├─ 批量规则取证节点(GENERATION)   ← LLM 字段选择：output=每条规则的 fieldRefs 数字
   │  └─ 规则:N ×N
   │     ├─ 代码字段取值节点            ← 按 fieldRefs→key 精确展开值（代码环节，无 LLM）
   │     ├─ 规则审核节点(GENERATION)    ← 判 PASS/FAIL + evidence（fileEvidence 在这里进 prompt）
   │     └─ 规则评分节点(GENERATION)
   └─ 审核结果汇总节点(GENERATION)      ← ai_decision + 汇总口径推理
```

## 分层检查清单（自上而下，先数据后执行）

| 层 | 看什么 | 判定 |
|----|--------|------|
| A. 业务数据 | 「数据清洗前原始单据 JSON」及 audit-task-agent input 中目标字段的实际值 | 字段无值/类型异常 → 数据问题，到此为止；有值 → 往下 |
| B. 元数据 | ① 表单字段定义（type/name/source，如 AttachInput）；② pretranslatedFieldLabels 的中文名；③ 批量规则取证 input 候选表里有无该字段条目 | 三者齐备 = 元数据无缺失；但**齐备≠被消费**，继续看 C |
| C. 字段选择 | 批量规则取证 GENERATION 的 output fieldRefs ↔ 规则文本引用的字段名 | 用候选表把 fieldRefs 还原成 key，核对是否覆盖规则需要的字段（**最高频故障层**） |
| D. 取值 | 「代码字段取值节点」output 的 `sufficient/unmatchedFieldKeys/reason` + 各字段 value | sufficient=false → key 未知；value=[] 对照 A 层数据事实判断"真没值"还是"key 层级错" |
| E. 附件解析 | 规则需要校验文件内容时，trace 里**有无**解析节点（file 链路 span）+ 审核节点 prompt 里有无 fileEvidence | 无解析节点且命中字段无 URL → 解析空转（通常是 C 层选错的连锁） |
| F. 审核/评分 | 规则审核节点 evidence/reason/calculationProcess、评分节点输出 | 证据引用的 fieldRef 是否与实际字段值矛盾 |
| G. 汇总 | 汇总 prompt 的策略口径（summaryMode）vs rawText 推理 | rawText 出现"应通过…但…故不通过"式自我矛盾 = 汇总口径误判 |

## 已知误判模式库（案例沉淀）

| # | 模式 | 特征 | 判定/排除方法 |
|---|------|------|--------------|
| 1 | **字段选择误选**（CF120 案例，2026-09-20） | 规则文本用**中文名**引用单据级自定义字段（CF\*）；候选表只有业务码路径+叶子通用标签，父字段中文名（pretranslatedFieldLabels）未注入该 prompt；fieldGlossary=null | fieldRefs 还原后缺目标字段，且选中了路径语义相似的其它字段（如单据级附件↔明细级 `expenseList[*].attachments[*]`） |
| 2 | **取值空但数据有值** | 取值 output value=[]，而 audit-task-agent input 预取同业务字段有值 | 对照 key 层级：值在单据级 `customObject.CFxxx`，取的却是 `expenseList[*].customObject.CFxxx`/明细级附件 → 层级错配 |
| 3 | **附件解析空转** | 规则要求校验文件内容（行程单"车型"栏位等），trace 无解析节点，审核 evidence 称"文件为空/无法校验内容" | `enrichRuleFileEvidence` 只处理命中字段（rule-workflow.ts），字段选错→空数组→解析整段跳过；先修 C 层再看 |
| 4 | **pdfUrl 误区** | 怀疑 `pdfUrl=null` 导致附件解析失败 | `isFileUrl` 按 URL **pathname** 匹配扩展名，OSS 签名 URL（`...pdf?x-oss-signature=...`）可通过；url 可用即非阻断 |
| 5 | **空数组≠bug** | 明细级 `attachments=None`、明细级 `customObject={}` 取出 [] | 这是数据事实。区分"没值"（数据）与"没取到"（执行），A 层定数据、C/D 层定执行 |
| 6 | **汇总口径矛盾** | 中低风险 FAIL 但整体 REJECT；rawText 里"应通过…但…故不通过" | 汇总 prompt 的任务结果汇总规则（ALL_PASS/NO_HIGH_RISK/ANY_PASS）与模型推理冲突；属 prompt/口径问题非取值问题 |
| 7 | **清洗丢字段** | A 层原始单据有值，分块/字段选择样本中消失 | 对比「数据清洗前原始单据 JSON」与「分块 #i」的样本列表；查 adapter 清洗规则 |
| 8 | **模型不可见** | 想确认某 GENERATION 用的模型 | v2 API 无 model 字段：看 metadata `ls_model_name`/`@langchain/*` 版本判服务，或 v2 metrics `providedModelName` |
| 9 | **图片 chip 显示 JPEG/PNG + Failed to load media**（2026-09-20 案例） | 多模态解析节点 GENERATION input 的 `image_url.url` 只显示 MIME 徽标 | **非链路 bug**：业务侧发的是 base64 data URI（multimodal-provider.ts `downloadImageAsDataUrl`），Langfuse 摄入抽成 media 资产、原位置只留 `@@@langfuseMedia:...@@@` 占位符；「加载失败」= 实例媒体未落 blob（`GET /api/public/media/{id}` 404 `Media not yet uploaded`，2026-09-20 trace 12/12 全中，实例侧 LANGFUSE_S3_MEDIA_* 待修）。对模型无影响，回看图片走 OSS URL |
| 10 | **AIR 解析缓存污染**（2026-09-20 沉淀） | 解析内容与单据实物牛头不对马嘴 | 先下载签名 URL 核对实物；不符即 AIR `/parsing/sync` 按 OSS key 的缓存被污染，非审核链问题 |
| 11 | **对外编号直查技术系统日志恒 0 = 键空间错误**（2026-11-10 FB-144285 案例） | 工单业务单号（对外编号）在 AI 侧日志/trace 全窗 0 命中，误判为「任务从未进入 AI 平台」 | 先做键空间验证：对外编号经映射转系统内部标识再查；配合对照实验（同类正常单可查到=键错）。详见 log-analyzer「检索键纪律」 |
| 12 | **调用方同步超时 < 被调方最短处理耗时 = 结构性错配**（2026-11-10 FB-144285 案例） | 重试全灭、每次 costTime 咬死超时阈值、对侧（trace）存在完整成功的运行但晚于调用方放弃时刻 | 与「平台宕机/偶发慢」区分：按运行根单元配对耗时与阈值比大小（references 第 3 节「运行耗时配对」）；错配的解法是调阈值/切异步，不是查「为什么慢」 |

## 代码地图（按层查实现）

| 层 | 文件（origin/main） |
|----|---------------------|
| C 字段选择 | `apps/worker/src/model/node-prompt-builder.ts`（renderCompactRuleFieldReferences：候选表标签=叶子 label，父路径不带中文名；注入清单无 pretranslatedFieldLabels）、`packages/prompts/src/audit/rule-field-evidence.ts`、`apps/worker/src/audit/rule-audit-batch-workflow.ts`（fieldKeysByRef=translatedFieldIndex 全集） |
| D 取值 | `apps/worker/src/audit/rule-field-evidence.ts`（resolveRuleFieldEvidence） |
| E 附件解析 | `apps/worker/src/audit/rule-workflow.ts`（collectFieldFileUrlEntries/enrichRuleFileEvidence，只处理命中字段）、`apps/worker/src/file/file-url-preprocessor.ts`（isFileUrl 按 pathname） |
| 字段索引/标签 | `apps/worker/src/audit/translated-field-index.ts`（叶子 label 来自 documentLabels）；pretranslatedFieldLabels 由 adapter `apps/adapter/src/maycurUltimate/services/webhook-callout-service.ts` 解析、`apps/worker/src/audit/audit-task-workflow.ts` 传入 context |
| G 汇总 | `apps/worker/src/model/node-prompt-builder.ts`（summaryModeDescription） |
| 审核工作流入口 | `apps/worker/src/audit/audit-task-workflow.ts`、`context-builder.ts` |

## 免发版纠偏手段（写入报告的"临时方案"候选）

给场景配置 `strategyVersion.fieldGlossary`（中文名 → 业务码路径映射），经 `fieldGlossarySection` 直接进入字段选择 prompt，可立即纠正 C 层误选；用同单据重跑验证。

## 报告格式（reports/analysis-report.md）

```markdown
# ai-audit 审核 agent 执行分析：<现象一句话>
- traceId / 单据号 / entCode / 场景 / 时间窗 / 节点数
## 结论摘要（根因一句话 + 置信度）
## 三问回答
| 元数据配置 | ✅/❌ + 证据 |  ← 定义、标签、候选表条目是否齐备且被消费
| 业务数据   | ✅/❌ + 证据 |  ← 目标字段原始值、预取值
| 节点取值   | ✅/❌ + 证据 |  ← 命中层（C~G）与具体节点
## 根因链（[环节] 描述 ← 依据：节点 id / file:line）
## 证据矩阵（命中的误判模式 + 三态标注）
## 解决方案（临时：fieldGlossary/人工复核；根治：改动位置+影响+风险+测试）
## 物料（logs/langfuse-trace.json 相对链接）
```

## 边界

- 只分析 ai-audit 项目的审核执行链；**接入前先做执行变体分流判定**（见 code-analyzer SKILL.md「执行变体分流」）——确认故障属于本链再进入，其它链（如同步 BLOCKING 走 aix-py Python 链的调用）不适用本 skill 的节点链知识，转对应链路的排查路径
- 不改代码、不提交 MR（用户说"修复"时交回 bug-killer 修复链路）
- 不维护全局状态；单次调用 = 单个 trace 的完整分析
- 误判模式库是"已见过的坑"，匹配不上时仍按分层检查清单从 A 层走，不强行套模式

## 平台适配注记（donger 沙箱运行时；与上文冲突处以本节为准）

1. **凭据**：donger 平台沙箱无 `~/.langfuse/credentials.json`。平台凭证 `langfuse-ai-audit`（ai-audit 项目，判别标识 pk 前缀 `pk-lf-37114698`）与 `langfuse-aix-py`（aix-py 项目）以环境变量注入沙箱（变量名以实际注入为准，形如 `*PUBLIC_KEY*`/`*SECRET_KEY*`，host 优先取凭证携带值）。首次使用时用 `langfuser-data-analyzer/scripts/langfuse_client.py creds-set` 把值落盘到 `~/.langfuse/credentials.json`，落盘后 `fetch_trace.py` 与 `langfuse_client.py` 两脚本通用；沙箱 home 不持久则每会话首用重复落盘。密钥不回显、不落仓。
2. **代码仓库**：无 `E:\` 本地克隆。运行环境已绑定平台仓 `maycur-ai-audit`（jihulab，工作区内）或可用 gitlaber 按需查码；`git grep <词> origin/main` 口径不变。
3. **权威参考文件**：`maycur-ai-log-analyzer/references/langfuse-access.md` 若不在工作区可直接读取，以「环境事实」表速查行 + 本注记为准执行，不阻塞。
4. **产物路径**：`<工作目录>` 一律用当前会话工作区相对路径。
