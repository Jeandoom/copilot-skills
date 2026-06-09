# Design: bug-killer opser 升级为必须依赖

## 背景

bug-killer 流程中，opser 当前被标记为"可选"依赖，仅作为环境确认的 fallback 手段。实际使用中，git 仓库地址和分支信息**必须**通过 opser 查询线上部署信息来确认，SLS 和 Langfuse 日志只负责确认环境（PROD/UAT/SIT）和提供错误线索。

## 目标

- opser 从"可选"升级为"必须"依赖
- 仓库地址和分支确认以 opser 为核心路径
- opser 不可用时提供安装引导或手动输入选项

## 变更范围

### 文件列表

| 文件 | 改动类型 |
|------|---------|
| `bug-killer/SKILL.md` (编排器) | 步骤 ④ 逻辑重写 |
| `bug-killer/bug-analyzer/SKILL.md` | 依赖描述 + 调度表更新 |
| `bug-killer/context-manager/SKILL.md` | `confirm_environment` 重写 |

## 详细设计

### 1. 编排器 — 步骤 ④ 环境确认

**改动前**：

```
环境推断逻辑：
- 从 Langfuse trace metadata 提取 → 直接使用
- 从 SLS 日志提取环境标识 → 直接使用
- 调用 opser 查询部署信息 → 获取项目+分支
- 以上均无 → AskUserQuestion
```

**改动后**：

步骤 ④ 拆分为两个子步骤：

**④-a 环境推断**（日志来源）：
- 从 Langfuse trace `resourceAttributes.langfuse.environment` 提取
- 从 SLS 日志提取环境标识
- 以上均无 → AskUserQuestion 确认环境

**④-b 仓库+分支确认**（opser 必须）：
1. 检查 opser skill 是否可用
2. 可用 → 调用 `opser git-info --project <name> --env <env>` 查询仓库地址和分支
3. opser 查询成功 → 更新 context.json 的 projects 列表
4. opser 不可用或查询失败 → AskUserQuestion：
   - 选项 A："安装 opser skill"（引导用户：`cp -r skills/opser ~/.claude/skills/opser`）
   - 选项 B："手动输入仓库和分支"
5. 调用 `context-manager.update_status("env")`

### 2. bug-analyzer — 依赖和调度表

**依赖描述改动**：

```
改动前: 数据源 skill：slser、langfuser、opser（由编排器调度，bug-analyzer 不直接调用）
改动后: 数据源 skill：slser、langfuser、opser（必须，由编排器在步骤 ④ 调用）
```

**智能调度表改动**：

所有场景均启用 opser，不再有跳过 opser 的情况：

| 用户输入特征 | 启用的 Skills |
|-------------|--------------|
| "xxx 服务 3 点报错了" | slser + opser + gitlaber/repos |
| "LLM 调用超时了，traceId=xxx" | langfuser + opser + gitlaber/repos |
| "这个 API 返回 500，堆栈如下" | opser + gitlaber/repos |
| "线上有问题，帮我查" | 询问用户补充信息 |
| "traceId=xxx，帮我分析" | slser + langfuser + opser + gitlaber/repos |

### 3. context-manager — confirm_environment 操作

**前置条件改动**：

```
改动前: opser skill 可用（用于查询线上部署信息，可选）
改动后: opser skill 可用（必须，用于查询 git 仓库地址和分支）
```

**操作流程改动**：

```
改动前:
1. 如果传入了 trace_data，提取环境
2. 如果有环境信息，尝试调用 opser
3. 如果 opser 不可用或无法推断，AskUserQuestion

改动后:
1. 从 trace_data 或 SLS 数据提取环境标识
2. 检查 opser skill 可用性
   - 不可用 → AskUserQuestion（安装 opser / 手动输入仓库和分支）
3. 调用 opser 查询部署信息，获取：
   - git 仓库地址
   - 当前部署的分支
4. opser 查询失败 → AskUserQuestion（重试 / 手动输入）
5. 更新 context.json 的 projects 和 environment
```

**协作依赖改动**：

```
改动前: 协作 skill：opser（部署信息查询，可选）
改动后: 协作 skill：opser（部署信息查询，必须）
```

## 不变的部分

- 步骤 ①-③ 解析输入、创建上下文、日志采集流程不变
- 步骤 ⑤-⑧ 代码拉取、源码分析、报告、修复流程不变
- 环境推断仍从 trace/SLS 获取，不依赖 opser
- opser 只在步骤 ④ 调用

## 验证方式

1. 执行 bug-killer 分析一个 bug，确认步骤 ④ 正确调用 opser
2. 模拟 opser 不可用场景，确认 AskUserQuestion 提供安装/手动输入选项
3. 确认 context.json 中 projects 字段由 opser 结果填充
