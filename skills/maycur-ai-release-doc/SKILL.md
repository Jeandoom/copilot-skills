---
name: maycur-ai-release-doc
description: AI组迭代发布文档编写助手（语雀「项目文档→迭代→2026」下"月-期"格式，如 9-1）。当用户说"AI组要发X-X了""写X-X发布文档/发版说明""拉一下本期发版内容""更新迭代发布文档"等时使用。流程：Teambition 迭代取数 → 仓库 release 分支交叉核对 → 独立审核项目排除 → 草稿+疑问清单与用户确认 → 按用户选择自动发布语雀或导出 markdown 手动导入。
---

# maycur-ai-release-doc — AI 组迭代发布文档编写

为 AI 组编写迭代发布文档（语雀知识库 `otv8ou/project_doc` → 目录「迭代」→「2026」，文档名 `月-期`，如 9-1）。核心理念：**TB 任务清单只是线索，仓库 release 分支的 diff 才是真实发布内容**；两者交叉核对后出草稿，有疑问先问用户，最后由用户决定交付方式。

## 输入

- 迭代期号：如 `9-1` / `9-2`（对应 TB 迭代名 `2026-09-1`、发布分支 `release-202609-1`、2025 年及以前为 `release-YYYYMM-期` 老格式需注意）。
- 用户未指明期号时，先读语雀 TOC「迭代→2026」下最新一期（排序最新在上），下一期按月-期递推；拿不准就问。

## 流程总览（四阶段，两个用户闸口）

```
阶段1 取数（TB + 语雀历史模板 + git 分支，可并行）
阶段2 交叉核对与排除 → 产出"发版内容清单"
阶段3 写草稿 + 疑问清单 → 【闸口1】用户确认/修改（可多轮）
阶段4 定稿 → 【闸口2】交付方式二选一：A 自动发布语雀 / B 导出 markdown 手动导入
```

**不允许**跳过闸口1 直接定稿，**不允许**未经闸口2 确认就调语雀写接口。

---

## 阶段 1：取数

三路信息并行收集：

### 1a. Teambition 迭代任务（辅助线索）

用 `scripts/tb_call.py`（位于本 skill 目录下；JSON-RPC 直调 teambition MCP，userToken 在 `E:\bug-fix\mcp.json`，长期有效）：

```bash
cd <工作目录>   # tb_call.py 在本 skill 的 scripts/ 下
python scripts/tb_call.py call SearchSprintsV3 '{"projectId":"6749870f9233fb1cfce5e142","pageSize":30}'   # 找迭代名→sprintId
python scripts/tb_call.py call SearchTasksByTQLV2 '{"tql":"projectId = \"6749870f9233fb1cfce5e142\" AND sprintId = \"<sprintId>\"","pageSize":100}'   # 只回任务ID数组
python scripts/tb_call.py call QueryTaskV3 '{"taskId":"<id>"}'        # 逐个取详情
```

- QueryTaskV3 返回 `result[0]`：`uniqueId`（拼成 AI-xxx）、`content`（标题）、`note`（需求背景/内容，判断归属的关键）、`tfsId`（状态）。
- 状态映射：`SearchTaskflowStatusesV3` 参数 `{"projectId":"6749870f9233fb1cfce5e142","tfIds":"6749870f8d71dd42e4a46740"}`；关注 待处理/开发中/测试中/待发布/已完成。
- **TB 状态经常滞后**（已开发完还挂"待处理"），只作参考，不作取舍依据。

### 1b. 语雀历史模板

凭证在 `~/.claude/credentials.env`（`YUQUE_TOKEN`、`YUQUE_BASE_URL`）。下载最近 2-3 期发布文档确认当前模板是否有演变：

```
GET /api/v2/repos/otv8ou/project_doc/toc                      # 目录，定位「迭代→2026」子节点
GET /api/v2/repos/otv8ou/project_doc/docs/<doc_slug>          # 上一期文档（body 即模板）
```

注意 Windows Git Bash 下 Python 不识别 `/tmp`，临时文件用 `C:/Users/admin/` 下的路径。

### 1c. 仓库 release 分支核对（**发布内容的最终依据**）

| 代号 | 仓库 (jihulab `maycur/maycur-llm/`) | 检查点 |
|------|------|------|
| AIP | aix-py | `git log origin/master..origin/release-YYYYMM-期`，另看 `app/core/configs/config.py` diff（Apollo 模型配置）和 `app/graphs/*/prompt_in_the_langfuse/` diff（Langfuse 提示词新增/调整清单） |
| AIR | ai-rag | 同上；**常见坑**：release 分支可能落后 master（缺 hotfix）且无新提交 → 判"无改动不发版" |
| ADP | ai-dispatcher | 同上 |
| AAB | maycur-agentic-base | 同上；新增 MCP 工具看 `src/skills/` diff 里的 `title:` |
| AXP | maycur-aix-app | 同上 |
| AIV | maycur-voice-gateway | 同上；配置看 `pipecat_gateway/core/configs/config.py` |
| — | maycur-mcp-server | 同上 |
| — | chat-frontend（前端，jihulab 同组） | **main/master 分支陈旧不可用**，diff 基准用上一期 release 分支（`compare?from=release-YYYYMM-上期&to=release-YYYYMM-本期`） |

本地产物：仓库在 `D:\code\maycur-ai-platform\`，jihulab 走 PAT（`JH_TOKEN`），远端 URL 不带 token；克隆/比对命令见记忆 `maycur-llm-repos-cloned`。无本地克隆时用 GitLab API `compare` 接口替代。

**三个必查的坑**：

1. **hotfix 已上线**：release 分支里可能包含已随 hotfix 进 master 的修复（用 `git merge-base --is-ancestor <commit> origin/master` 逐个甄别），已上线的不再列入本期"新增"。
2. **跨迭代修复**：下期任务（如 9-2 的 bug）修复已随本期分支发布 → 照列，但标注"任务归X期"。
3. **提示词命名空间**：从 prompt 文件在仓库中的目录推导（如 `app/graphs/expense_filler_agent/prompt_in_the_langfuse/` → Langfuse `expense_filler_agent/` 前缀）。

---

## 阶段 2：交叉核对与排除

对 TB 迭代任务逐个分类，产出《发版内容清单》（模块、AI-xxx、一句话描述、涉及仓库、状态证据）：

1. **独立审核项目 → 必须排除**：需求落在 maycur-ai-audit / ai-audit-server（AAS，可验证：该仓库按周独立发布 `release/2026MMDD`，如 20261015）。典型特征：审核平台页面/账号/元数据/配置下放/评分节点/webhook 审批结果/openAPI 报错结构等。这些任务即使挂在 AI小组迭代里也不进本文档。拿不准时列入疑问清单问用户。
2. **未到发布状态**：设计中/进行中Demo/待评审的任务不进"新增"，在草稿"备注"节列明（该节发布时删除）。
3. **已随 hotfix 上线**：见阶段 1c 坑 1，不重复发布，备注说明。
4. **无 TB 单的工程修复**：release 分支上有、TB 没单的，归并为一行"工程修复（无TB单）"。

---

## 阶段 3：草稿 + 疑问清单【闸口 1】

### 文档模板（沿用语雀历史期，勿自创结构）

```markdown
## 分支：
release-YYYYMM-期

## 新增:
+ AI-xxx:【模块】一句话描述（从 note+commits 提炼，用户视角可读）
+ AI-xxx:【模块】…

## 需要发版的服务
+ [AIP - aix-py](https://ops.maycur.com/projects/AIP)
+ AAB - maycur-agentic-base（如新增 MCP 工具，标注需与 AIX-PY 同步上线）
+ AIV
（无需发版的仓库在引用块中注明原因）

### 前端项目
+ chat-frontend

## 配置:
### Apollo
+ AIR
```yaml（无改动则空）
```
+ AIX-PY
```yaml
# 新增 key / 默认值变更 分开写，变更注明旧值；均有默认值的注明"可不加"
```

### GetWay
```json
```
### BOSS
### ADP
```json
```
### AXP
```json
```
### AIV
```json
```
### AAS
```plain
```

### 提示词（Langfuse-Prompt Manager）
+ <命名空间>/ 新增（N个）：…、…
+ <命名空间>/ 调整（N个）：…、…

## 外部风险分析
+ 模型默认值切换、鉴权参数变更、服务依赖上线顺序、分支落后需先合 master 等（结合本期实际，无则留空）
```

### 疑问清单（草稿之后、定稿之前，必须向用户提出）

按本期实际情况挑选，**不要**拿空问题凑数：

- 归属存疑的任务（疑似独立审核项目但无法从仓库验证的）；
- 某仓库是否发版（如 release 分支存在但无改动 / 落后 master）；
- 服务上线顺序与依赖（如 AAB 新增工具 vs AIX-PY 引用）；
- 前端项目范围（哪些前端仓库需要发，无法从后端 diff 推断时）；
- 配置默认值是否全环境生效、Apollo 旧值是否需要清理；
- TB 状态与实际不符的任务（提醒用户更新）；
- 外部风险项的取舍。

草稿写到本地 `release-YYYYMM-期-发布文档草稿.md`，把草稿全文+疑问清单一起给用户，等修改意见，改到用户认可为止。

---

## 阶段 4：交付【闸口 2】

用户认可定稿后，问交付方式（二选一）：

**A. 自动发布语雀**：发布前展示计划（知识库 `otv8ou/project_doc`、标题 `X-期`、目录位置「迭代→2026」首位），确认后执行：

1. 创建文档：`POST /api/v2/repos/58795162/docs`，body `{"title":"X-期","body":"<markdown全文>","format":"markdown","public":0}`（注意先去掉草稿里的标题行、引用块和"备注"节）。
2. 挂目录：`PUT /api/v2/repos/58795162/toc`，body `{"action":"prependNode","action_mode":"child","target_uuid":"<「2026」节点uuid>","type":"DOC","doc_id":<新doc_id>}`。官方 openapi-metadata 无此端点；**不要**用 GET toc 返回的双链表字段手拼全量目录。
3. 验证：重新 GET toc 确认位置（最新期在 8-1/上期之前）、GET 文档确认章节齐全；旧节点必须全部保留。

**B. 导出 markdown 手动导入**：生成 `release-YYYYMM-期-发布文档.md`（同定稿内容），告知用户语雀导入入口，不调任何写接口。

禁令（沿自 yuquer）：不删除任何语雀文档/目录节点；token 不打印、不写进产出物。

---

## 速查

- TB：项目「AI小组」`6749870f9233fb1cfce5e142`（AI-xxx）；「AI审核平台」`6a1ebfbfcfcd439e91b145e4`（CIZR-xxx，独立审核项目，排除）。
- 语雀：book_id `58795162`；「迭代」doc url `vqivqsf3rp53g2nw`；「2026」uuid 常见为 `1X6MlXyczjqFUF6Z`（以 GET toc 实时为准）。
- 历史期文档 slug：8-1 `iqme12le6cule5x4`、7-2 `rxe6pw1nfy8mhzfq`、7-1 `kis7n09pzqllgsg1`。
- 首个实证案例：2026-10-14 发布 9-1（doc_id 288202840，slug `ie6z8ct9g404398i`）。
