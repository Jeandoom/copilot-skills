---
name: bug-killer/bug-analyzer
description: Bug 全链路分析 — 集成 SLS 日志、Langfuse LLM 调用链、Ops 部署信息、GitLab 源码，通过 traceId 串联服务日志与 LLM 调用链，生成结构化分析报告。根因分析, 问题定位, traceId, 日志分析
---

# Bug Analyzer（Bug 全链路分析器）

基于用户报告的 bug 描述，通过集成 slser、langfuser、opser、gitlaber 四大能力进行全链路分析，最终生成结构化分析报告。

**核心特性**：SLS 与 Langfuse 共享同一个 traceId，可自动串联服务日志和 LLM 调用链，构建完整的请求→LLM调用→错误链路。

## 触发条件

- 用户要求分析 bug 原因、排查问题、根因分析
- 用户提供了 traceId、错误日志、堆栈信息
- 套件 `bug-killer` 编排流程的分析阶段
- 用户提到"线上报错"、"LLM 调用失败"、"服务异常"

## 输入

- **必须**: bug 描述（至少包含以下之一）：
  - 错误现象描述
  - 错误消息或异常类型
  - 堆栈信息（traceback）
  - traceId
  - 复现步骤
- **可选**: 环境（prod/uat/sit）、项目名、服务名、时间范围

## 数据源与 Skill 映射

| 数据维度 | Skill | 用途 | 何时启用 |
|---------|-------|------|---------|
| 服务日志 | slser | 查询服务错误日志、请求链路 | 有服务名/时间范围/错误关键词 |
| LLM 调用链 | langfuser | 查 trace、session、LLM 错误 | 有 traceId/sessionId/LLM 相关 |
| 运行时代码 | opser | 查线上部署的分支和版本 | 需要确认线上跑的是什么代码 |
| 源码仓库 | gitlaber | 查看源码、提交历史 | 需要看具体代码实现 |

## 智能调度规则

根据输入特征自动判断需要启用哪些 skill：

| 用户输入特征 | 启用的 Skills | 跳过 |
|-------------|--------------|------|
| "xxx 服务 3 点报错了" | slser + opser + gitlaber | langfuser |
| "LLM 调用超时，traceId=xxx" | langfuser + opser + gitlaber | slser |
| "traceId=xxx，帮我分析" | slser + langfuser + opser + gitlaber | 无 |
| "这个 API 返回 500，堆栈如下" | gitlaber (+ opser 如提到环境) | slser, langfuser |
| "线上有问题，帮我查" | 询问用户补充信息 | 全部 |

## 执行流程（5 阶段）

### 阶段 1: 信息收集

- [ ] 解析用户输入，提取结构化信息：
  - 服务名 / 项目名
  - 时间范围（默认最近 1 小时）
  - 错误信息 / 异常类型
  - traceId / sessionId（如有）
  - 堆栈信息（如有）
  - 环境（prod/uat/sit）
- [ ] 判断需要启用哪些 skill（参考调度规则）
- [ ] 如果信息不足，主动询问用户补充

### 阶段 2: 日志采集（traceId 串联）

**关键**：SLS 和 Langfuse 共享同一个 traceId，可根据输入特征选择路径：

#### 路径 A：用户提供了 traceId
- [ ] 用 slser 查询该 traceId 的服务日志：获取请求入参、服务调用链、错误堆栈
- [ ] 用 langfuser 查询同一 traceId 的 LLM 调用链：获取 prompt/completion、token、延迟
- [ ] 合并两边数据，构建完整的 请求→LLM调用→响应 链路

#### 路径 B：用户只给了服务名+时间+错误关键词（无 traceId）
- [ ] 用 slser 按服务名+时间范围+关键词查服务日志
- [ ] 从 SLS 结果中提取 traceId
- [ ] 用该 traceId 去 langfuser 查 LLM 调用链
- [ ] 合并数据

#### 路径 C：LLM 问题但无 traceId
- [ ] 用 langfuser 按时间+环境查错误 trace
- [ ] 从 langfuser 结果中获取 traceId
- [ ] 用同一 traceId 去 slser 补查服务日志上下文

#### 路径 D：纯代码问题（无日志需求）
- [ ] 跳过日志采集，直接进入阶段 4

### 阶段 3: 环境确认

- [ ] 如果用户提到了环境（prod/uat/sit），用 opser 查询该项目在该环境部署的分支和版本
- [ ] 未提到环境 → 询问用户或跳过

### 阶段 4: 源码分析

- [ ] 从日志/堆栈/错误信息中提取关键文件名和函数名
- [ ] 用 gitlaber 查看对应分支的源码实现
- [ ] 用 gitlaber 查看相关提交历史（定位引入问题的 commit）
- [ ] 阅读关键代码，理解出错逻辑

### 阶段 5: 综合分析报告

- [ ] 汇总所有信息，按输出格式生成报告
- [ ] 评估置信度

## 输出格式

```markdown
## 🔍 Bug 分析报告

### 问题概述
- **现象**: [一句话描述]
- **环境**: [prod/uat/sit]
- **首次发现时间**: [时间]
- **影响范围**: [评估]

### 请求链路还原（基于 traceId: xxx）

| 阶段 | 来源 | 关键信息 |
|------|------|---------|
| 请求入参 | SLS | [请求参数摘要] |
| 服务处理 | SLS | [服务调用链、中间状态] |
| LLM 调用 | Langfuse | [模型、prompt 摘要、token 数] |
| LLM 响应 | Langfuse | [completion 摘要、延迟] |
| 错误发生 | SLS | [错误堆栈] |

*（如果无 traceId 串联数据，此节省略）*

### 问题定位
- **根因位置**: `文件:函数:行号`
- **部署版本**: [分支名 + 版本]（通过 opser 获取）
- **Git 仓库**: [URL]

### 根因分析
[详细描述为什么出错，数据流向]

### 根因链
1. [步骤1]
2. [步骤2] → 导致
3. [最终错误]

### 相关证据
- **服务日志**: [关键日志片段]
- **LLM 调用链**: [trace 摘要]（如适用）
- **源码上下文**: [关键代码片段]

### 建议解决方案
- [ ] 方案 1: [描述 + 影响]
- [ ] 方案 2: [描述 + 影响]

### 置信度
- **等级**: 高/中/低
- **理由**: [说明]
```

## 依赖

- 外部 skill: `slser`、`langfuser`、`opser`、`gitlaber`
- 工具: codegraph（如果可用）、Grep、Read
- 前置: 无（可独立使用，也可由 bug-killer 编排调用）
