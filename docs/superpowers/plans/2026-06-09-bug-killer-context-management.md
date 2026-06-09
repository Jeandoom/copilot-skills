# Bug-Killer 上下文管理增强 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 bug-killer skill 增加独立上下文目录管理，支持环境自动推断、代码拉取、证据保存和结构化报告生成。

**Architecture:** 新增 `context-manager` 子 skill 管理每个 bug 的上下文生命周期（目录创建→环境确认→代码拉取→证据保存→报告生成）。编排器在 8 步流程中调用 context-manager 和 bug-analyzer 协作完成。每个 bug 在当前工作目录的 `bugs/` 下有独立文件夹，支持断点续查。

**Tech Stack:** Claude Code Skills (SKILL.md), Bash (git clone/pull), JSON (context.json)

---

## File Structure

| 操作 | 文件 | 说明 |
|------|------|------|
| 新增 | `.claude/skills/bug-killer/SKILL.md` | 编排器（重写，原 bug-fixer 目录已不存在此文件） |
| 新增 | `.claude/skills/bug-killer/context-manager/SKILL.md` | 上下文生命周期管理 |
| 新增 | `.claude/skills/bug-killer/bug-analyzer/SKILL.md` | 分析器（从原 bug-analyzer 迁移并增强） |
| 新增 | `.claude/skills/bug-killer/bug-fix/SKILL.md` | 修复器占位 |
| 删除 | `.claude/skills/bug-fixer/` | 旧版整个目录删除（已由 bug-killer 替代） |

> 注意：bug-killer 目录可能已存在旧版文件（来自 2026-06-07 的重构），需先清理再创建新文件。

---

### Task 1: 清理旧版 bug-fixer 并创建 bug-killer 目录结构

**Files:**
- 删除: `.claude/skills/bug-fixer/` (整个目录)
- 创建: `.claude/skills/bug-killer/` 目录

- [ ] **Step 1: 删除旧版 bug-fixer 目录**

```bash
rm -rf .claude/skills/bug-fixer
```

- [ ] **Step 2: 创建 bug-killer 目录结构**

```bash
mkdir -p .claude/skills/bug-killer/context-manager
mkdir -p .claude/skills/bug-killer/bug-analyzer
mkdir -p .claude/skills/bug-killer/bug-fix
```

- [ ] **Step 3: 验证目录结构**

```bash
find .claude/skills/bug-killer -type d
```

Expected:
```
.claude/skills/bug-killer
.claude/skills/bug-killer/context-manager
.claude/skills/bug-killer/bug-analyzer
.claude/skills/bug-killer/bug-fix
```

- [ ] **Step 4: Commit**

```bash
git add -A .claude/skills/
git commit -m "chore: remove old bug-fixer, create bug-killer directory structure"
```

---

### Task 2: 创建 context-manager 子 skill

**Files:**
- 创建: `.claude/skills/bug-killer/context-manager/SKILL.md`

- [ ] **Step 1: 创建 context-manager SKILL.md**

```markdown
---
name: bug-killer/context-manager
description: Bug 上下文生命周期管理 — 创建 bug 工作目录、管理环境信息、拉取代码、保存证据、生成报告。由 bug-killer 编排器在各阶段调用。
---

# Context Manager（上下文管理器）

管理单个 bug 的完整上下文生命周期：目录创建、环境确认、代码拉取、证据保存、报告生成、状态追踪。

## 触发条件

- 由 `bug-killer` 编排器在分析流程中调用
- 用户要求恢复已有 bug 上下文（断点续查）

## 目录约定

每个 bug 在当前工作目录的 `bugs/` 下有独立文件夹：

```
bugs/
└── bug-{yyyyMMdd}-{问题简述}/
    ├── context.json                  # 上下文元数据
    ├── 01-问题分析报告.md             # 分析阶段产出
    ├── 02-修复报告.md                 # 修复阶段产出（如有）
    ├── evidence/                     # 证据文件
    │   ├── langfuse-trace-xxx.json
    │   └── sls-logs-xxx.json
    └── repos/                        # 拉取的代码仓库
        └── {project-name}/
```

**命名规则**：`bug-{yyyyMMdd}-{简述}`，简述从用户描述提取关键词，英文小写+短横线，限 30 字符。

## 前置条件

- `git` 可用（用于代码拉取）
- `opser` skill 可用（用于查询线上部署信息，可选）

## 流程接口

以下操作由编排器按需调用，非独立触发。

---

### 操作 1：create_context(description)

**作用**：创建 bug 工作目录和初始 context.json。

**执行步骤**：

1. 从用户描述中提取关键词生成目录名（英文小写+短横线，限 30 字符）
2. 检查 `bugs/` 目录是否存在，不存在则创建
3. 检查目标 bug 目录是否已存在：
   - 已存在 → 读取 context.json，询问用户是恢复上下文还是创建新目录
   - 不存在 → 创建目录 + evidence/ + repos/ 子目录
4. 写入初始 context.json：

```json
{
  "id": "bug-20260609-xxx",
  "created_at": "2026-06-09T10:30:00+08:00",
  "description": "用户描述的问题",
  "projects": [],
  "environment": null,
  "trace_ids": [],
  "status": "created",
  "steps_completed": []
}
```

---

### 操作 2：confirm_environment(trace_data)

**作用**：自动推断或确认环境、项目、git 信息，更新 context.json。

**环境自动推断优先级**：

1. Langfuse trace metadata `resourceAttributes.langfuse.environment` → 直接取
2. SLS 日志中的环境标识 → 提取
3. opser 查询部署信息 → 推断项目和分支
4. 以上均无 → 询问用户

**执行步骤**：

1. 如果传入了 trace_data，尝试从 `resourceAttributes.langfuse.environment` 提取环境
2. 如果有环境信息，尝试调用 `opser` 查询该环境部署的项目、分支信息
3. 如果 opser 不可用或无法推断，使用 AskUserQuestion 向用户确认以下信息：
   - 涉及的项目名称
   - 环境（PROD/UAT/SIT/DEV）
   - 每个项目的 Git 仓库地址和分支
4. 将确认后的信息更新到 context.json 的 `projects`、`environment` 字段
5. 将步骤 `env` 添加到 `steps_completed`

**项目信息格式**：

```json
{
  "name": "aix-py",
  "repo_url": "https://jihulab.com/maycur/aix-py.git",
  "branch": "release/2.5.0",
  "commit": "",
  "local_path": "repos/aix-py"
}
```

---

### 操作 3：fetch_repos()

**作用**：根据 context.json 中的 projects 信息拉取代码到 repos/。

**执行步骤**：

1. 读取 context.json 中的 projects 列表
2. 对每个 project：
   - 检查 `repos/{project.name}` 是否已存在
   - 已存在 → 执行 `git pull` 更新
   - 不存在 → 执行 `git clone --branch {branch} {repo_url} repos/{project.name}`
3. 克隆完成后记录当前 commit hash 到 `project.commit`
4. 如果 codegraph 可用，对 repos/ 下的项目执行 `codegraph init`
5. 将步骤 `fetch` 添加到 `steps_completed`
6. 更新 context.json

**clone 命令模板**：

```bash
git clone --branch {branch} --depth 50 {repo_url} bugs/{bug_id}/repos/{project_name}
```

> 使用 `--depth 50` 浅克隆节省时间，如需完整历史再 `git fetch --unshallow`。

**拉取失败的错误处理**：

- 仓库不存在 → 询问用户确认 repo_url
- 分支不存在 → 询问用户确认 branch 或选择默认分支
- 网络问题 → 提示用户检查网络，可跳过此步骤用 gitlaber 远程查看

---

### 操作 4：save_evidence(source, data, filename)

**作用**：保存证据文件到 evidence/ 目录。

**执行步骤**：

1. 确保 evidence/ 目录存在
2. 如果 data 是 dict/list，用 `json.dumps(data, ensure_ascii=False, indent=2)` 序列化
3. 如果 data 是 str，直接写入
4. 写入到 `evidence/{filename}`
5. 打印保存路径确认

**文件命名建议**：
- Langfuse trace → `langfuse-trace-{trace_id}.json`
- SLS 日志 → `sls-logs-{service}-{date}.json`
- 堆栈信息 → `stacktrace-{timestamp}.txt`

---

### 操作 5：generate_report(type, analysis_data)

**作用**：根据分析数据生成结构化报告文件。

**type 参数**：
- `"analysis"` → 生成 `01-问题分析报告.md`
- `"fix"` → 生成 `02-修复报告.md`

**analysis_data 必须包含的字段（analysis 类型）**：

| 字段 | 说明 |
|------|------|
| `phenomenon` | 问题现象描述 |
| `discovered_at` | 发现时间 |
| `reporter` | 报告来源 |
| `trace_evidence` | Langfuse trace 证据（可选） |
| `sls_evidence` | SLS 日志证据（可选） |
| `other_evidence` | 其他证据（可选） |
| `root_cause_file` | 根因文件路径 |
| `root_cause_function` | 根因函数名 |
| `root_cause_project` | 根因所在项目 |
| `root_cause_chain` | 根因链（列表） |
| `data_flow` | 数据流描述 |
| `solutions` | 解决方案列表，每项含 description/impact/risk/code_changes |
| `confidence_level` | 高/中/低 |
| `confidence_reason` | 置信度理由 |

**analysis_data 必须包含的字段（fix 类型）**：

| 字段 | 说明 |
|------|------|
| `strategy` | 修复策略描述 |
| `code_changes` | 代码变更列表，每项含 file/lines/description/diff |
| `test_suggestions` | 测试建议列表 |
| `verification_steps` | 验证步骤列表 |
| `regression_risk` | 回归风险描述 |
| `upstream_downstream_impact` | 上下游影响 |
| `deployment_suggestion` | 部署建议 |

**执行步骤**：

1. 读取 context.json 获取环境、项目等信息
2. 根据报告类型选择对应模板
3. 将 context 信息 + analysis_data 填充到模板中
4. 写入到 bug 目录下的对应文件
5. 更新 context.json：
   - analysis → 添加 `analyze` 到 steps_completed
   - fix → status 改为 `fixed`

**01-问题分析报告.md 模板**：

```markdown
# 问题分析报告

> Bug ID: {context.id}
> 生成时间: {timestamp}
> 状态: {context.status}

## 1. 问题概述

- **现象**: {phenomenon}
- **首次发现时间**: {discovered_at}
- **报告人**: {reporter}

## 2. 环境信息

- **环境**: {context.environment}
- **推断来源**: {推断方式说明}

## 3. 涉及项目

| 项目 | Git 仓库 | 分支 | Commit | 本地路径 |
|------|---------|------|--------|---------|
{projects_table_rows}

## 4. 证据

### 4.1 Langfuse Trace
{trace_evidence_section}

### 4.2 服务日志
{sls_evidence_section}

### 4.3 其他证据
{other_evidence_section}

## 5. 根因分析

### 根因位置
- **文件**: `{root_cause_file}`
- **函数**: `{root_cause_function}`
- **项目**: `{root_cause_project}`

### 根因链
{root_cause_chain_numbered}

### 数据流
{data_flow}

## 6. 建议解决方案
{solutions_section}

## 7. 置信度

- **等级**: {confidence_level}
- **理由**: {confidence_reason}
```

**02-修复报告.md 模板**：

```markdown
# 修复报告

> Bug ID: {context.id}
> 生成时间: {timestamp}
> 基于分析报告: 01-问题分析报告.md

## 1. 修复策略

{strategy}

## 2. 代码变更

| 文件 | 行号 | 变更说明 |
|------|------|---------|
{code_changes_table_rows}

### 变更详情

```diff
{code_changes_diff}
```

## 3. 测试验证

### 测试建议
{test_suggestions_numbered}

### 验证步骤
{verification_steps_checklist}

## 4. 风险评估

- **回归风险**: {regression_risk}
- **上下游影响**: {upstream_downstream_impact}

## 5. 部署建议

{deployment_suggestion}
```

---

### 操作 6：update_status(step)

**作用**：更新 context.json 的进度状态。

**执行步骤**：

1. 读取 context.json
2. 将 step 添加到 steps_completed（去重）
3. 根据步骤自动更新 status：
   - `collect` → `collecting`
   - `logs` → `collecting`
   - `env` → `confirming_env`
   - `fetch` → `fetching_code`
   - `analyze` → `analyzing`
   - `report` → `analyzed`
   - `fix` → `fixing`
   - `fix_report` → `fixed`
4. 写回 context.json

**合法 step 值**：`collect`、`logs`、`env`、`fetch`、`analyze`、`report`、`fix`、`fix_report`

---

### 操作 7：resume_context(bug_dir_path)

**作用**：恢复已有 bug 上下文，用于断点续查。

**执行步骤**：

1. 读取指定目录的 context.json
2. 展示已完成步骤和当前状态
3. 根据未完成的步骤，告知用户将从哪里继续
4. 编排器根据 steps_completed 决定后续操作

**续查映射**：

| 已完成步骤 | 断点位置 | 下一步操作 |
|-----------|---------|-----------|
| `[]` | 未开始 | 从步骤 ② 重新开始 |
| `["collect"]` | 信息收集后 | 从步骤 ③ 继续（日志采集） |
| `["collect", "logs"]` | 日志采集后 | 从步骤 ④ 继续（环境确认） |
| `["collect", "logs", "env"]` | 环境确认后 | 从步骤 ⑤ 继续（代码拉取） |
| `["collect", "logs", "env", "fetch"]` | 代码拉取后 | 从步骤 ⑥ 继续（源码分析） |
| `["collect", "logs", "env", "fetch", "analyze"]` | 分析完成 | 从步骤 ⑦ 继续（报告生成） |
| `["collect", "logs", "env", "fetch", "analyze", "report"]` | 报告已生成 | 从步骤 ⑧ 继续（修复） |

## 依赖

- 工具：Bash（git clone/pull）、Write（写文件）、Read（读 context.json）
- 协作 skill：opser（部署信息查询，可选）
- 无前置 skill 依赖（由编排器调用）
```

- [ ] **Step 2: 验证文件创建成功**

```bash
wc -l .claude/skills/bug-killer/context-manager/SKILL.md
```

Expected: 文件存在且行数 > 100

- [ ] **Step 3: Commit**

```bash
git add .claude/skills/bug-killer/context-manager/SKILL.md
git commit -m "feat(bug-killer): add context-manager sub-skill"
```

---

### Task 3: 创建 bug-analyzer 子 skill（从旧版迁移增强）

**Files:**
- 创建: `.claude/skills/bug-killer/bug-analyzer/SKILL.md`

- [ ] **Step 1: 创建 bug-analyzer SKILL.md**

```markdown
---
name: bug-killer/bug-analyzer
description: Bug 分析器 — 集成 slser、langfuser、opser、gitlaber 进行日志采集、trace 串联和源码分析。由 bug-killer 编排器调用。
---

# Bug Analyzer（Bug 分析器）

集成多个可观测性工具进行全链路 Bug 分析：信息收集 → 日志采集 → 源码分析 → 综合结论。

## 触发条件

- 由 `bug-killer` 编排器在分析流程中调用
- 用户要求仅执行分析（不修复）

## 输入

- **必须**：bug 描述（至少包含以下之一）：
  - 错误现象描述
  - traceId / sessionId
  - 错误日志或堆栈信息
- **可选**：bug 上下文目录路径（用于读取 context.json 和本地代码）

## 分析流程（5 阶段）

---

### 阶段 1：信息收集

解析用户输入，提取结构化信息。

**提取目标**：

| 字段 | 来源 |
|------|------|
| 服务名 | 用户描述中的服务关键词 |
| 时间范围 | 用户描述的时间 |
| 错误信息 | 异常消息、错误码 |
| traceId | 直接提供或从描述中提取 |
| sessionId | 直接提供 |
| 堆栈信息 | 直接提供 |
| 环境 | 用户提供或待推断 |

**输出**：结构化的信息收集结果，传递给编排器调用 `context-manager.save_evidence()` 保存原始数据。

---

### 阶段 2：日志采集（traceId 串联）

根据输入特征选择采集路径：

**路径 A：用户提供了 traceId**
- [ ] langfuser: 用 traceId 查 LLM 调用链 → prompt/completion/token/延迟
- [ ] slser: 用同一 traceId 查服务日志 → 请求上下文、错误堆栈
- [ ] 合并两边数据，构建完整请求→LLM调用→响应链路
- [ ] 将 langfuse trace 原始数据交给 context-manager 保存到 evidence/

**路径 B：用户只给了服务名+时间+错误关键词（无 traceId）**
- [ ] slser: 按服务名+时间范围+关键词查服务日志
- [ ] 从 SLS 结果中提取 traceId
- [ ] langfuser: 用该 traceId 查 LLM 调用链
- [ ] 合并数据，保存证据

**路径 C：LLM 问题但无 traceId**
- [ ] langfuser: 按时间+环境查错误 trace
- [ ] 从 langfuser 结果中获取 traceId
- [ ] slser: 用同一 traceId 补查服务日志上下文
- [ ] 合并数据，保存证据

**路径 D：纯代码问题（无日志需求）**
- [ ] 跳过日志采集，直接进阶段 4

---

### 阶段 3：环境确认（由 context-manager 负责）

此阶段由编排器调用 `context-manager.confirm_environment()` 完成，bug-analyzer 不直接处理。

从阶段 2 的 trace 数据中提取环境信息，传递给编排器。

**环境信息提取**：
- Langfuse trace: `trace.metadata.resourceAttributes.langfuse.environment`
- SLS 日志: 日志中的环境标识字段

---

### 阶段 4：源码分析

**代码来源优先级**：

1. **本地 repos/ 目录**（context-manager 已拉取）→ 优先使用
   - 使用 Read 工具读取 bug 目录下 `repos/{project}/` 中的代码
   - 如果 repos/ 下有 codegraph 索引，使用 codegraph 工具分析
   - 路径：`bugs/{bug_id}/repos/{project}/{file_path}`
2. **gitlaber 远程查看** → fallback
   - 根据 context.json 中的 branch 信息查看对应分支代码
   - 适用于 repos/ 不存在或代码拉取失败的情况

**分析步骤**：

1. 从日志/堆栈/trace 中提取关键文件名、函数名、错误消息
2. 在代码中定位出错位置（Read/codegraph_search/Grep）
3. 追踪数据流和调用链（codegraph_trace/codegraph_callees）
4. 理解错误传播路径，确认根因
5. 输出分析结论

**输出格式**（传递给 context-manager.generate_report()）：

```
根因位置: 文件:函数:行号
根因链: 步骤1 → 步骤2 → 最终错误
数据流: 关键变量流转描述
解决方案: 方案列表（含描述/影响/风险/代码变更预估）
置信度: 高/中/低 + 理由
```

---

### 阶段 5：综合结论

汇总所有分析信息，输出结构化结论供 context-manager 生成报告。

**结论字段**：
- `phenomenon`：问题现象
- `discovered_at`：发现时间
- `trace_evidence`：Langfuse trace 摘要
- `sls_evidence`：SLS 日志摘要
- `other_evidence`：其他证据
- `root_cause_file`：根因文件
- `root_cause_function`：根因函数
- `root_cause_project`：根因项目
- `root_cause_chain`：根因链
- `data_flow`：数据流
- `solutions`：解决方案列表
- `confidence_level`：置信度
- `confidence_reason`：置信度理由

## 智能调度规则

| 用户输入特征 | 启用的 Skills | 跳过 |
|-------------|--------------|------|
| "xxx 服务 3 点报错了" | slser + opser + gitlaber/repos | langfuser |
| "LLM 调用超时了，traceId=xxx" | langfuser + opser + gitlaber/repos | slser |
| "这个 API 返回 500，堆栈如下" | gitlaber/repos (+ opser 如提到环境) | slser, langfuser |
| "线上有问题，帮我查" | 询问用户补充信息 | 全部 |
| "traceId=xxx，帮我分析" | slser + langfuser + opser + gitlaber/repos | 无 |

## 依赖

- 数据源 skill：slser、langfuser、opser（均由编排器调度，bug-analyzer 不直接调用）
- 代码分析工具：Read、Grep、codegraph（如可用）
- 前置：由 `bug-killer` 编排器调用
- 协作：`context-manager`（保存证据、生成报告）
```

- [ ] **Step 2: 验证文件创建成功**

```bash
wc -l .claude/skills/bug-killer/bug-analyzer/SKILL.md
```

Expected: 文件存在且行数 > 80

- [ ] **Step 3: Commit**

```bash
git add .claude/skills/bug-killer/bug-analyzer/SKILL.md
git commit -m "feat(bug-killer): add bug-analyzer sub-skill with local repos support"
```

---

### Task 4: 创建 bug-fix 占位子 skill

**Files:**
- 创建: `.claude/skills/bug-killer/bug-fix/SKILL.md`

- [ ] **Step 1: 创建 bug-fix SKILL.md**

```markdown
---
name: bug-killer/bug-fix
description: Bug 修复执行 — 根据分析报告编写修复代码和测试用例。待实现。
---

# Bug Fix（Bug 修复器）

基于分析报告，编写修复代码并生成测试建议。

## 状态

⚠️ **待实现** — 当前仅包含框架。

## 触发条件

- 用户要求修复 bug
- 已完成 bug 分析，准备执行修复
- 用户说"帮我修这个 bug"、"写修复代码"

## 输入

- **必须**：问题分析报告（01-问题分析报告.md）
- **推荐**：bug 上下文目录路径

## 计划流程

1. 读取 01-问题分析报告.md 中的解决方案
2. 在 repos/ 目录下的项目中定位需修改的文件
3. 编写修复代码（使用 Edit 工具）
4. 生成测试建议
5. 调用 context-manager.generate_report("fix", ...) 生成修复报告
6. 输出修复结果

## 输出

修复代码变更 + 测试建议，通过 context-manager 生成 02-修复报告.md。

## 依赖

- 工具：Edit、Write、Bash
- 前置：bug-killer/bug-analyzer（分析报告）
- 协作：bug-killer/context-manager（修复报告生成）
```

- [ ] **Step 2: Commit**

```bash
git add .claude/skills/bug-killer/bug-fix/SKILL.md
git commit -m "feat(bug-killer): add bug-fix placeholder sub-skill"
```

---

### Task 5: 创建 bug-killer 编排器（核心）

**Files:**
- 创建: `.claude/skills/bug-killer/SKILL.md`

- [ ] **Step 1: 创建编排器 SKILL.md**

```markdown
---
name: bug-killer
description: Bug 全链路分析套件 — 集成 langfuser、slser、opser 进行日志采集和源码分析，自动创建上下文目录管理证据和报告。触发词：bug、报错、异常、traceId、排查、根因分析。
---

# Bug Killer（Bug 分析套件）

端到端 Bug 分析编排器，自动创建上下文目录，协调 bug-analyzer 和 context-manager 完成从信息收集到报告生成的全流程。

## 触发条件

- 用户报告 bug、异常、报错、崩溃
- 用户要求排查问题、根因分析、定位缺陷
- 提供了错误日志、堆栈信息、traceId
- 提到"线上报错"、"服务异常"、"LLM 调用失败"

## 输入

- **必须**：bug 描述（现象、错误信息、traceId 等至少一项）
- **可选**：bug 上下文目录路径（断点续查时提供）

## 前置条件

- 以下 skill 至少有一个可用：langfuser、slser
- git 可用（用于代码拉取）

## 编排流程（8 步）

```
用户报告 bug
    │
    ① 解析输入
    │
    ② context-manager: create_context()
    │
    ③ bug-analyzer: 信息收集 + 日志采集
    │
    ④ context-manager: confirm_environment()
    │
    ⑤ context-manager: fetch_repos()
    │
    ⑥ bug-analyzer: 源码分析
    │
    ⑦ context-manager: generate_report("analysis")
    │
    ⑧ bug-fix: 修复（如有）
```

---

### 步骤 ①：解析输入

从用户输入中提取：
- Bug 描述（现象）
- traceId / sessionId
- 错误消息、堆栈信息
- 服务名、时间范围
- 是否有指定的 bug 目录（断点续查）

**判断用户意图**：
- "分析这个 bug" / "帮我查一下" → 仅分析（步骤 ①-⑦）
- "修复这个 bug" → 分析 + 修复（步骤 ①-⑧）
- "继续分析 xxx" + 目录路径 → 断点续查

**断点续查**：
如果用户指定了已有 bug 目录，调用 `context-manager.resume_context(bug_dir_path)` 读取进度，从断点继续。

---

### 步骤 ②：创建上下文

调用 `bug-killer/context-manager` 的 `create_context` 操作：
1. 从 bug 描述提取关键词生成目录名
2. 创建 `bugs/bug-{date}-{slug}/` 目录
3. 创建 context.json
4. 创建 evidence/ 和 repos/ 子目录
5. 调用 `context-manager.update_status("collect")`

---

### 步骤 ③：信息收集 + 日志采集

调用 `bug-killer/bug-analyzer` 的阶段 1-2：
1. 解析输入，提取结构化信息
2. 根据输入选择日志采集路径（A/B/C/D）
3. 执行 langfuser/slser 查询
4. 将原始证据数据通过 `context-manager.save_evidence()` 保存
5. 调用 `context-manager.update_status("logs")`

**从 trace 数据中提取环境信息**，传递给步骤 ④。

---

### 步骤 ④：环境确认

调用 `bug-killer/context-manager` 的 `confirm_environment` 操作：
1. 接收步骤 ③ 提取的环境信息
2. 自动推断环境（trace metadata → opser → 询问用户）
3. 确认涉及的项目、git 仓库地址、分支
4. 更新 context.json 的 projects 和 environment
5. 调用 `context-manager.update_status("env")`

**环境推断逻辑**：
- 从 Langfuse trace metadata `resourceAttributes.langfuse.environment` 提取 → 直接使用
- 从 SLS 日志提取环境标识 → 直接使用
- 调用 opser 查询部署信息 → 获取项目+分支
- 以上均无 → AskUserQuestion 向用户确认

---

### 步骤 ⑤：代码拉取

调用 `bug-killer/context-manager` 的 `fetch_repos` 操作：
1. 读取 context.json 中的 projects 列表
2. 对每个项目执行 git clone（或 git pull）
3. 记录 commit hash
4. 可选：初始化 codegraph
5. 调用 `context-manager.update_status("fetch")`

**失败处理**：
- 仓库/分支不存在 → 询问用户确认
- 网络问题 → 跳过，使用 gitlaber 远程查看作为 fallback

---

### 步骤 ⑥：源码分析

调用 `bug-killer/bug-analyzer` 的阶段 4-5：
1. 优先使用本地 repos/ 代码（Read/codegraph）
2. Fallback 到 gitlaber 远程查看
3. 定位根因 → 分析数据流 → 确认根因链
4. 提出解决方案
5. 调用 `context-manager.update_status("analyze")`

**代码路径映射**：
- 本地代码：`bugs/{bug_id}/repos/{project}/{file_path}`
- codegraph 查询时需指定 `projectPath` 指向 repos/ 下的项目目录

---

### 步骤 ⑦：生成分析报告

调用 `bug-killer/context-manager` 的 `generate_report("analysis", data)` 操作：
1. 整合 context.json 中的环境/项目信息
2. 整合 bug-analyzer 的分析结论
3. 按模板填充 01-问题分析报告.md
4. 保存到 bug 目录
5. 调用 `context-manager.update_status("report")`
6. 向用户展示报告摘要

**报告必须包含**：
- 问题概述
- 环境信息（PROD/UAT/SIT + 推断来源）
- 涉及项目（项目名、Git 仓库、分支、Commit）
- 证据（Langfuse trace + SLS 日志 + 其他）
- 根因分析（文件:函数:行号、根因链、数据流）
- 建议解决方案（至少 1 个推荐方案 + 备选）
- 置信度

---

### 步骤 ⑧：修复（如有）

如果用户要求修复：
1. 调用 `bug-killer/bug-fix` 执行修复
2. 调用 `context-manager.generate_report("fix", data)` 生成 02-修复报告.md
3. 调用 `context-manager.update_status("fix_report")`

如果用户只要求分析，到此结束。

---

## 用户可在任意步骤暂停

暂停后可通过指定 bug 目录路径恢复上下文继续分析。

## 输出

- `bugs/bug-{date}-{slug}/01-问题分析报告.md` — 必有
- `bugs/bug-{date}-{slug}/02-修复报告.md` — 如执行修复
- `bugs/bug-{date}-{slug}/evidence/` — 证据文件
- `bugs/bug-{date}-{slug}/repos/` — 拉取的代码

## 依赖

- 子 skill：`context-manager`、`bug-analyzer`、`bug-fix`
- 数据源 skill：langfuser、slser、opser（由 bug-analyzer 间接使用）
- 工具：Bash（git）、Write、Read、codegraph（可选）
```

- [ ] **Step 2: 验证文件创建成功**

```bash
wc -l .claude/skills/bug-killer/SKILL.md
```

Expected: 文件存在且行数 > 120

- [ ] **Step 3: Commit**

```bash
git add .claude/skills/bug-killer/SKILL.md
git commit -m "feat(bug-killer): add orchestrator with 8-step context-managed flow"
```

---

### Task 6: 验证 skill 注册和全局同步

**Files:**
- 无新文件，验证现有文件

- [ ] **Step 1: 验证 bug-killer 目录结构完整**

```bash
find .claude/skills/bug-killer -type f | sort
```

Expected:
```
.claude/skills/bug-killer/SKILL.md
.claude/skills/bug-killer/bug-analyzer/SKILL.md
.claude/skills/bug-killer/bug-fix/SKILL.md
.claude/skills/bug-killer/context-manager/SKILL.md
```

- [ ] **Step 2: 验证旧版 bug-fixer 已删除**

```bash
ls .claude/skills/bug-fixer 2>/dev/null && echo "FAIL: old bug-fixer still exists" || echo "OK: old bug-fixer removed"
```

Expected: `OK: old bug-fixer removed`

- [ ] **Step 3: 验证 skill name 唯一性**

```bash
grep -r "^name:" .claude/skills/bug-killer/*/SKILL.md .claude/skills/bug-killer/SKILL.md
```

Expected:
```
bug-killer
bug-killer/bug-analyzer
bug-killer/bug-fix
bug-killer/context-manager
```

- [ ] **Step 4: 同步到全局 skills 目录（如需要）**

如果 bug-killer 需要全局可用（跨项目），复制到 `C:/Users/admin/.claude/skills/bug-killer/`：

```bash
rm -rf C:/Users/admin/.claude/skills/bug-killer 2>/dev/null
cp -r .claude/skills/bug-killer C:/Users/admin/.claude/skills/bug-killer
echo "Synced to global skills directory"
```

- [ ] **Step 5: Final commit（如有全局同步的改动）**

```bash
git status
```

如果有未提交的改动，执行 commit。否则跳过。

---

## Self-Review

### Spec Coverage

| Spec 要求 | 对应 Task |
|-----------|----------|
| 创建 `bug-{yyyyMMdd}-{简述}` 目录 | Task 2 (context-manager create_context) |
| context.json 元数据 | Task 2 (context.json 格式) |
| 环境自动推断（trace → opser → 询问） | Task 2 (confirm_environment) + Task 5 (步骤④) |
| git clone 到 repos/ | Task 2 (fetch_repos) |
| 保存证据到 evidence/ | Task 2 (save_evidence) |
| 问题分析报告（含环境/项目/git/解决方案） | Task 2 (generate_report) + Task 5 (步骤⑦) |
| 修复报告 | Task 2 (generate_report fix) |
| 断点续查 | Task 2 (resume_context) + Task 5 (断点续查) |
| bug-analyzer 优先本地 repos/ | Task 3 (阶段4 代码来源优先级) |
| 编排器 8 步流程 | Task 5 |

### Placeholder Scan

无 TBD/TODO/占位符（除 bug-fix 明确标注为待实现占位）。

### Type Consistency

- context.json 中 `projects` 字段格式在 Task 2 (confirm_environment) 和 Task 5 (步骤④) 中一致
- report 模板中 `{context.id}`、`{context.environment}` 等变量在 Task 2 和 Task 5 中引用一致
- steps_completed 的合法值在 Task 2 (update_status) 和 Task 2 (resume_context) 的续查映射中一致
