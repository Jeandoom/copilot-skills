# 多 Agent Skill 安装适配设计（Claude / Codex / Cursor / Qoder）

- 日期：2026-06-12
- 状态：已批准（设计阶段）
- 背景：当前仓库的 skill 以 Claude Code 的 `SKILL.md` 格式编写，仅服务 Claude 用户。需要让 Qoder、Codex、Cursor 用户也能安装并使用这些 skill。

## 1. 目标与非目标

### 目标

- 让四种 agent（Claude Code / Codex / Cursor / Qoder）都能安装并触发本仓库的 skill。
- 以 `SKILL.md` 为单一信息源，派生出各平台原生配置，避免多份手抄文档漂移。
- 安装说明（README）覆盖四平台，且修正当前 README 中已失效的 skill 清单。

### 非目标

- 不做面向终端用户的一键安装器 CLI（仅提供 copy 命令）。
- v1 不实现项目级安装模式（仅在文档中作为备注提及）。
- 派生器（generator）是维护者侧工具，不随分发给终端用户运行。

## 2. 关键事实（已调研确认）

`SKILL.md`（YAML frontmatter，必填 `name` + `description`）现已成为开放标准（[agentskills.io](https://agentskills.io)，源自 Anthropic）。四种 agent 映射到两类格式：

| Agent | 格式 | 用户级安装位置 | 是否需要 adapter |
|---|---|---|---|
| Claude Code | `SKILL.md`（原生） | `~/.claude/skills/<name>/` | 否，直接消费源文件 |
| Codex | `SKILL.md`（原生，同一开放标准） | `~/.codex/skills/<name>/` ⚠️ 见第 7 节 | 否，直接消费源文件 |
| Cursor | `.mdc` 规则（`description`/`alwaysApply`/`globs`） | `~/.cursor/rules/<name>.mdc` | 是，frontmatter 重映射 |
| Qoder | `.md` 规则（与 Cursor 同 frontmatter） | `~/.qoder/rules/<name>.md` | 是，frontmatter 重映射 |

- **Claude 与 Codex** 直接复制 skill 目录即可（同一 `SKILL.md` 格式）。
- **Cursor 与 Qoder** 共享同一种规则 frontmatter，区别仅在文件扩展名（`.mdc` vs `.md`）与目标目录。

来源：
- [Agent Skills – Codex 官方文档](https://developers.openai.com/codex/skills)
- [Custom instructions with AGENTS.md – Codex](https://developers.openai.com/codex/guides/agents-md)
- [Rules – Qoder 官方文档](https://docs.qoder.com/user-guide/rules)
- [Cursor .mdc frontmatter 实践](https://www.morphllm.com/cursor-rules-best-practices)
- [Codex 全局 skills 发现 bug](https://community.openai.com/t/local-skills-in-agents-skills-are-no-longer-discovered-in-new-codex-sessions/1379522)

## 3. 安装位置策略（用户级）

用户级安装，所有平台统一前置条件：将仓库克隆到固定位置。

```bash
git clone https://gitee.com/renkee/copilot-skills.git ~/copilot-skills
```

脚本统一从克隆仓库引用：`~/copilot-skills/skills/<name>/scripts/...`。

- Claude / Codex：复制**整个 skill 目录**（含 `scripts/`），使 `<skill-dir>` 占位符在复制后的目录内就地解析。也可用符号链接（开发模式）。
- Cursor / Qoder：仅复制派生的规则文件；规则文件内路径写死为 `~/copilot-skills/skills/<name>/...`。

## 4. 目录结构

派生产物 `adapters/` 放在每个 skill 自己的目录下（与该 `SKILL.md` 同级），对 bug-killer 套件递归处理。

```
copilot-skills/
├── skills/
│   ├── jenkinser/
│   │   ├── SKILL.md              # 单一信息源（Claude + Codex 直接用）
│   │   ├── scripts/{jenkinser.py,setup.py}
│   │   └── adapters/             # gen-adapters.py 产出，已提交
│   │       ├── cursor.mdc        # → ~/.cursor/rules/jenkinser.mdc
│   │       └── qoder.md          # → ~/.qoder/rules/jenkinser.md
│   ├── bug-killer/
│   │   ├── SKILL.md            + adapters/{cursor.mdc,qoder.md}
│   │   ├── bug-analyzer/SKILL.md + adapters/...      # 递归
│   │   ├── bug-fix/SKILL.md      + adapters/...
│   │   └── context-manager/SKILL.md + adapters/...
│   ├── langfuser/ …
│   ├── opser/ …
│   └── skills-push/ …
├── scripts/
│   └── gen-adapters.py           # 维护者用：SKILL.md → adapters/
└── README.md                     # 重写：四平台安装说明 + 修正 skill 清单
```

当前 `skills/` 下实际 `SKILL.md` 共 8 个（bug-killer 套件 4 个 + jenkinser / langfuser / opser / skills-push）。

## 5. 派生器 `scripts/gen-adapters.py`（维护者侧）

```
python scripts/gen-adapters.py [--repo-path ~/copilot-skills] [--check]
```

行为：

1. 递归发现 `skills/**/SKILL.md`。
2. 解析 frontmatter（`name`、`description`）与正文。
3. 对每个 `SKILL.md`，在其所在目录写两个文件到 `adapters/`：
   - `cursor.mdc` 与 `qoder.md` —— 转换逻辑相同，仅扩展名不同。
4. 转换规则：
   - 输出 frontmatter：`description`（原样复制）、`alwaysApply: false`、不写 `globs`（这些 skill 靠关键词触发 → 走 "Agent Requested" 激活，由 `description` 驱动）。
   - 正文：原样复制，**仅**将 `<skill-dir>` 替换为 `<repo-path>/<skill 相对路径>`（默认 `~/copilot-skills/skills/<name>`）。不使用 `<skill-dir>` 的纯指令型 skill（如 `skills-push`）保持不变。
   - 丢弃原 `name:` 键（规则文件不用，身份由文件名承载）。
5. `--check` 模式（用于 CI / pre-commit）：若已提交的 `adapters/` 与重新生成结果不一致，以非零码退出 → 拦截漂移。

终端用户复制的是已提交的 `adapters/` 产物；派生器仅在维护者编辑 `SKILL.md` 后运行。

## 6. adapter 文件格式（示例）

`skills/jenkinser/adapters/cursor.mdc`（与 `qoder.md` 正文相同）：

```markdown
---
description: Jenkins 自动部署工具 — 通过 REST API 触发构建、等待结果、查看日志。触发词：部署、deploy、jenkins、构建、发布、上线。
alwaysApply: false
---

# Jenkinser — Jenkins 自动部署工具

…正文不变…
python ~/copilot-skills/skills/jenkinser/scripts/jenkinser.py deploy --project AIR --env prod --branch bugfix/xxx
…
```

与源 `SKILL.md` 仅两点差异：frontmatter 键；`<skill-dir>` 已解析为具体路径。

## 7. Codex 全局发现 bug 的处理

Codex 的 `~/.codex/skills` 全局发现存在已知不稳定问题（新会话中可能不出现）。README 的 Codex 安装小节将：

- 默认推荐用户级 `~/.codex/skills/`（与其余平台一致）。
- 明确给出 fallback：若全局未生效，改用项目级 `.codex/skills/`，或在目标项目的 `AGENTS.md` 中引用该 skill。
- skill 源文件本身不变（Codex 与 Claude 共用同一 `SKILL.md`）。

## 8. README 安装说明结构

重写 README，新增「各 Agent 安装方式」章节，统一前置条件 + 四平台各一行 copy 命令：

```bash
# 前置：克隆仓库
git clone https://gitee.com/renkee/copilot-skills.git ~/copilot-skills

# Claude Code（复制整个 skill 目录，<skill-dir> 就地解析）
cp -r ~/copilot-skills/skills/jenkinser ~/.claude/skills/

# Codex（同一 SKILL.md；若 ~/.codex/skills 未被发现，改用项目级 .codex/skills/）
cp -r ~/copilot-skills/skills/jenkinser ~/.codex/skills/

# Cursor
cp ~/copilot-skills/skills/jenkinser/adapters/cursor.mdc ~/.cursor/rules/jenkinser.mdc

# Qoder
cp ~/copilot-skills/skills/jenkinser/adapters/qoder.md ~/.qoder/rules/jenkinser.md
```

并补充：

- 需要凭据的 skill（jenkinser / langfuser / opser）追加配置命令 `python ~/copilot-skills/skills/<name>/scripts/setup.py`。
- 一个「批量安装所有 skill」的 shell 循环示例。
- 修正当前 skill 清单：列出 8 个真实 skill（含 bug-killer 套件的子 skill），删除 README 中已不存在的 gitlaber / patent / slser / apifoxer / skills-collect / skills-evolve 等条目。
- 各 skill 的触发词表格保留并按真实 skill 对齐。

## 9. 测试与验收

- 派生器：对全部 8 个 `SKILL.md` 运行，产出 16 个 adapter 文件（8 × 2）；`--check` 模式对刚生成的产物返回 0。
- 抽样人工核对：`cursor.mdc` / `qoder.md` 的 frontmatter 正确、`<skill-dir>` 已替换、正文未损坏。
- README copy 命令在干净环境可执行（路径存在性人工核对）。
- bug-killer 套件下三个子 skill 的 adapter 生成在各自子目录。

## 10. 实施顺序（供 writing-plans 展开）

1. 编写 `scripts/gen-adapters.py`（解析 + 转换 + `--check`）。
2. 运行生成全部 `adapters/`，提交。
3. 重写 README（四平台安装说明 + 修正清单 + 触发词表）。
4. 自检 `--check` 通过，人工抽样核对。
