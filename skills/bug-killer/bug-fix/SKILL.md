---
name: bug-killer/bug-fix
description: Bug 修复执行（待实现）。基于 bug-analyzer 的分析报告执行代码修复。触发词：修复 bug、帮我修、patch
---

# Bug Fix（Bug 修复执行器）

基于 bug-analyzer 的分析报告，执行代码修复。

**当前状态：暂未实现。** 后续版本将支持基于分析报告自动生成修复代码。

## 触发条件

- 用户要求修复已分析完的 bug
- bug-analyzer 已输出分析报告
- 套件 `bug-killer` 编排流程的修复阶段

## 当前行为

当用户要求修复时，告知用户：

> bug-fix 功能暂未实现。当前已生成分析报告，包含建议解决方案。你可以根据报告中的建议方案手动修复，或等待后续版本支持自动修复。

## 依赖

- 前置: `bug-killer/bug-analyzer`（需要分析报告作为输入）
- 外部 skill: `gitlaber`（后续用于查看和提交代码变更）
