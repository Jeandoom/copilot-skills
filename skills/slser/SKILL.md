---
name: slser
description: 阿里云 SLS 日志查询协调器。负责安装/检查 alibabacloud-sls-query skill 与 aliyun CLI 依赖，收集项目/环境/日期范围后委托 alibabacloud-sls-query 执行查询。触发词：查日志、看日志、SLS、日志分析、错误趋势、线上报错。
---

# slser — SLS 日志查询协调器

slser **不直接查询日志**。它负责：① 装好底层 skill 和依赖；② 收集查询所需信息；③ 委托 `alibabacloud-sls-query` skill 执行实际查询。

## 触发条件

用户提到"查日志"、"看日志"、"线上报错"、"查 SLS"、"日志分析"、"错误趋势"，或给出错误信息要查线上日志。

## 协调流程

### 步骤 ① 安装与依赖检查

首次使用时，确保 `alibabacloud-sls-query` skill 已装、aliyun CLI 可用：

```bash
python <skill-dir>/scripts/install_sls_query.py
```

脚本会：
- 检测当前 agent 类型，把 `alibabacloud-sls-query` skill 装到对应 skills 目录
- 检查 `aliyun` CLI ≥ 3.3.8

装完后**重启 Claude Code** 加载新 skill。若脚本提示 aliyun CLI 未装，参考 `references/alibabacloud-sls-query-install-guide.md`。

⚠️ **安全**：凭证用 `aliyun configure list` 检查，**绝不**在对话里读/贴 AK/SK。

### 步骤 ② 信息收集（必须三项齐全）

用 AskUserQuestion 一次性确认：

| 项 | 必填 | 默认 |
|----|------|------|
| 项目（SLS project） | ✅ | 无 |
| 环境（prod/sit/uat 等） | ✅ | 无 |
| 日期范围 | ✅ | **最近 48 小时** |

**用户未提供项目/环境时**：调用 `alibabacloud-sls-query` skill 列出当前凭证下可用的 project / logstore，用 AskUserQuestion 给用户选。**不预设环境→资源映射**——动态发现。

### 步骤 ③ 委托查询

三项信息齐全后，调用 `alibabacloud-sls-query` skill 执行查询。把收集到的项目、logstore（按环境动态确定的）、日期范围传给它。查询语法、SQL/SPL 构造、结果解读都由 `alibabacloud-sls-query` 负责。

## 边界

- slser **不做**查询逻辑封装（那是 alibabacloud-sls-query 的职责）
- slser **不碰** AK/SK（走 aliyun CLI profile）
- 禁止自主扩大查询范围（时间窗、logstore）——须先问用户

## 与其他 skill 协作

- **bug-killer/bug-analyzer**：从错误堆栈提取关键字 → slser 收集信息 → alibabacloud-sls-query 查日志
- **langfuser**：日志拿到 traceId → langfuser 查 LLM 调用链
