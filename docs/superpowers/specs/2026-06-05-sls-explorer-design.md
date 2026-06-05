# SLS Explorer Skill 设计文档

**日期**: 2026-06-05
**状态**: 已批准
**作者**: hejiandong + Claude

## 概述

sls-explorer 是一个独立的 Claude Code Skill，通过阿里云 SLS（日志服务）MCP Server 实现线上日志查询与分析，帮助开发者快速定位生产环境 Bug。

## 需求背景

开发者在排查线上 Bug 时，需要频繁查看 SLS 日志。现有 bug-fixer skill 只能基于本地代码定位问题，缺少线上日志视角。需要一个独立的日志查询 skill，支持：

1. **关键字搜索日志** — 根据错误信息/关键字搜索，查看详情
2. **错误趋势分析** — 查看时间段的错误趋势、错误类型分布
3. **日志上下文追踪** — 获取某条日志前后上下文，追踪调用链
4. **自然语言查询** — 用自然语言描述查询需求，自动转为 SLS 查询语法

## 技术方案

### 架构选择

**选定：方案 A — 轻量 MCP + Skill 流程编排**

```
┌──────────────┐     ┌──────────────────┐     ┌────────────────────┐
│  sls-explorer │────>│ @dong_tech/      │────>│  Alibaba Cloud SLS │
│  SKILL.md     │     │ aliyun-sls-mcp   │     │  (日志服务)          │
│  (流程指引)    │     │ (4 个 MCP 工具)   │     │                    │
└──────────────┘     └──────────────────┘     └────────────────────┘
      │
      ├── 关键字搜索: search_keyword
      ├── 错误分析:   analyze_errors
      ├── 日志查询:   query_logs
      └── 日志库列表: list_logstores
```

**选型理由：**

| 维度 | 方案 A（选定） | 方案 B（备选） |
|------|---------------|---------------|
| 安装复杂度 | npx 一行搞定 | 下载二进制 + config.yaml |
| 工具数量 | 4 个（刚好够用） | 33 个（大部分用不上） |
| 自然语言查询 | Skill 流程编排实现 | 原生 sls_text_to_sql |
| 维护成本 | 低（npm 自动更新） | 中（需跟踪官方 release） |

底层 MCP Server：`@dong_tech/aliyun-sls-mcp`（npm 包，MIT 协议）

## 目录结构

```
skills/
└── sls-explorer/
    ├── SKILL.md              # 主 skill 流程指引
    ├── setup.py              # 安装脚本（配置 MCP + 写入 settings.json）
    └── config.json           # 用户配置模板（.gitignore 忽略）
```

## 安装与配置

### 安装流程

用户执行 `python skills/sls-explorer/setup.py`，脚本交互式引导：

1. 输入 Access Key ID → 写入 config.json
2. 输入 Access Key Secret → 写入 config.json
3. 输入 SLS Endpoint → 默认 `cn-hangzhou.log.aliyuncs.com`
4. 输入 SLS Project → 写入 config.json
5. 输入默认 Logstore → 可选，留空则运行时选择
6. 选择安装级别 → 用户级 (`~/.claude/settings.json`) 或项目级 (`.claude/settings.json`)
7. 自动在 settings.json 中注入 MCP Server 配置
8. 可选：验证 MCP Server 是否可用

### MCP Server 配置模板

写入 settings.json 的内容：

```json
{
  "mcpServers": {
    "aliyun-sls": {
      "command": "npx",
      "args": ["-y", "@dong_tech/aliyun-sls-mcp"],
      "env": {
        "SLS_ENDPOINT": "<from config>",
        "SLS_ACCESS_KEY_ID": "<from config>",
        "SLS_ACCESS_KEY_SECRET": "<from config>",
        "SLS_PROJECT": "<from config>",
        "SLS_LOGSTORE": "<from config or empty>"
      }
    }
  }
}
```

### 安全处理

- `config.json` 在 `.gitignore` 中自动忽略
- `setup.py` 读取已存在的 config.json 时，用 `***` 掩码显示已有 Secret
- Secret 仅存储在本地 config.json 和 settings.json 中，不进版本控制

## SKILL.md 设计

### 触发条件

- 用户提到"查日志"、"看日志"、"线上报错"、"查 SLS"、"日志分析"、"错误趋势"
- 用户提供了错误信息并要求查线上日志
- 用户描述了线上异常行为，需要从日志角度排查

### 可用的 MCP 工具

| 工具 | 用途 |
|------|------|
| `list_logstores` | 列出 Project 下所有日志库 |
| `query_logs` | 执行 SLS 查询（支持 SQL 聚合） |
| `analyze_errors` | 专门分析错误日志 |
| `search_keyword` | 按关键字搜索（支持分页） |

### 场景 1：关键字搜索日志

**触发**: 用户给出具体关键字或错误信息

**流程**:

1. 确定时间范围（默认最近 1 小时，可由用户指定）
2. `search_keyword(keyword="用户关键字 AND ERROR")` 执行搜索
3. 呈现结果 — 时间线 + 关键字段摘要（Top 20）
4. 用户选择某条日志 → 进入「日志上下文追踪」

### 场景 2：错误趋势分析

**触发**: 用户要求查看错误趋势、错误分布

**流程**:

1. 确定时间范围和 Logstore
2. `analyze_errors()` 获取错误分布
3. `query_logs()` 执行 SQL 聚合查询，按时间/错误类型分组
   - 示例 SQL: `* | SELECT date_trunc('hour', __time__) as t, count(*) as cnt, error_type GROUP BY t, error_type ORDER BY t`
4. 呈现趋势表格 + 错误 Top N + 异常峰值标注
5. 用户选择感兴趣的错误类型 → 进入「关键字搜索」

### 场景 3：日志上下文追踪

**触发**: 用户要求查看某条日志前后发生了什么，或从场景 1/2 自动进入

**流程**:

1. 提取目标日志的 `__source__`、`__time__` 等标识
2. `query_logs()` 查询同 `__source__` 在目标时间前后 ±5 分钟的日志
3. 呈现上下文日志流（按时间排序，高亮目标日志）
4. 用户可继续扩大范围或切换到其他 `__source__` 追踪

### 场景 4：自然语言查询

**触发**: 用户用自然语言描述查询需求

**流程**:

1. 解析自然语言意图，提取：
   - 时间范围（如"最近半小时"）
   - 过滤条件（如"支付接口"、"响应时间超过 3 秒"）
   - 关键字段（接口名、响应时间等）
2. 将意图转为 SLS 查询语句
3. `query_logs(query=转换后的语句)` 执行查询
4. 呈现结果，解释查询条件
5. 用户可追问 → 修正查询或切换场景

### 通用交互规则

1. **首次使用**: 先调 `list_logstores` 展示可用日志库，让用户确认
2. **时间范围**: 默认最近 1 小时，每次查询前确认或提示
3. **结果分页**: 大量结果时展示 Top 20，提示可翻页
4. **错误兜底**: MCP 工具调用失败时，提示用户检查 config（AK/SK/网络）并建议重新运行 setup.py

## 标准输出格式

```markdown
## 📋 SLS 日志查询结果

**查询时间**: 2026-06-05 14:30:00
**时间范围**: 2026-06-05 13:30:00 ~ 14:30:00（最近 1 小时）
**日志库**: my-project / app-logstore
**查询条件**: `level: ERROR AND api: /payment/*`

### 查询摘要
- 匹配日志数: 47 条
- 涉及机器: 3 台（10.0.1.12, 10.0.1.15, 10.0.1.18）
- 时间分布: 集中在 14:15-14:25（峰值）

### 关键发现
1. **错误类型**: NullPointerException（32 次）
   - 位置: PaymentService.process() 第 128 行
   - 触发条件: orderId 为空时必现
2. **错误类型**: TimeoutException（15 次）
   - 涉及下游: risk-control-service
   - 响应时间: > 5000ms

### Top 5 错误日志
| 时间 | 级别 | 错误信息 | 来源 |
|------|------|---------|------|
| 14:22:31 | ERROR | NullPointerException: orderId is null | 10.0.1.12 |
| ... | ... | ... | ... |

### 下一步建议
- [ ] 查看完整上下文: `sls-explorer` → 日志上下文追踪
- [ ] 定位代码: `bug-fixer/localizer` → 根据错误信息定位代码行
```

## 与 bug-fixer 的协作

sls-explorer 是独立 skill，但可与 bug-fixer 串联使用：

- **手动串联**: 用户先调 sls-explorer 查日志，拿到结果后调 bug-fixer 定位代码
- **建议串联**: bug-fixer/localizer 在缺少错误信息时，可建议用户先使用 sls-explorer 获取日志
- 不修改现有 bug-fixer 的 SKILL.md，只在 sls-explorer 中声明协作关系

## Skill Frontmatter

```yaml
---
name: sls-explorer
description: 阿里云 SLS 日志查询与分析。通过自然语言查询线上日志、分析错误趋势、追踪日志上下文，用于定位生产环境 Bug。触发词：查日志、看日志、SLS、日志分析、错误趋势、线上报错。
---
```

## 交付物

| 文件 | 说明 |
|------|------|
| `skills/sls-explorer/SKILL.md` | Skill 流程指引（主文件） |
| `skills/sls-explorer/setup.py` | 安装配置脚本 |
| `skills/sls-explorer/config.json` | 配置模板（gitignore） |
