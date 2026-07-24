# maycur-ai-code-analyzer 设计 Spec

> 2026-07-23 · bug-killer 重构 P0 第三个 skill

---

## Context

bug-killer 重构（roadmap: `2026-07-21-bug-killer-refactor-roadmap.md`）把旧 bug-analyzer 拆成 4 个 analyzer。code-analyzer 是**链路第三环**——消费 `clue/clue.md` + `logs/*.json`，定位涉及的项目与代码位置，梳理数据流，给出疑似根因点，产出 `code/code-analysis.md` 供下游 root-cause-analyzer 消费。

旧 bug-analyzer 阶段4（源码分析）混合了在线查询 + 本地猜测，分支靠人工指定，效率低且易脱节。新 skill 强制走 **opser 确认真实分支 + gitlaber 拉取到本地 + codegraph 索引** 的工业化流程，拒绝在线逐文件查询。

---

## Claude vs 脚本分工

| 角色 | 职责 |
|------|------|
| **Claude**（SKILL.md 流程） | 读 clue/logs 提项目 → 调 opser 拿真实分支 → 调 gitlaber fetch/pull 到 repos/ → codegraph init → 用 codegraph/Read 分析 → 写 code-analysis.md |
| **无 Python 脚本** | 代码语义分析、数据流梳理、疑似根因点定位都是 Claude 强项，不写脚本 |

---

## 代码准备流程（opser + gitlaber fetch + codegraph init）

### ① 提取涉及项目

从上游物料提取项目线索：
- `clue/clue.md` — 项目名字段（若 bug-clue 已识别）
- `logs/sls-logs.json` — 日志中的服务名/项目名
- `logs/langfuse-trace.json` — trace metadata 中的 service.name
- 独立模式：用户直接给

### ② 对每个项目执行「分支确认 + 拉取 + 索引」

```bash
# 1. opser 确认真实分支（基于环境+项目，来自 Ops 部署平台）
python <opser-dir>/scripts/opser.py git-info --project <P> --env <E>
# 返回 Markdown 表格：git 仓库地址 + 分支 + commit

# 2. gitlaber 拉取代码到 repos/{project}/
python <gitlaber-dir>/jihulab.py fetch <group/project> --branch <opser返回的分支>
#   - 不存在 → clone
#   - 已存在 → pull

# 3. 检查 codegraph 可用性
codegraph --version 2>/dev/null  # 或检查 .codegraph/ 是否存在

# 4. codegraph 索引（若可用且 repos/{project}/.codegraph/ 不存在）
cd <bug_dir>/repos/{project} && codegraph init -i
```

**关键约束**：
- opser 是**分支真相源**（基于实际部署信息），gitlaber 的 `env set` 手动映射不再使用
- opser 查询失败 → 报错让用户确认，不 fallback 到猜分支
- **禁止 `gitlaber file` / `gitlaber commits` 在线查询**（性能差、token 贵）—— 必须先 fetch 到本地

---

## 代码分析优先级

| 优先级 | 条件 | 工具 |
|--------|------|------|
| 1 | `repos/{project}/.codegraph/` 存在 | **codegraph MCP**（AST 索引，结构化查询） |
| 2 | repos 有代码但无 .codegraph | **Read / Grep**（fallback） |
| 3 | repos 空 + opser/gitlaber 拉取失败 | 报错，不臆测 |

codegraph 优先 query：
- `codegraph_search` — 找符号定义
- `codegraph_callers` / `codegraph_callees` — 调用关系
- `codegraph_trace` — 跨函数数据流
- `codegraph_context` — 任务相关上下文

---

## 分析输入源

code-analyzer 综合多源信息定位代码：

| 来源 | 提取什么 |
|------|----------|
| `clue/clue.md` | 异常关键字（NPE/timeout）、entCode、env、项目名 |
| `logs/sls-logs.json` | 堆栈中的文件:行号、logger 名、service.name |
| `logs/langfuse-trace.json` | trace 中的 observation name → 代码函数映射 |
| `logs/discovered_trace_ids` | 跨系统关联键 |
| 用户输入（独立模式） | 项目名 + 环境 + 异常描述 |

**核心动作**：从异常关键字 + 堆栈/trace → 反推涉及的源码位置 → 用 codegraph/grep 验证。

---

## 独立模式

code-analyzer 支持独立模式：

| 模式 | 触发 | 输入来源 |
|------|------|---------|
| **编排模式** | bug-killer 调度 | 读 `bugs/bug-{id}/clue/clue.md` + `bugs/bug-{id}/logs/*.json` |
| **独立模式** | 用户单独调用 | 用户直接给项目名 + 环境 + 异常描述（或本地 repos 路径） |

**探测约定**：启动时检查 `{bug_dir}/clue/clue.md` 和 `{bug_dir}/logs/` 是否存在：
- 都存在 → 编排模式
- 都不存在 → 独立模式，AskUserQuestion 收集项目名/环境/异常描述
- 部分 exist → 用已有物料 + AskUserQuestion 补齐缺失项

独立模式若用户直接给本地 repos 路径（如 `D:\code\xxx`），跳过 opser/gitlaber，直接 codegraph init + 分析。

---

## SKILL.md 流程（Claude 执行）

1. 接收 `{bug_dir}` 或独立模式用户输入
2. 读 clue.md + logs/*.json（或用户输入）提取项目列表 + 异常线索
3. 对每个项目：
   - opser `git-info` 拿真实分支
   - gitlaber `fetch/pull` 到 `repos/{project}/`
   - codegraph `init -i`（若可用）
4. 用 codegraph（首选）/ Read+Grep（fallback）分析涉及代码
5. 综合异常线索 + 代码结构 → 梳理数据流 → 定位疑似根因点
6. 写 `code/code-analysis.md`
7. 流程结束，物料可供 root-cause-analyzer 消费

**触发词**：代码分析、查代码、定位代码、code-analyzer。

---

## 物料格式 `code/code-analysis.md`

```markdown
# 代码分析：bug-{id}

## 涉及项目
- project: <name>
- repo: <group/project>
- branch: <opser 返回的真实分支>
- commit: <拉取时的 commit hash>

## 定位文件
- `src/foo/bar.py:42` — ServiceA.handle() 入口
- `src/foo/baz.py:88` — DB 写入点
- ...

## 数据流
入口 → ServiceA.handle → RepoA.save → DB
                  ↓
              [异常点] NullPointerException @ baz.py:88

## 疑似根因点
1. **[高置信]** `baz.py:88` — save() 未判空导致 NPE（依据：日志堆栈 + 代码结构）
2. **[中置信]** `bar.py:42` — 入口参数未校验，可能传入 null
3. **[低置信]** ...

## 查询记录
- codegraph_search "save" → RepoA.save
- codegraph_callers RepoA.save → ServiceA.handle
- grep "NullPointerException" → 无显式抛出点
- opser: project=AIR env=prod branch=master
- gitlaber: fetched group/proj @ abc1234
```

**字段说明**：
- **涉及项目**：opser/gitlaber 的拉取记录（分支可追溯，下游可验证版本）
- **定位文件**：每行一个，附简短角色说明（下游 root-cause 不用再读代码猜职责）
- **数据流**：含异常点的执行链路（文字+箭头，不画图）
- **疑似根因点**：分级（高/中/低置信），每个含代码依据
- **查询记录**：用了什么工具、查了什么（过程可追溯，复现成本低）

---

## 依赖

- **opser**（`opser.py git-info`）：项目环境→真实 git 分支
- **gitlaber**（`jihulab.py fetch/pull`）：代码拉取（不用 file/commits 在线查）
- **codegraph**（MCP 工具）：本地代码 AST 索引（可选但推荐）
- **bug-clue-analyzer**（上游）：`clue/clue.md`
- **log-analyzer**（上游）：`logs/*.json`
- 无 analyzer 内部下游依赖（产物给 root-cause-analyzer）

---

## 边界（不做）

- 不做线索收集（bug-clue-analyzer 职责）
- 不做日志/trace 查询（log-analyzer 职责）
- 不做根因综合与方案给出（root-cause-analyzer 职责）
- 不做在线代码查询（强制本地化）
- 不做 git 提交/MR（code-manager/code-dever 职责，P1）
- 不写 Python 脚本（纯 Claude 分析）

---

## 自审

- [x] 无 TBD / 占位符
- [x] 内部一致：opser→gitlaber→codegraph 流程贯穿，物料 schema 含涉及项目/查询记录
- [x] scope：单个 skill，无脚本，复用 opser/gitlaber/codegraph
- [x] 无歧义：分支来源、工具优先级、输入源、独立模式探测均已明确
- [x] 强制本地化：禁止在线查询，opser 是分支真相源
- [x] 与 bug-clue/log-analyzer 物料风格一致（Markdown 结构化，过程可追溯）
