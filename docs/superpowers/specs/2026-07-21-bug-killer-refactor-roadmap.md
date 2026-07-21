# bug-killer 重构 Roadmap

> 2026-07-21 · 总纲设计（各 plugin/skill 后续单独走 spec → plan → impl）

---

## Context（为什么重构）

当前 bug-killer 套件（bug-killer 编排器 + context-manager 持久化层 + bug-analyzer 分析器 + bug-fixer 修复器）存在三个问题：

1. **bug-analyzer 职责过载**——单个 skill 承担信息收集、日志采集、环境确认、源码分析、根因综合 5 个阶段，SKILL.md 臃肿，难独立复用。
2. **context-manager 强耦合**——唯一的持久化层，7 个操作接口被所有 skill 依赖，是套件里耦合度最高的组件，改动牵一发动全身。
3. **bug-fix 与分析割裂**——修复链路和分析链路共享 context.json 但各自维护续查映射，易不一致。

**目标**：拆出两个独立 plugin（`maycur-ai-analyzer` 4 skill + `maycur-ai-coder` 2 skill），去中心化上下文（每个 skill 自管物料），bug-killer 瘦身为薄编排器。每个 skill 支持独立执行（用户补上下文）和编排执行（读上游物料）双模式。

**执行节奏**：本文件是总纲（架构 + 边界 + 优先级 + 各 skill 方案概要）。每个 plugin/skill 单独走 `spec → plan → impl`，逐个确认职责和接口后实现——不一次性铺开。

---

## 新架构总览

### 目录结构（skill 组约定，同 bug-killer 现状）

```
skills/maycur-ai-analyzer/              ← plugin 1（无状态分析，4 skill）
├── bug-clue-analyzer/SKILL.md          缺陷线索：信息收集 + 线索提取
├── log-analyzer/SKILL.md               日志分析：slser + langfuser（路径 A/B/C）
├── code-analyzer/SKILL.md              代码分析：read/codegraph/gitlaber
└── root-cause-analyzer/SKILL.md        根因综合：数据流/根因链/方案/置信度

skills/maycur-ai-coder/                 ← plugin 2（代码操作，2 skill）
├── code-manager/SKILL.md               代码管理：env→repo确认/clone/分支/commit/push-MR
└── code-dever/SKILL.md                 代码开发：方案确认→Edit（半自动约束）

skills/bug-killer/                      ← 编排套件（重写）
├── SKILL.md                            薄编排器：建目录 + 按序调度 + 汇总报告
└──（context-manager 删除）
```

frontmatter `name` 用全名（如 `maycur-ai-bug-clue-analyzer`、`maycur-ai-root-cause-analyzer`），目录用短名——与现有 `bug-killer/bug-analyzer` 同构。

### 新旧职责映射

| 旧组件 | 旧职责 | 新归属 |
|--------|--------|--------|
| bug-analyzer 阶段1 信息收集 | 提取线索 | **bug-clue-analyzer** |
| bug-analyzer 阶段2 日志采集(路径A/B/C) | 日志/trace 分析 | **log-analyzer** |
| bug-analyzer 阶段4 源码分析 | 代码定位/数据流 | **code-analyzer** |
| bug-analyzer 阶段5 综合结论 | 根因链/方案 | **root-cause-analyzer** |
| context-manager.confirm_environment | env→repo/branch | **code-manager** |
| context-manager.fetch_repos | git clone/pull | **code-manager** |
| bug-fix ①②③（方案/分支/Edit） | 代码变更 | **code-dever** |
| bug-fix ④⑤（commit/push-MR） | git 提交流程 | **code-manager** |
| context-manager.create_context/save_evidence/generate_report/update_status/resume | 状态机+报告 | **各 skill 自管**（去中心化） |
| bug-killer 8步编排 | 调度 | **bug-killer 薄编排器**（瘦身） |

**消失的组件**：`bug-analyzer`（拆成 4）、`bug-fix`（拆成 code-manager+code-dever）、`context-manager`（去中心化，状态机职责分散到各 skill + bug-killer 编排器）。

---

## 去中心化上下文模型

### 物料目录布局

不再有 `context.json` 总状态机。每个 skill 在 bug 目录下有自己的物料区：

```
bugs/bug-{yyyyMMdd}-{slug}/
├── clue/                  ← bug-clue-analyzer 产出
│   ├── clue.md            （线索摘要：entCode/单据号/环境/异常/traceId/时间窗/日志查询建议）
│   └── {tb_id}.md         （TB 方式时额外产出：TB 完整信息文档）
├── logs/                  ← log-analyzer 产出
│   ├── langfuse-trace.json
│   └── sls-logs.json
├── code/                  ← code-analyzer 产出
│   └── code-analysis.md   （定位/数据流/疑似根因点）
├── root-cause/            ← root-cause-analyzer 产出
│   └── root-cause.md      （根因链/数据流/解决方案/置信度）
├── repos/                 ← code-manager 拉的代码（多 skill 共享读）
│   └── {project}/
└── reports/               ← bug-killer 编排器汇总
    ├── 01-问题分析报告.md
    └── 02-修复报告.md
```

### 跨 skill 数据传递：物料文件

skill 间不共享状态，通过**约定的物料文件**传递。每个 skill 的 SKILL.md 明确三件事：**输入**（读什么）、**处理**（干什么）、**物料**（产出什么）。

| skill | 输入（读） | 物料（写） |
|-------|-----------|-----------|
| **bug-clue-analyzer** | tb id（TB 方式）或用户对话；调 tb skill `QueryTaskV3` | `clue/clue.md` + `clue/{tb_id}.md`（TB 方式） |
| **log-analyzer** | `clue/clue.md` | `logs/*.json` |
| **code-manager**（拉代码） | `clue/clue.md`（env→repo） | `repos/{project}/` |
| **code-analyzer** | `repos/` + `clue/` + `logs/` | `code/code-analysis.md` |
| **root-cause-analyzer** | `logs/` + `code/` + `clue/` | `root-cause/root-cause.md` |
| **code-dever** | `root-cause/root-cause.md` | 代码变更 + `reports/02-修复报告.md` |
| **bug-killer 编排器** | 所有物料 | `reports/01-问题分析报告.md`（汇总） |

### skill 双模式执行

每个 skill 支持两种执行模式（**例外：bug-clue-analyzer 不支持独立使用**，只在 bug-killer 编排下跑——它是链路起点，但仍会与用户对话收集信息）：

| 模式 | 输入来源 | 触发 |
|------|---------|------|
| **编排模式** | 读 bug 目录的上游物料文件 | bug-killer 调度 |
| **独立模式** | 用户对话提供 / 用户指定已有物料 | 用户单独调用（bug-clue 除外） |

**探测约定**：skill 启动时先探测 bug 目录（`bugs/bug-{id}/` 是否存在 + 上游物料是否齐备）：
- 上游物料齐备 → 编排模式，读文件
- 缺失或无 bug 目录 → 独立模式，用 AskUserQuestion 补齐依赖上下文，自建临时物料区或用户指定输出目录

---

## bug-killer 薄编排器

去中心化 + skill 自执行后，bug-killer 编排器职责大幅收窄：

```
bug-killer 编排器
  ① 解析输入 + 判断意图（仅分析 / 分析+修复 / 续查）
  ② 建 bug 目录骨架（mkdir，无 context.json）
  ③ 按序调度（只传 bug 目录路径，不传数据）:
     bug-clue-analyzer → log-analyzer → code-manager(拉码) → code-analyzer → root-cause-analyzer
  ④ 汇总 reports/01-问题分析报告.md（读各 skill 物料拼装）
  ⑤（可选）code-manager(建分支) → code-dever(Edit) → code-manager(commit/push-MR)
  ⑥ 汇总 reports/02-修复报告.md
```

**编排器不再做**：context.json 读写、证据落盘、状态机、报告模板填充——下沉到各 skill 自管。只剩「建目录 + 按序调度 + 汇总报告」。

### 续查逻辑（扫物料推断）

编排器续查时扫 bug 目录，找第一个缺失物料的 skill 从那续：

```
clue/clue.md 在？    → 否：从 bug-clue-analyzer 续
logs/* 在？          → 否：从 log-analyzer 续
repos/*/ 在？        → 否：从 code-manager(拉码) 续
code/code-analysis.md 在？ → 否：从 code-analyzer 续
root-cause/root-cause.md 在？ → 否：从 root-cause-analyzer 续
全在且用户要修复     → 从 code-dever 续
```

---

## maycur-ai-coder/code-dever 半自动约束

code-dever 执行代码变更前**先做规模检查**：

| 维度 | 阈值 | 超限处理 |
|------|------|---------|
| 涉及文件数 | ≤ 5 | 超限 → 停止 Edit，转人工审核 |
| 单文件修改行数 | ≤ 10 行/文件 | 超限 → 该文件转人工 |
| 新增代码行数 | ≤ 50 行（总计） | 超限 → 转人工审核 |

**执行流程**：
1. 读 `root-cause/root-cause.md` 的解决方案
2. **预评估规模**：列拟改文件 + 估行数，与阈值对比
3. 三种结果：
   - 全部在阈值内 → 正常 Edit + commit（自动）
   - 部分超限 → 阈值内自动改，超限文件列清单 + 原因，提示人工
   - 全部超限 → 不自动改，输出完整方案文档供人工执行
4. `reports/02-修复报告.md` 标注「自动完成 / 部分人工 / 全人工」及原因

---

## 优先级

| 批次 | 内容 | 理由 |
|------|------|------|
| **P0** | maycur-ai-analyzer plugin（4 analyzer） | 核心分析能力，bug-killer 依赖 |
| **P0** | bug-killer 编排器重写 + 续查 | 串联 analyzer，最小可用闭环 |
| **P1** | maycur-ai-coder plugin（code-manager + code-dever） | 修复链路，依赖 analyzer 产出 |
| **P2** | 迁移/清理旧 bug-analyzer、bug-fix、context-manager | 新架构稳定后再删 |

P0 内部顺序：先建 analyzer 4 skill（bug-clue → log → code → root-cause，按数据流），再重写 bug-killer 编排器串联。analyzer 能独立执行时即可验证，不依赖编排器。

---

## 各 skill 方案概要（roadmap 级，实现时单独 spec）

### maycur-ai-analyzer plugin

**maycur-ai-bug-clue-analyzer**（缺陷线索）⚠️ 不支持独立使用，只在 bug-killer 编排下跑

两种信息收集方式：
- **TB 方式**（用户提供 tb id）：Claude 调 tb skill `QueryTaskV3` 获取 TB 详情 → 从 TB 内容提取字段 + 推断环境
- **对话方式**（无 tb id）：与用户连续对话提取 + 推断环境

收集逻辑（优先级）：
1. 若对话或 TB 信息中出现 **traceId** → 立即结束收集，直接进日志分析阶段（不多轮对话）
2. 若有 TB → 重点提取：异常代码/异常提示（便于日志查询）→ 其次 entCode/单据号/环境（唯一性 + 日志范围+关键字）
3. 以上都没有 → 向用户索取

**必填校验**（脚本 `collect_clue.py` 执行）：
- 有 traceId → 通过
- 否则必须：`entCode` + `环境` + (`单据号` OR `异常信息`) 齐全，否则报错列出缺失项

**字段集**：tb_id / entCode（企业号）/ 单据号 / 环境 / 异常代码 / 异常提示 / traceId / 时间窗

**时间窗计算**：
- 有 TB（取 TB 发生时间，优先自定义字段回退创建时间）：`from = TB时间 - 1天`，`to = TB发生时间`
- 无 TB：`from = now - 48h`，`to = now`

**Claude/脚本分工**（tb 是 MCP，脚本调不了）：
- Claude：调 tb skill 查 TB + 语义提取字段
- 脚本 `collect_clue.py`：必填校验 + 时间窗计算 + 生成 `clue.md`

**单一路径**：只有"查日志（sls + langfuser）"，无 A/B/C/D 多路径；log-analyzer 按 clue.md 的关键字/traceId 组织查询。

- 物料：`clue/clue.md`（必有）+ `clue/{tb_id}.md`（TB 方式时额外产出，TB 完整信息文档）
- 依赖：tb skill（TB 方式）、collect_clue.py 脚本

**maycur-ai-log-analyzer**（日志分析）
- 输入：`clue/clue.md`（读 entCode/单据号/异常关键字/traceId/时间窗/环境）
- 处理：slser + langfuser 日志/trace 采集分析，**单一路径**——按 clue.md 的关键字和 traceId 组织查询（有 traceId 优先按 traceId 查，否则按 entCode+单据号+异常关键字+时间窗查）
- 物料：`logs/langfuse-trace.json` + `logs/sls-logs.json`
- 依赖：slser、langfuser

**maycur-ai-code-analyzer**（代码分析）
- 输入：`repos/` + `clue/` + `logs/`
- 处理：read/codegraph/gitlaber 定位代码 + 数据流分析 + 疑似根因点 + 同类隐患 grep
- 物料：`code/code-analysis.md`
- 依赖：codegraph、gitlaber(fallback)

**maycur-ai-root-cause-analyzer**（根因综合）
- 输入：`logs/` + `code/` + `clue/`
- 处理：综合日志证据 + 代码定位，输出根因链 / 数据流 / 解决方案 / 置信度
- 物料：`root-cause/root-cause.md`
- 依赖：无（综合上游物料）

### maycur-ai-coder plugin

**maycur-ai-code-manager**（代码管理）
- 输入：`clue/clue.md`（env→repo 确认）或独立模式用户给项目+环境
- 处理：opser git-info 确认仓库分支 → git clone/pull 到 `repos/` →（修复阶段）建 bugfix 分支 → commit → push/MR(gitlaber)
- 物料：`repos/{project}/`；修复阶段产出 commit hash + push 状态
- 依赖：opser、gitlaber

**maycur-ai-code-dever**（代码开发）
- 输入：`root-cause/root-cause.md`
- 处理：方案确认 → 规模预评估（半自动约束）→ Edit 变更 → 生成修复报告
- 物料：代码变更 + `reports/02-修复报告.md`
- 依赖：root-cause-analyzer 产出

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：去中心化模型与双模式、续查逻辑、编排器瘦身一致；bug-clue 特例（不支持独立、单一路径、TB 集成）已在双模式节和方案概要标注
- [x] scope 合理：总纲 + 各 plugin/skill 单独 spec，不一次性铺开
- [x] 无歧义：物料目录命名、双模式探测约定、半自动约束阈值、bug-clue 必填校验与时间窗均已明确
- [x] 旧组件去向明确：bug-analyzer/bug-fix/context-manager 在 P2 清理
