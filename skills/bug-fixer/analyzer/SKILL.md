---
name: bug-fixer/analyzer
description: Bug 机理分析 — 深入分析 bug 的根因链和数据流，解释为什么出错。
---

# Bug Analyzer（Bug 分析器）

基于定位结果，深入分析 bug 的机理、根因链和数据流。

## 触发条件

- 用户要求分析 bug 原因
- 已完成 bug 定位，需要深入理解出错机理
- 用户说"分析这个 bug"、"为什么会出现这个问题"

## 输入

- **必须**: 定位结果（来自 localizer 或用户手动提供）
- **可选**: 相关代码上下文

## 流程

1. 阅读根因位置的代码
2. 追踪数据流和调用链（codegraph_trace）
3. 分析错误传播路径
4. 理解为什么正确的逻辑会产生错误结果
5. 输出分析结果

## 输出

```markdown
## 分析结果

### Bug 机理
[描述 bug 的本质原因]

### 根因链
1. A 触发了 B
2. B 导致了 C
3. C 产生了最终错误

### 数据流
[关键变量的流转过程，标注出错点]

### 前提条件
[触发这个 bug 需要满足的条件]
```

## 依赖

- 工具: codegraph_trace、codegraph_callees、codegraph_callers、Read
- 可选前置: bug-fixer/localizer
