# Bug-Killer 上下文管理增强设计文档

> 日期：2026-06-09
> 状态：待批准

## 概述

为 bug-killer skill 增加上下文管理能力：每个 bug 创建独立上下文目录，自动管理环境确认、代码拉取、证据保存和报告生成。新增 `context-manager` 子 skill 负责上下文生命周期管理。

## 背景

当前 bug-killer 的分析报告直接输出到终端，不持久化。代码分析依赖 gitlaber 远程查看，无法使用 codegraph 索引。环境信息需要用户手动提供。这导致：

- 分析结果不可追溯
- 会话中断后无法续查
- 代码分析能力受限（无法本地索引）
- 环境信息容易遗漏

## 目录结构与文件约定

每个 bug 在当前工作目录下创建独立文件夹：

```
bugs/
└── bug-20260609-smart-filler-error-none/
    ├── context.json                  # 上下文元数据
    ├── 01-问题分析报告.md             # 分析阶段产出
    ├── 02-修复报告.md                 # 修复阶段产出（如有）
    ├── evidence/                     # 证据文件
    │   ├── langfuse-trace-xxx.json
    │   ├── sls-logs-xxx.json
    │   └── ...
    └── repos/                        # 拉取的代码仓库
        ├── aix-py/
        └── maycur-agentic-base/
```

### 命名规则

`bug-{yyyyMMdd}-{问题简述}`，问题简述从用户输入提取关键词，英文小写 + 短横线，限 30 字符。

### context.json 格式

```json
{
  "id": "bug-20260609-smart-filler-error-none",
  "created_at": "2026-06-09T10:30:00+08:00",
  "description": "smart-filler-v2 create_preconsume 错误信息丢失",
  "projects": [
    {
      "name": "aix-py",
      "repo_url": "https://jihulab.com/maycur/aix-py.git",
      "branch": "release/2.5.0",
      "commit": "abc1234",
      "local_path": "repos/aix-py"
    }
  ],
  "environment": "PROD",
  "trace_ids": ["137ff430c0f582a471a73e47cb039490"],
  "status": "analyzing",
  "steps_completed": ["collect", "logs", "env"]
}
```

## 新增 context-manager 子 skill

### 职责

| 职责 | context-manager | bug-analyzer |
|------|-----------------|--------------|
| 创建 bug 目录 | ✅ | ❌ |
| 确认项目/环境/git 信息 | ✅ | ❌ |
| 拉取代码到 repos/ | ✅ | ❌ |
| 保存证据文件 | ✅ | 提供数据 |
| 生成分析/修复报告 | ✅ 整合模板 + 写文件 | 提供分析结论 |
| 更新 context.json 状态 | ✅ | ❌ |

### 接口

- `create_context(description)` → 创建目录 + context.json
- `confirm_environment(trace_data)` → 自动推断 or 询问 → 更新 context.json
- `fetch_repos()` → git clone 到 repos/（已存在则 git pull 更新）
- `save_evidence(source, data, filename)` → 写入 evidence/
- `generate_report(type, analysis_data)` → 写入报告文件
- `update_status(step)` → 更新 context.json

### 协作 skill

- **opser** → 查线上部署信息填充 projects
- **langfuser** → trace 数据作为环境推断来源，原始数据存 evidence/
- **slser** → SLS 日志快照存 evidence/
- **bash (git)** → 执行 git clone

## 编排器新流程（8 步）

```
① 解析输入，提取描述/traceId/错误信息
② context-manager: create_context(description)
③ bug-analyzer: 信息收集 + 日志采集（阶段 1-2）
   → context-manager: save_evidence() 保存原始证据
④ context-manager: confirm_environment(trace_data)
   → 自动推断环境（trace metadata → opser → 询问用户）
⑤ context-manager: fetch_repos()
   → git clone + codegraph init
⑥ bug-analyzer: 源码分析（阶段 4-5）
   → 基于本地 repos/ + codegraph 分析根因
⑦ context-manager: generate_report("analysis", conclusions)
   → 写入 01-问题分析报告.md
⑧ bug-fix: 执行修复（如有）
   → context-manager: generate_report("fix") → 02-修复报告.md
```

### 断点续查

读取 `context.json` 判断进度：

- `steps_completed: ["collect", "logs", "env"]` → 从步骤 ⑤ 继续
- `steps_completed: ["collect", "logs", "env", "fetch", "analyze"]` → 从步骤 ⑦ 继续

用户可指定 bug 目录路径恢复已有上下文。

### 环境自动推断优先级

1. Langfuse trace metadata `resourceAttributes.langfuse.environment` → 直接取
2. SLS 日志中的环境标识 → 提取
3. opser 查询部署信息 → 推断
4. 以上均无 → 询问用户

## 报告模板

### 01-问题分析报告.md

```markdown
# 问题分析报告

> Bug ID: {context.id}
> 生成时间: {timestamp}
> 状态: {context.status}

## 1. 问题概述

- **现象**: {一句话描述}
- **首次发现时间**: {时间}
- **报告人**: {用户/系统}

## 2. 环境信息

- **环境**: {PROD/UAT/SIT/DEV}
- **推断来源**: {trace metadata / SLS 日志 / 用户确认}

## 3. 涉及项目

| 项目 | Git 仓库 | 分支 | Commit | 本地路径 |
|------|---------|------|--------|---------|
| {name} | {repo_url} | {branch} | {commit_hash} | repos/{name} |

## 4. 证据

### 4.1 Langfuse Trace
- **Trace ID**: {trace_id}
- **Session ID**: {session_id}
- **调用链**: {调用树摘要}
- **关键节点**: {错误节点 + 耗时}
- **原始数据**: evidence/langfuse-trace-{id}.json

### 4.2 服务日志
- **查询条件**: {SLS 查询参数}
- **关键日志**: {摘要}
- **原始数据**: evidence/sls-logs-{id}.json

### 4.3 其他证据

## 5. 根因分析

### 根因位置
- **文件**: `{relative_path}:{line_number}`
- **函数**: `{function_name}`
- **项目**: `{project_name}`

### 根因链
1. {步骤 1}
2. {步骤 2} → 导致
3. {最终错误}

### 数据流
{关键变量流转，标注出错点}

## 6. 建议解决方案

### 方案 1（推荐）
- **描述**: {方案说明}
- **影响范围**: {受影响模块}
- **风险等级**: 低/中/高
- **代码变更预估**: {文件 + 改动描述}

### 方案 2（备选）
- **描述**: {方案说明}
- **影响范围**: {受影响模块}
- **风险等级**: 低/中/高

## 7. 置信度

- **等级**: 高/中/低
- **理由**: {说明}
```

### 02-修复报告.md

```markdown
# 修复报告

> Bug ID: {context.id}
> 生成时间: {timestamp}
> 基于分析报告: 01-问题分析报告.md

## 1. 修复策略

{采用的方案 + 选择理由}

## 2. 代码变更

| 文件 | 行号 | 变更说明 |
|------|------|---------|
| {path} | {lines} | {描述} |

### 变更详情

```diff
{关键变更的 diff}
```

## 3. 测试验证

### 测试建议
1. {测试用例 1}
2. {测试用例 2}

### 验证步骤
- [ ] 运行相关测试套件
- [ ] 手动验证修复效果
- [ ] 回归测试

## 4. 风险评估

- **回归风险**: {描述}
- **上下游影响**: {描述}

## 5. 部署建议

- {环境 → 部署步骤}
```

## 文件结构

```
.claude/skills/bug-killer/
├── SKILL.md                     # 编排器（重构：8 步流程 + context-manager 调用）
├── bug-analyzer/
│   └── SKILL.md                 # 微调：优先读本地 repos/，证据交给 context-manager
├── context-manager/
│   └── SKILL.md                 # 新增：上下文生命周期管理
└── bug-fix/
    └── SKILL.md                 # 占位（不变）
```

### 各文件改动范围

| 文件 | 类型 | 内容 |
|------|------|------|
| `bug-killer/SKILL.md` | 重构 | 8 步编排流程、context-manager 调用、断点续查 |
| `context-manager/SKILL.md` | 新增 | 目录创建、环境确认、代码拉取、证据保存、报告生成、状态管理 |
| `bug-analyzer/SKILL.md` | 微调 | 阶段 4 优先读本地 repos/（codegraph），fallback gitlaber；阶段 1-2 证据交给 context-manager |
| `bug-fix/SKILL.md` | 不变 | 保持占位 |
