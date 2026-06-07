# Bug-Killer 技能重构设计文档

> 日期：2026-06-07
> 状态：已批准

## 概述

将现有 `bug-fix` 技能重构为 `bug-killer`，集成公司内部四大可观测性与代码查询能力（slser、langfuser、opser、gitlaber），实现全链路 Bug 分析。同时统一技能命名风格。

## 改名映射

| 旧名 | 新名 | 说明 |
|------|------|------|
| `bug-fix` | `bug-killer` | 根目录改名（原目录名 bug-fixer → bug-killer） |
| `sls-explorer` | `slser` | 阿里云 SLS 日志查询 |
| `jihulab` | `gitlaber` | GitLab 源码查询 |
| `langfuser` | `langfuser`（不变） | 已在 C:\Users\admin\.claude\skills\，不在本仓库 |
| `opser` | `opser`（不变） | 已符合命名风格 |

## 最终目录结构

```
skills/
├── bug-killer/              # 原 bug-fix，重命名
│   ├── SKILL.md             # 编排器
│   ├── bug-analyzer/        # 原 localizer+analyzer+assessor 合并
│   │   └── SKILL.md         # 集成 slser/langfuser/opser/gitlaber
│   └── bug-fix/           # 占位
│       └── SKILL.md         # 暂不实现
├── gitlaber/                # 原 jihulab，重命名
│   ├── SKILL.md             # 更新 skill name 和引用
│   ├── jihulab.py           # 文件名不变（避免破坏 CLI 调用）
│   ├── config.json
│   └── env-config.json
├── opser/                   # 不变
├── patent/                  # 不变
├── skills-collect/          # 不变
└── slser/                   # 原 sls-explorer，重命名
    ├── SKILL.md             # 更新 skill name 和引用
    ├── config.json
    └── setup.py
```

## bug-killer 编排器 (SKILL.md)

### 触发条件

- 用户报告 bug、异常、报错、崩溃
- 用户要求排查问题、根因分析、定位缺陷
- 提供了错误日志、堆栈信息、traceId
- 提到"线上报错"、"服务异常"、"LLM 调用失败"

### 编排逻辑

```
用户报告 bug
    │
    ├─ 用户只说"分析这个 bug" → 调用 bug-analyzer
    │
    ├─ 用户只说"修复这个 bug" → 先调 bug-analyzer → 再调 bug-fix
    │
    └─ 用户说完整的排查+修复 → 按序执行全流程
```

1. 判断用户意图（仅分析 / 仅修复 / 全流程）
2. 调用 `bug-killer/bug-analyzer` 生成分析报告
3. 如果用户需要修复且 bug-fix 可用，调用 `bug-killer/bug-fix`
4. 用户可在任意阶段暂停

### 与原 bug-fix 的区别

原版有 4 个子 skill（localizer→analyzer→assessor→fixer），新版合并为 2 个（analyzer+fixer）。analyzer 内部整合了定位+分析+评估，并集成了外部 4 个 skill。

## bug-analyzer 子 skill（核心）

### 数据源与 Skill 映射

| 数据维度 | Skill | 用途 | 何时启用 |
|---------|-------|------|---------|
| 服务日志 | slser | 查询服务错误日志、请求链路 | 有服务名/时间范围/错误关键词 |
| LLM 调用链 | langfuser | 查 trace、session、LLM 错误 | 有 traceId/sessionId/LLM 相关问题 |
| 运行时代码 | opser | 查线上部署的分支和版本 | 需要确认线上跑的是什么代码 |
| 源码仓库 | gitlaber | 查看源码、提交历史 | 需要看具体代码实现 |

### 关键集成点：traceId 跨系统串联

SLS 和 Langfuse 共享同一个 traceId，可构建完整的请求链路还原：

```
SLS 服务日志 (traceId=abc123)
  → 请求入参、服务调用链、错误堆栈
  → 同一个 traceId
Langfuse LLM 调用 (traceId=abc123)
  → LLM prompt/completion、token 用量、模型延迟
  → 同一个 traceId
```

### 分析流程（5 阶段）

#### 阶段 1: 信息收集

解析用户输入，提取结构化信息：服务名、时间、错误信息、traceId、堆栈、环境、项目名等。

#### 阶段 2: 日志采集（traceId 串联）

根据输入特征选择路径：

**路径 A：用户提供了 traceId**
- [ ] slser: 用 traceId 查服务日志 → 请求上下文、错误堆栈
- [ ] langfuser: 用同一 traceId 查 LLM 调用链 → prompt/completion
- [ ] 合并两边数据，构建完整请求→LLM调用→响应链路

**路径 B：用户只给了服务名+时间+错误关键词（无 traceId）**
- [ ] slser: 按服务名+时间范围+关键词查服务日志
- [ ] 从 SLS 结果中提取 traceId
- [ ] langfuser: 用该 traceId 查 LLM 调用链
- [ ] 合并数据

**路径 C：LLM 问题但无 traceId**
- [ ] langfuser: 按时间+环境查错误 trace
- [ ] 从 langfuser 结果中获取 traceId
- [ ] slser: 用同一 traceId 补查服务日志上下文

**路径 D：纯代码问题（无日志需求）**
- [ ] 跳过日志采集，直接进阶段 4

#### 阶段 3: 环境确认

- [ ] 如果用户提到环境（prod/uat/sit）→ opser 确认部署的分支和版本
- [ ] 未提到环境 → 询问用户或跳过

#### 阶段 4: 源码分析

- [ ] 从日志/堆栈中提取关键文件和函数名
- [ ] gitlaber 查看对应分支的源码实现
- [ ] gitlaber 查看相关提交历史（定位引入问题的 commit）

#### 阶段 5: 综合分析报告

汇总所有信息，输出结构化报告。

### 智能调度规则

| 用户输入特征 | 启用的 Skills | 跳过 |
|-------------|--------------|------|
| "xxx 服务 3 点报错了" | slser + opser + gitlaber | langfuser |
| "LLM 调用超时了，traceId=xxx" | langfuser + opser + gitlaber | slser |
| "这个 API 返回 500，堆栈如下" | gitlaber (+ opser 如提到环境) | slser, langfuser |
| "线上有问题，帮我查" | 询问用户补充信息 | 全部 |
| "traceId=xxx，帮我分析" | slser + langfuser + opser + gitlaber | 无 |

### 输出报告格式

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

### 问题定位
- **根因位置**: `文件:函数:行号`
- **部署版本**: [分支名 + 版本]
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

## bug-fix 子 skill（占位）

暂不实现，仅包含框架 SKILL.md 标注"待实现"。后续将基于分析报告自动生成修复代码。

## 改名影响范围

- `README.md` 中的 skill 列表和触发词
- 各 SKILL.md 中互相引用的 skill 名称（如 langfuser SKILL.md 引用了 `sls-explorer` → `slser`）
- `scripts/install.py` 无需改动（基于目录名自动扫描）
