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
- `opser` skill 可用（**必须**，用于查询 git 仓库地址和分支）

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

1. 从 trace_data 或 SLS 数据提取环境标识（`resourceAttributes.langfuse.environment`）
   - 无法提取 → AskUserQuestion 确认环境
2. 检查 opser skill 可用性
   - 不可用 → AskUserQuestion：
     - 选项 A："安装 opser skill"（引导：`cp -r skills/opser ~/.claude/skills/opser`）
     - 选项 B："手动输入仓库和分支"
3. 调用 `opser git-info --project <name> --env <env>` 查询：
   - git 仓库地址
   - 当前部署的分支
4. opser 查询失败 → AskUserQuestion（重试 / 手动输入仓库和分支）
5. 更新 context.json 的 projects 和 environment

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
- 协作 skill：opser（部署信息查询，**必须** — 确认 git 仓库地址和分支）
- 无前置 skill 依赖（由编排器调用）
