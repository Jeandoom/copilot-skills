---
name: bug-killer
description: Bug 分析与修复技能套件。集成服务日志(SLS)、LLM可观测性(Langfuse)、运行时代码(Ops)、源码(GitLab)进行全链路 bug 分析。bug, 缺陷, 异常, 报错, 崩溃, 排查问题, 根因分析, 问题定位, 线上报错
---

# Bug Killer 套件

Bug 分析与修复的端到端流程编排器，集成四大可观测性与代码查询能力，按需调用子 skill 完成从分析到修复的全流程。

## 触发条件

- 用户报告了一个 bug 或异常行为
- 用户要求排查、定位、分析、修复一个代码缺陷
- 用户提到"bug"、"缺陷"、"异常"、"报错"、"崩溃"、"不工作"、"线上报错"
- 用户提供了错误日志、堆栈信息、traceId 或异常描述
- 用户提到"LLM 调用失败"、"模型超时"、"服务报错"

## 集成能力

本套件集成了以下 skill，按需调度：

| Skill | 用途 | 调用时机 |
|-------|------|---------|
| **slser** | 阿里云 SLS 服务日志查询 | 有服务名/错误关键词/需要查日志 |
| **langfuser** | Langfuse LLM 调用链追踪 | 有 traceId/LLM 相关问题 |
| **opser** | Ops 平台部署信息查询 | 需要确认线上环境部署版本 |
| **gitlaber** | GitLab 源码查看与提交历史 | 需要查看/分析源码 |

**关键集成点**：SLS 与 Langfuse 共享同一个 traceId，可自动串联服务日志和 LLM 调用链。

## 输入

- **必须**: bug 的描述或现象说明
- **可选**: 错误日志、堆栈信息、traceId、复现步骤、相关代码片段、环境名、项目名

## 流程

根据用户意图选择执行路径：

### 路径 A：仅分析（默认）

用户说"分析这个 bug"、"帮我排查"、"定位问题"：

1. 调用 `bug-killer/bug-analyzer` 执行全链路分析
2. 输出分析报告

### 路径 B：分析 + 修复

用户说"帮我修复这个 bug"、"排查并修复"：

1. 调用 `bug-killer/bug-analyzer` 执行全链路分析
2. 将分析报告传递给 `bug-killer/bug-fix` 执行修复（当前未实现，提示用户）

### 路径 C：指定子阶段

用户只要求执行特定操作（如"查一下这个 traceId 的日志"）：

- 直接调用对应的外部 skill（slser/langfuser/opser/gitlaber）
- 不经过 bug-analyzer 流程

**用户可在任意阶段暂停、跳过、或重新执行。**

## 输出

根据执行的路径输出对应结果。路径 A 输出完整的 bug 分析报告（见 bug-analyzer 输出格式）。

## 依赖

- 子 skill: `bug-analyzer`、`bug-fix`（暂未实现）
- 外部 skill: `slser`、`langfuser`、`opser`、`gitlaber`
