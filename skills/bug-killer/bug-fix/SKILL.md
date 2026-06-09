---
name: bug-killer/bug-fix
description: Bug 修复执行 — 根据分析报告编写修复代码和测试用例。待实现。
---

# Bug Fix（Bug 修复器）

基于分析报告，编写修复代码并生成测试建议。

## 状态

⚠️ **待实现** — 当前仅包含框架。

## 触发条件

- 用户要求修复 bug
- 已完成 bug 分析，准备执行修复
- 用户说"帮我修这个 bug"、"写修复代码"

## 输入

- **必须**：问题分析报告（01-问题分析报告.md）
- **推荐**：bug 上下文目录路径

## 计划流程

1. 读取 01-问题分析报告.md 中的解决方案
2. 在 repos/ 目录下的项目中定位需修改的文件
3. 编写修复代码（使用 Edit 工具）
4. 生成测试建议
5. 调用 context-manager.generate_report("fix", ...) 生成修复报告
6. 输出修复结果

## 输出

修复代码变更 + 测试建议，通过 context-manager 生成 02-修复报告.md。

## 依赖

- 工具：Edit、Write、Bash
- 前置：bug-killer/bug-analyzer（分析报告）
- 协作：bug-killer/context-manager（修复报告生成）
