# Skills 性能优化 Roadmap

> 2026-07-20 · 总纲设计（各 skill 后续单独走 spec → plan → impl）

---

## Context（为什么做）

本项目 18 个 skill 中，大量业务逻辑以**内联 bash/python 代码块**写在 SKILL.md 里。量化发现：

- **yuquer**：618 行 SKILL.md，19 个代码块，0 个可复用脚本
- **langfuser**：409 行，15 个代码块（13 个 python），仅 1 个 setup 脚本，无运行时脚本
- **skills-push**：236 行，7 个代码块，0 脚本

每次调用这些 skill，Claude 都要从 SKILL.md 重新理解并拼出执行代码——**烧 token（单次调用多消耗数千 token）又慢**。已有脚本架构的 skill（jenkinser/opser/gitlaber/stock-analysis）则没有这个问题：SKILL.md 只留触发词和调用示例，业务逻辑在脚本里。

**目标**：将各 skill 的常用业务操作封装成可复用 Python CLI 脚本，SKILL.md 降级为「场景 → 命令」映射，单次调用省 60-80% token 并显著提速。

**执行节奏**：本文件是**总纲**（规范 + 优先级 + 各 skill 方案概要）。每个 skill 单独走 `spec → plan → impl`，逐个确认业务范围和封装方案后实现——不一次性铺开。

---

## 统一封装规范

所有 skill 封装遵循同一标准，以现有 **jenkinser/opser** 为参考样板。

### 目录结构

```
skills/<skill>/
├── SKILL.md              # 只留：触发词 + 业务场景 → CLI 调用示例
├── references/           # 可选：详细文档、安装指南
└── scripts/
    └── <skill>.py        # 主 CLI，子命令对应业务操作
```

### CLI 设计原则

1. **子命令对应业务操作**，不暴露原子 API 细节
   - ✅ `langfuser.py find-errors --env SIT --since 24h`
   - ❌ `langfuser.py trace list`（太原子，Claude 仍需组合）
2. **输出**：默认人类可读（Markdown 表格/列表），`--json` 切换机器可读
3. **错误**：统一 `handle_error()` 友好提示 + 退出码（参考 jenkinser.py）
4. **凭证**：走共享凭证库 `scripts/credentials`（已建成，优先级链 env > 项目级 .env > 用户级 .env）
5. **Windows GBK 修复**：`main()` 首行 `sys.stdout.reconfigure(encoding="utf-8")`，解决 emoji/中文输出报错（ jenkinser/opser 当前 bug）
6. **路径解析**：`REPO_ROOT = Path(__file__).resolve().parent*N`，注意各 skill 嵌套深度不同（slser setup.py 是 parent*3，scripts/ 下的是 parent*4）

### 质量标准（每个封装 skill 必须满足）

- [ ] 每个封装脚本配 `tests/test_<skill>.py`
- [ ] SKILL.md 删除内联 bash/python 代码块，改成「场景 → 命令」映射表
- [ ] 脚本可独立运行、可单测
- [ ] Windows GBK 编码无报错
- [ ] 凭证缺失时给出明确的 `python -m scripts.credentials setup <skill>` 提示

---

## 优先级总览

按**用户使用频率**排序（用户确认的高频 skill 为 P0）。

| 批次 | skill | 现状 | 工作量 |
|------|-------|------|--------|
| **P0** | jenkinser | 已有脚本，GBK bug | 小（增量） |
| **P0** | opser | 已有脚本，GBK bug | 小（增量） |
| **P0** | langfuser | 0 运行时脚本，13 内联 py 块 | 大（新建 CLI） |
| **P0** | slser | MCP 未启用，重构为协调器 | 中（重构） |
| P1 | yuquer | 618 行内联，0 脚本 | 大（新建 CLI） |
| P1 | skills-push | 236 行内联 | 中 |
| P1 | patent | 375 行 | 评估后定 |
| P2 | bug-killer/*、skills-collect、skills-evolve、patent-report、tb、stock-analysis、apifoxer、gitlaber | 文档型或已有脚本 | 暂不动 |

---

## P0 详细方案

### 1. jenkinser（增量优化）

**现状**：已有 `jenkinser.py`（jobs/deploy/status/log），架构良好。

**优化点**：
- GBK 编码修复（`main()` 加 stdout reconfigure）——当前 `jobs` 输出 emoji 状态符报错
- 补 `wait` 子命令：异步部署轮询独立化（当前轮询逻辑埋在 deploy 里）

**SKILL.md 调整**：保留现状（已是好样板），仅同步编码修复说明。

### 2. opser（增量优化）

**现状**：已有 `opser.py`（products/projects/clusters/deployments/git-info/login）。

**优化点**：
- GBK 编码修复
- 补 `find` 子命令：项目模糊搜索快捷命令（封装 find_by_name + 输出候选列表）

**SKILL.md 调整**：保留现状，同步编码修复。

### 3. langfuser（新建 CLI）— 本批重点

**现状**：409 行 SKILL.md，13 个内联 python 块，**无运行时脚本**。SKILL.md 里沉淀了 10 条 Langfuse SDK 踩坑记录（分页用 page=N、observations 是 ID 字符串等），每次查询 Claude 都要重新理解和规避。

**封装方案**：新建 `scripts/langfuser.py`，子命令：

| 子命令 | 业务操作 | 封装的痛点 |
|--------|---------|-----------|
| `trace` | 按 traceId / tags / session / user 查询 | 单数 API、trace_id 参数名 |
| `find-errors` | 时间范围 + 环境内查失败 traces | list 返回 observation 是 ID 字符串，必须逐条 trace.get；分页 page=N |
| `session` | 会话历史查询 | session_id 过滤 |
| `metrics` | 性能指标（latency/cost/token） | metrics API JSON 查询构造 |

**关键**：把 10 条 SDK 踩坑固化进脚本实现，SKILL.md 只留触发词和命令示例。

**凭证**：复用共享凭证库 `LANGFUSE_*`（已完成）。

### 4. slser（重构为协调器 + 安装器）

**现状问题**：原设计用第三方 MCP server `@dong_tech/aliyun-sls-mcp`，但 MCP **从未真正启用**（配在 `.mcp.json` 但未在 `enabledMcpjsonServers` 批准），slser 实际从未成功工作。

**新架构**（协调器 + 安装器）：

```
slser（协调器 + 安装器）
  ├─ 1. 安装 alibabacloud-sls-query skill：检测 agent 类型 → 下载 GitHub Release → 解压 → 装到对应目录
  ├─ 2. 依赖检查：aliyun CLI >= 3.3.8、插件、凭证 profile（绝不读/echo AK/SK）
  ├─ 3. 信息收集：项目 + 环境 + 日期范围（默认 48h）
  │     └─ 缺失项 → 动态列举可用 project/logstore 给用户选
  └─ 4. 委托查询：调用 alibabacloud-sls-query skill 执行
                          ↓
                  aliyun CLI → SLS API（凭证: aliyun configure profile）
```

**底层依赖**：阿里官方 `alibabacloud-sls-query` skill，通过 `aliyun` CLI 调 SLS API。安装参考 `references/alibabacloud-sls-query-install-guide.md`。

**slser 新职责**：

1. **安装 alibabacloud-sls-query skill**（按 agent 类型装到对应位置）：

   | Agent | 项目级目录 | 用户级目录 |
   |-------|-----------|-----------|
   | Claude Code | `.claude/skills` | `~/.claude/skills` |
   | Codex | `.agents/skills` | `~/.agents/skills` |
   | Qoder | `.qoder/skills` | `~/.qoder/skills` |
   | QwenCode | `.qwen/skills` | `~/.qwen/skills` |
   | OpenClaw | `.openclaw/skills` | `~/.openclaw/skills` |

   ⚠️ **注意**：此映射表与本项目 `install.py` 的 PLATFORMS **不一致**（install.py 的 codex 是 `.codex/skills`，且只支持 4 平台）。slser **不复用 install.py**，用自己的 agent→目录映射表。安装源：GitHub Release `aliyun/alibabacloud-aiops-skills` tag `alibabacloud-sls-query-0.0.1`。

2. **依赖检查**：`aliyun` CLI ≥ 3.3.8、`aliyun plugin update`、`aliyun configure list` 有有效 profile。**绝不读/echo AK/SK**（alibabacloud-sls-query 的安全规则），只用 `aliyun configure list` 看状态。
3. **信息核实**：项目、环境、日期范围（默认最近 48 小时）。
4. **动态发现**：环境（prod/sit/uat）**不预设映射规则**——用户未指定时，调 alibabacloud-sls-query 列举可用 project/logstore，让用户选。

**实现形态**：slser 是**文档型协调器 + 安装/检查脚本**，不做查询逻辑封装：
- 重写 SKILL.md：协调流程（安装 → 依赖检查 → 信息收集 → 委托查询）
- 新建 `scripts/install_sls_query.py`：检测 agent 类型 + 下载解压 + 装到对应目录 + 依赖检查
- **不是** Python CLI 封装查询逻辑（那是 alibabacloud-sls-query 的职责）

**需清理的旧物**：
- `~/.claude/.mcp.json` 的 `aliyun-sls` 条目
- slser `setup.py` 的 MCP 注入逻辑（改为 install_sls_query.py）
- 共享凭证库 `SLS_*` 字段（改用 aliyun CLI profile，不再需要）

---

## P1 / P2 概要

**P1**（P0 完成后逐个走 spec）：
- **yuquer**：新建 `yuquer.py`（search/list/read/create/update/download/toc）。封装 13 个 bash + 6 个 python 内联块。
- **skills-push**：新建 `skills_push.py`，collect/push 流程脚本化。
- **patent**：先评估现有脚本覆盖度，定缺口。

**P2**（暂不动，按需启动）：
- 已有良好脚本：stock-analysis（11 脚本，最完整）、gitlaber、apifoxer（纯内联但低频）
- 文档型/编排型：bug-killer/*（编排其他 skill）、skills-collect、skills-evolve、patent-report
- tb（Teambition MCP 型，独立处理）

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：封装规范与各 skill 方案对齐（凭证走共享库、GBK 修复、CLI 粒度）
- [x] scope 合理：这是总纲，各 skill 单独 spec，不一次性铺开
- [x] 无歧义：slser 的"环境动态发现"明确为不预设映射；langfuser 子命令对应业务操作
