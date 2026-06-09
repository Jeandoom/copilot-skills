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
| "这个 API 返回 500，堆栈如下" | opser + gitlaber/repos | slser, langfuser |
| "线上有问题，帮我查" | 询问用户补充信息 | 全部 |
| "traceId=xxx，帮我分析" | slser + langfuser + opser + gitlaber/repos | 无 |

## Langfuse Trace 高效分析方法

### 快速定位失败节点

不要逐个遍历所有 observations，按以下路径高效定位：

1. **构建调用树**：用 `parent_observation_id` 建父子关系，按 `start_time` 排序
2. **找失败节点**：优先检查 `type=TOOL` 或 `name` 含 `mcp_client` 的节点，检查 output 中 `success=false`
3. **深入 input/output**：失败节点的 input 和 output 包含最关键的信息
4. **向上追溯**：看失败节点的父节点（通常是 ChatQwen GENERATION），理解 LLM 如何处理了这个失败

### Trace 中的关键信息提取

```python
# 提取环境
env = trace.metadata.get('resourceAttributes', {}).get('langfuse.environment', '')

# 构建调用树
obs_map = {obs.id: obs for obs in trace.observations}
children = {}
for obs in trace.observations:
    pid = getattr(obs, 'parent_observation_id', None)
    if pid:
        children.setdefault(pid, []).append(obs)

# 找失败的工具调用
for obs in trace.observations:
    if 'mcp_client' in obs.name:
        out = getattr(obs, 'output', None)
        if isinstance(out, dict) and not out.get('success'):
            # 这就是失败节点，分析 input 和 output
            pass
```

## 源码分析后必做：同类隐患搜索

**定位到根因后，必须全局搜索同类模式**。一个 bug 模式在同一文件中出现一次，通常意味着其他地方有同样的隐患。

### 搜索方法

1. 提取根因代码的特征模式（如 `result.get("data")`、特定函数调用）
2. `grep -n` 搜索整个文件中的所有出现位置
3. 逐个检查每个出现是否有同样的问题
4. 在分析报告中列出所有同类隐患的位置

### 常见 Bug 模式速查

| 模式 | 特征 | 搜索关键词 |
|------|------|-----------|
| **错误 key 未读** | `result.get("data")` 不读 `result.get("error")` | `result.get("data")` |
| **静默降级** | `x if success else {}` / `x if success else []` | `if.*success.*else` |
| **异常吞掉** | `except Exception: pass` 或只 `logger.warning` 不抛 | `except.*:` |
| **None 拼接** | `f"...: {variable}"` 当 variable 可能是 None | `f\".*{.*}\"` |
| **类型未校验** | `isinstance` 检查在成功分支之后 | `result.get.*isinstance` |

## 依赖

- 数据源 skill：slser、langfuser、opser（**必须** — opser 由编排器在步骤 ④ 调用确认仓库和分支）
- 代码分析工具：Read、Grep、codegraph（如可用）
- 前置：由 `bug-killer` 编排器调用
- 协作：`context-manager`（保存证据、生成报告）
