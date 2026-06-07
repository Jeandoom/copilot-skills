# Bug-Killer Restructure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure bug-fixer into bug-killer with integrated observability skills, and rename sls-explorer→slser, jihulab→gitlaber.

**Architecture:** Rename directories via git mv, create new SKILL.md files for bug-killer orchestrator + bug-analyzer + bug-fix placeholder, update all cross-references across the project.

**Tech Stack:** Markdown (SKILL.md), git mv for directory renames, grep for cross-reference updates

---

## File Structure

### Directories renamed via `git mv`

| Old | New |
|-----|-----|
| `skills/bug-fixer/` | `skills/bug-killer/` |
| `skills/sls-explorer/` | `skills/slser/` |
| `skills/jihulab/` | `skills/gitlaber/` |

### New files created

| File | Responsibility |
|------|---------------|
| `skills/bug-killer/SKILL.md` | Orchestrator — triggers bug-analyzer or bug-fix based on user intent |
| `skills/bug-killer/bug-analyzer/SKILL.md` | Core analysis — 5-phase flow integrating slser/langfuser/opser/gitlaber |
| `skills/bug-killer/bug-fix/SKILL.md` | Placeholder — not implemented yet |

### Files deleted (old sub-skills)

- `skills/bug-killer/localizer/SKILL.md` (merged into bug-analyzer)
- `skills/bug-killer/analyzer/SKILL.md` (merged into bug-analyzer)
- `skills/bug-killer/assessor/SKILL.md` (merged into bug-analyzer)
- `skills/bug-killer/fixer/SKILL.md` (replaced by bug-fix)

### Files modified (cross-references)

- `skills/slser/SKILL.md` — update name, references to bug-fixer → bug-killer
- `skills/gitlaber/SKILL.md` — update name only
- `skills/opser/SKILL.md` — no changes needed (no cross-references)
- `skills/skills-collect/SKILL.md` — update jihulab reference
- `README.md` — update all names and descriptions
- `C:\Users\admin\.claude\skills\langfuser\SKILL.md` — update references to sls-explorer→slser, bug-fixer→bug-killer (external file, note in task)

---

### Task 1: Rename sls-explorer → slser

**Files:**
- Rename: `skills/sls-explorer/` → `skills/slser/`
- Modify: `skills/slser/SKILL.md`

- [ ] **Step 1: git mv the directory**

```bash
git mv skills/sls-explorer skills/slser
```

- [ ] **Step 2: Update SKILL.md frontmatter and references**

In `skills/slser/SKILL.md`, replace the frontmatter `name` and all internal path references:

Replace:
```yaml
name: sls-explorer
```
With:
```yaml
name: slser
```

Replace all `skills/sls-explorer/` with `skills/slser/` in the file (setup.py path references).

Replace all `bug-fixer/localizer` with `bug-killer/bug-analyzer` in the file.

Replace:
```
- **bug-fixer/localizer**: 查到错误日志后，可将错误堆栈/异常信息传递给 localizer 定位代码行
- 建议用户串联使用："先用 sls-explorer 查日志 → 再用 bug-fixer 定位代码"
```
With:
```
- **bug-killer/bug-analyzer**: 查到错误日志后，可将日志+traceId 传递给 bug-analyzer 进行全链路分析
- 建议串联使用："先用 slser 查日志拿到 traceId → 用 langfuser 查 LLM 链路 → 用 bug-killer/bug-analyzer 综合分析"
```

- [ ] **Step 3: Commit**

```bash
git add skills/slser/
git commit -m "refactor: rename sls-explorer to slser

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: Rename jihulab → gitlaber

**Files:**
- Rename: `skills/jihulab/` → `skills/gitlaber/`
- Modify: `skills/gitlaber/SKILL.md`

- [ ] **Step 1: git mv the directory**

```bash
git mv skills/jihulab skills/gitlaber
```

- [ ] **Step 2: Update SKILL.md frontmatter only**

In `skills/gitlaber/SKILL.md`, replace the frontmatter name:

Replace:
```yaml
name: jihulab
```
With:
```yaml
name: gitlaber
```

The file keeps its existing content — only the skill name changes. Internal references to `jihulab.py`, `jihulab.com`, etc. stay unchanged (they refer to the GitLab instance and script file, not the skill name).

- [ ] **Step 3: Commit**

```bash
git add skills/gitlaber/
git commit -m "refactor: rename jihulab to gitlaber

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: Rename bug-fixer → bug-killer (directory only, keep old sub-skills temporarily)

**Files:**
- Rename: `skills/bug-fixer/` → `skills/bug-killer/`

- [ ] **Step 1: git mv the directory**

```bash
git mv skills/bug-fixer skills/bug-killer
```

- [ ] **Step 2: Commit the rename**

```bash
git add skills/bug-killer/
git commit -m "refactor: rename bug-fixer to bug-killer (directory rename)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: Delete old sub-skills and create new structure

**Files:**
- Delete: `skills/bug-killer/localizer/SKILL.md`
- Delete: `skills/bug-killer/analyzer/SKILL.md`
- Delete: `skills/bug-killer/assessor/SKILL.md`
- Delete: `skills/bug-killer/fixer/SKILL.md`
- Delete: `skills/bug-killer/localizer/` (empty dir)
- Delete: `skills/bug-killer/analyzer/` (empty dir)
- Delete: `skills/bug-killer/assessor/` (empty dir)
- Delete: `skills/bug-killer/fixer/` (empty dir)

- [ ] **Step 1: Remove old sub-skill directories**

```bash
git rm -r skills/bug-killer/localizer/
git rm -r skills/bug-killer/analyzer/
git rm -r skills/bug-killer/assessor/
git rm -r skills/bug-killer/fixer/
```

- [ ] **Step 2: Commit cleanup**

```bash
git commit -m "refactor: remove old bug-fixer sub-skills (localizer/analyzer/assessor/fixer)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Create bug-killer orchestrator SKILL.md

**Files:**
- Overwrite: `skills/bug-killer/SKILL.md`

- [ ] **Step 1: Write the orchestrator SKILL.md**

Replace the existing `skills/bug-killer/SKILL.md` with:

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add skills/bug-killer/SKILL.md
git commit -m "feat(bug-killer): create orchestrator SKILL.md with 4-skill integration

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: Create bug-analyzer SKILL.md

**Files:**
- Create: `skills/bug-killer/bug-analyzer/SKILL.md`

- [ ] **Step 1: Create the bug-analyzer directory and SKILL.md**

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add skills/bug-killer/bug-analyzer/SKILL.md
git commit -m "feat(bug-killer): create bug-analyzer with 5-phase analysis flow

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: Create bug-fix SKILL.md (placeholder)

**Files:**
- Create: `skills/bug-killer/bug-fix/SKILL.md`

- [ ] **Step 1: Create the bug-fix directory and placeholder SKILL.md**

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add skills/bug-killer/bug-fix/SKILL.md
git commit -m "feat(bug-killer): add bug-fix placeholder SKILL.md

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 8: Update cross-references in skills-collect

**Files:**
- Modify: `skills/skills-collect/SKILL.md`

- [ ] **Step 1: Update jihulab reference**

In `skills/skills-collect/SKILL.md`, find the reference to `jihulab` and replace with `gitlaber`:

Replace:
```
- **必须**：skill 名称（如 `patent`、`jihulab`）
```
With:
```
- **必须**：skill 名称（如 `patent`、`gitlaber`）
```

- [ ] **Step 2: Commit**

```bash
git add skills/skills-collect/SKILL.md
git commit -m "refactor: update skills-collect reference from jihulab to gitlaber

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 9: Update README.md

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update directory structure section**

Replace the directory listing block. The current text references `jihulab/`, `bug-fixer/`, `sls-explorer/`. Replace with:

```
│   ├── gitlaber/           # GitLab 源码查询 skill（原 jihulab）
│   ├── patent/             # 专利文档生成 skill
│   ├── skills-collect/     # Skill 集成与更新工具
│   ├── bug-killer/         # Bug 全链路分析与修复套件
│   │   ├── bug-analyzer/   #   子 skill：集成 slser/langfuser/opser/gitlaber
│   │   └── bug-fix/        #   子 skill：修复执行（待实现）
│   ├── slser/              # 阿里云 SLS 日志查询 skill（原 sls-explorer）
│   └── opser/              # Ops 平台部署信息查询 skill
```

- [ ] **Step 2: Update trigger words table**

Replace:
```
| **patent** | "写专利"、"专利文档"、"对比代码生成专利" |
| **jihulab** | "查看 jihulab 上的代码"、"查看提交记录" |
| **bug-fixer** | "帮我定位这个 bug"、"分析这个异常" |
| **sls-explorer** | "查日志"、"看日志"、"SLS"、"线上报错"、"日志分析" |
| **skills-collect** | "集成 skill"、"更新 skill"、"skill 同步" |
```
With:
```
| **patent** | "写专利"、"专利文档"、"对比代码生成专利" |
| **gitlaber** | "查看 jihulab 上的代码"、"查看提交记录"、"查看源码" |
| **bug-killer** | "帮我定位这个 bug"、"分析这个异常"、"根因分析"、"排查问题" |
| **slser** | "查日志"、"看日志"、"SLS"、"线上报错"、"日志分析" |
| **opser** | "ops"、"部署信息"、"git分支"、"哪个分支"、"环境" |
| **skills-collect** | "集成 skill"、"更新 skill"、"skill 同步" |
```

- [ ] **Step 3: Update skill list table**

Replace:
```
| [jihulab](skills/jihulab/) | Jihulab (GitLab) 代码查询与变更记录 | 已就绪 |
| [patent](skills/patent/) | 代码对比 → 创新点识别 → 专利文档生成 | 已就绪 |
| [skills-collect](skills/skills-collect/) | 自动化 skill 集成与更新（依赖收集+路径定制） | 已就绪 |
| [bug-fixer](skills/bug-fixer/) | Bug 定位/分析/评估/修复套件 | localizer 已就绪 |
| [sls-explorer](skills/sls-explorer/) | 阿里云 SLS 日志查询与分析（关键字搜索/错误趋势/上下文追踪/自然语言查询） | 已就绪 |
```
With:
```
| [gitlaber](skills/gitlaber/) | GitLab 源码查询与代码拉取 | 已就绪 |
| [patent](skills/patent/) | 代码对比 → 创新点识别 → 专利文档生成 | 已就绪 |
| [skills-collect](skills/skills-collect/) | 自动化 skill 集成与更新（依赖收集+路径定制） | 已就绪 |
| [bug-killer](skills/bug-killer/) | Bug 全链路分析（集成 slser/langfuser/opser/gitlaber） | bug-analyzer 已就绪 |
| [slser](skills/slser/) | 阿里云 SLS 日志查询与分析 | 已就绪 |
| [opser](skills/opser/) | Ops 平台部署信息查询（git 仓库/分支/版本） | 已就绪 |
```

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: update README for bug-killer restructure and skill renames

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 10: Verify install script and final smoke test

**Files:**
- No file changes, verification only

- [ ] **Step 1: Verify install script sees all renamed skills**

Run: `python scripts/install.py --list`
Expected: Shows `bug-killer`, `gitlaber`, `slser`, `opser`, `patent`, `skills-collect` (no `bug-fixer`, `jihulab`, `sls-explorer`)

- [ ] **Step 2: Verify SKILL.md frontmatter names**

Run:
```bash
grep -r "^name:" skills/*/SKILL.md skills/bug-killer/*/SKILL.md
```
Expected:
```
skills/bug-killer/SKILL.md:name: bug-killer
skills/bug-killer/bug-analyzer/SKILL.md:name: bug-killer/bug-analyzer
skills/bug-killer/bug-fix/SKILL.md:name: bug-killer/bug-fix
skills/gitlaber/SKILL.md:name: gitlaber
skills/opser/SKILL.md:name: opser
skills/patent/SKILL.md:name: patent
skills/skills-collect/SKILL.md:name: skills-collect
skills/slser/SKILL.md:name: slser
```

- [ ] **Step 3: Verify no stale references remain**

Run:
```bash
grep -r "bug-fixer\|sls-explorer" skills/ README.md --include="*.md"
```
Expected: No output (all old references removed)

- [ ] **Step 4: Commit if any fixes needed, otherwise done**
