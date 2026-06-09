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

**④-a 环境推断**（从日志数据）：
1. 从 Langfuse trace metadata `resourceAttributes.langfuse.environment` 提取
2. 从 SLS 日志提取环境标识
3. 以上均无 → AskUserQuestion 确认环境

**④-b 仓库+分支确认**（opser 必须）：
1. 检查 opser skill 可用性
2. 可用 → 调用 `opser git-info --project <name> --env <env>` 获取仓库地址和分支
3. opser 查询成功 → 更新 context.json 的 projects 列表
4. opser 不可用或查询失败 → AskUserQuestion：
   - 选项 A："安装 opser skill"（引导用户安装）
   - 选项 B："手动输入仓库和分支"
5. 调用 `context-manager.update_status("env")`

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

如果用户要求修复，调用 `bug-killer/bug-fix` 执行完整修复流程：
1. 确认修复方案（用户选择）
2. 创建 bugfix 分支
3. 执行代码变更
4. 本地 commit
5. 推送/合并（用户确认）
6. 生成修复报告并展示

bug-fix 内部会调用 context-manager.generate_report() 和 update_status()，编排器无需重复调用。

如果用户只要求分析，到此结束。

---

## 经验教训

### 流程优化

1. **Langfuse trace 分析路径**：先构建调用树（用 parent_observation_id 建父子关系），再找 ERROR/失败节点，最后深入看 input/output。不要逐个遍历所有 observations
2. **Windows 编码**：Langfuse 查询必须用 `python -X utf8 -c "..."` + `sys.stdout.reconfigure(encoding='utf-8')`，否则中文输出 GBK 报错
3. **步骤 ⑤ 灵活处理**：如果本地已有代码仓库（如 `e:/PyCharmProjects/aix-py/`）且分支正确，可跳过 git clone 直接使用本地代码，避免重复拉取
4. **opser 依赖（必须）**：opser 是步骤 ④ 仓库确认的核心手段，不可跳过。确保 opser skill 已全局安装（`cp -r skills/opser ~/.claude/skills/opser`），不可用时需引导用户安装或手动输入仓库和分支
5. **Langfuse SDK 踩坑**：
   - `trace.get()` 参数名是 `trace_id` 不是 `id`
   - `from_timestamp`/`to_timestamp` 必须传 datetime 对象不能传字符串
   - `trace.list()` 返回的 observations 是 ID 字符串不是对象，必须用 `trace.get()` 获取完整数据

### 根因分析技巧

1. **同类模式搜索**：找到根因后，必须 `grep` 搜索同文件中所有类似的调用模式。一个地方出错通常意味着其他地方有同样的隐患。案例：`result.get("data")` 不读 `result.get("error")` 在 5 处调用中同时存在
2. **错误信息是线索**：用户看到的错误信息（如 "None"）往往不是根因，而是错误处理代码的产物。追踪这个错误字符串到源码，就能定位出错的处理逻辑
3. **LLM agent 的错误传播**：LangGraph agent 中，工具返回的错误会经过 LLM evaluator 放大/改写。需要在 trace 中找到原始工具返回（MCP SPAN），而不是 LLM 生成的评估文本
4. **MCP 响应结构**：MCP 工具失败时返回 `{"success": false, "error": "..."}` 没有 `data` key。代码如果只 `get("data")` 就会拿到 None。这是最常见的 MCP 错误处理 bug

### 报告要求

- 问题分析报告必须包含 **建议解决方案**，不能只有分析没有方案
- 必须记录 **涉及项目、环境、git 分支**（通过 opser 确认），不能只有代码行号
- 必须记录 **同类隐患**（全局搜索同类模式的结果）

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
- 数据源 skill：langfuser、slser、opser（**必须** — opser 确认 git 仓库和分支）
- 工具：Bash（git）、Write、Read、codegraph（可选）
