# 多 Agent Skill 安装适配设计（Claude / Codex / Cursor / Qoder）

- 日期：2026-06-12
- 状态：已批准（设计阶段）
- 背景：当前仓库的 skill 以 Claude Code 的 `SKILL.md` 格式编写，仅服务 Claude 用户。需要让 Qoder、Codex、Cursor 用户也能安装并使用这些 skill。

## 1. 目标与非目标

### 目标

- 让四种 agent（Claude Code / Codex / Cursor / Qoder）都能安装并触发本仓库的 skill。
- 以 `SKILL.md` 为单一信息源，由安装器现场渲染各平台原生配置，避免多份手抄文档漂移。
- 用户可在任意位置 `git clone`，从克隆目录内一条命令完成安装。
- 安装说明（README）覆盖四平台，并修正当前 README 中已失效的 skill 清单。

### 非目标

- v1 不实现项目级安装模式（仅在文档中作为备注提及）。
- 不向仓库提交预生成的 `adapters/`（路径随用户克隆位置变化，无法预写死；改由安装器现场渲染）。

## 2. 关键事实（已调研确认）

`SKILL.md`（YAML frontmatter，必填 `name` + `description`）现已成为开放标准（[agentskills.io](https://agentskills.io)，源自 Anthropic）。四种 agent 映射到两类格式：

| Agent | 格式 | 用户级安装位置 | 安装器动作 |
|---|---|---|---|
| Claude Code | `SKILL.md`（原生） | `~/.claude/skills/<rel-path>/` | 复制/软链整个 skill 目录（`<skill-dir>` 就地解析） |
| Codex | `SKILL.md`（原生，同一开放标准） | `~/.codex/skills/<rel-path>/` ⚠️ 见第 7 节 | 同 Claude |
| Cursor | `.mdc` 规则（`description`/`alwaysApply`/`globs`） | `~/.cursor/rules/<name>.mdc` | 现场渲染规则文件（frontmatter 重映射 + 路径替换） |
| Qoder | `.md` 规则（与 Cursor 同 frontmatter） | `~/.qoder/rules/<name>.md` | 同 Cursor，仅扩展名/目录不同 |

- **Claude 与 Codex**：复制整个 skill 目录即可（含 `scripts/`），`<skill-dir>` 占位符在复制后的目录内就地解析，无需改写。
- **Cursor 与 Qoder**：规则是纯文本注入，无"skill 目录"概念，`<skill-dir>` 必须在安装时替换为真实的仓库绝对路径。两者共享同一 frontmatter，区别仅在扩展名（`.mdc` vs `.md`）与目标目录。

来源：
- [Agent Skills – Codex 官方文档](https://developers.openai.com/codex/skills)
- [Custom instructions with AGENTS.md – Codex](https://developers.openai.com/codex/guides/agents-md)
- [Rules – Qoder 官方文档](https://docs.qoder.com/user-guide/rules)
- [Cursor .mdc frontmatter 实践](https://www.morphllm.com/cursor-rules-best-practices)
- [Codex 全局 skills 发现 bug](https://community.openai.com/t/local-skills-in-agents-skills-are-no-longer-discovered-in-new-codex-sessions/1379522)

## 3. 安装位置策略（用户级，克隆位置自由）

核心：**不要求固定克隆路径**。用户在任意位置 `git clone`，从克隆目录内运行安装器；安装器用 `os.path.dirname` 自动探测仓库根路径，把它写进 Cursor/Qoder 规则文件。

```bash
git clone https://gitee.com/renkee/copilot-skills.git ~/anywhere/copilot-skills
cd ~/anywhere/copilot-skills
python scripts/install.py jenkinser        # 装该 skill 到全部四种 agent
```

- Claude / Codex：复制（或 `--link` 软链）整个 skill 目录到 `~/.<agent>/skills/<rel-path>/`；`<skill-dir>` 就地解析，目录自包含。
- Cursor / Qoder：现场渲染规则文件，正文里的 `<skill-dir>` 替换为 `<探测到的仓库根>/<skill 相对路径>`；脚本仍留在用户的克隆仓库内，由规则文件指向。

克隆目录在安装后需保留（Cursor/Qoder 的脚本路径指向它）；Claude/Codex 因复制了目录，理论上可删除克隆，但建议保留以便升级。

## 4. 目录结构

不再提交 `adapters/`。仓库只保留源 + 安装器：

```
copilot-skills/
├── skills/
│   ├── jenkinser/
│   │   ├── SKILL.md              # 单一信息源（Claude + Codex 直接用；Cursor/Qoder 由安装器渲染）
│   │   └── scripts/{jenkinser.py,setup.py}
│   ├── bug-killer/
│   │   ├── SKILL.md              # 套件根
│   │   ├── bug-analyzer/SKILL.md      # 递归处理
│   │   ├── bug-fix/SKILL.md
│   │   └── context-manager/SKILL.md
│   ├── langfuser/ …
│   ├── opser/ …
│   └── skills-push/ …
├── scripts/
│   └── install.py                # 用户用：探测仓库根 + 现场渲染 + 拷贝/软链
└── README.md                     # 重写：四平台安装说明 + 修正 skill 清单
```

当前 `skills/` 下实际 `SKILL.md` 共 8 个（bug-killer 套件 4 个 + jenkinser / langfuser / opser / skills-push）。

## 5. 安装器 `scripts/install.py`（用户侧）

```
python scripts/install.py [skill] [--target {claude,codex,cursor,qoder,all}] [--all] [--link] [--list] [--dry-run]
```

行为：

1. **探测仓库根**：`REPO_ROOT = Path(__file__).resolve().parent.parent`（`install.py` 位于 `<repo>/scripts/`）。
2. **发现 skill**：递归扫描 `skills/**/SKILL.md`；每个可单独按 frontmatter `name` 或相对路径安装。
3. **默认无参 / `--list`**：列出所有可装 skill。
4. **`<skill>`**：安装该 skill，默认 `--target all`（四种 agent 全装）。
5. **`--all`**：安装全部 skill。
6. **`--link`**：Claude/Codex 用软链代替复制（开发模式）。
7. **`--dry-run`**：只打印将要写入的路径与渲染片段，不落盘。
8. **各 target 动作**：
   - **Claude / Codex**：复制（或软链）整个 skill 目录到 `~/.<agent>/skills/<rel-path>/`，保留相对结构（如 `bug-killer/bug-analyzer` → `~/.claude/skills/bug-killer/bug-analyzer/`）。`SKILL.md` 原样保留，`<skill-dir>` 在复制目录内就地解析。
   - **Cursor**：渲染规则文件 → 写入 `~/.cursor/rules/<name>.mdc`。
   - **Qoder**：渲染规则文件 → 写入 `~/.qoder/rules/<name>.md`。
9. **渲染规则**（Cursor/Qoder 共用，仅扩展名/目录不同）：
   - 输出 frontmatter：`description`（原样复制）、`alwaysApply: false`、不写 `globs`（这些 skill 靠关键词触发 → 走 "Agent Requested" 激活，由 `description` 驱动）；丢弃原 `name:` 键（身份由文件名承载）。
   - 正文：原样复制，**仅**将 `<skill-dir>` 替换为 `<REPO_ROOT>/<skill 相对路径>`。不使用 `<skill-dir>` 的纯指令型 skill（如 `skills-push`）保持不变。
   - 文件名取 frontmatter `name`；嵌套 skill 若有重名风险，用 `<父目录>-<name>` 规避。
10. **幂等**：覆盖已存在的同名文件；每次安装都从当前 `SKILL.md` 重新渲染，因此**不存在漂移**。

## 6. 渲染产物示例（安装时生成，不进仓库）

`~/.cursor/rules/jenkinser.mdc`（与 `~/.qoder/rules/jenkinser.md` 正文相同）：

```markdown
---
description: Jenkins 自动部署工具 — 通过 REST API 触发构建、等待结果、查看日志。触发词：部署、deploy、jenkins、构建、发布、上线。
alwaysApply: false
---

# Jenkinser — Jenkins 自动部署工具

…正文不变…
python /home/u/anywhere/copilot-skills/skills/jenkinser/scripts/jenkinser.py deploy --project AIR --env prod --branch bugfix/xxx
…
```

与源 `SKILL.md` 仅两点差异：frontmatter 键；`<skill-dir>` 已替换为安装时探测到的真实仓库路径。

## 7. Codex 全局发现 bug 的处理

Codex 的 `~/.codex/skills` 全局发现存在已知不稳定问题（新会话中可能不出现）。README 的 Codex 安装小节将：

- 默认仍走 `install.py` 装到用户级 `~/.codex/skills/`（与其余平台一致）。
- 明确给出 v1 fallback：若全局未生效，在目标项目的 `AGENTS.md` 中引用该 skill（指向已复制的 skill 目录或克隆仓库）。项目级 `.codex/skills/` 直接安装属 v2（见非目标）。
- skill 源文件本身不变（Codex 与 Claude 共用同一 `SKILL.md`）。

## 8. README 安装说明结构

重写 README，新增「各 Agent 安装方式」章节，统一前置条件 + 一条安装命令：

```bash
# 前置：克隆（位置任意）
git clone https://gitee.com/renkee/copilot-skills.git ~/anywhere/copilot-skills
cd ~/anywhere/copilot-skills

# 列出可装 skill
python scripts/install.py --list

# 安装单个 skill 到全部四种 agent
python scripts/install.py jenkinser

# 安装所有 skill
python scripts/install.py --all

# 只装到某个 agent
python scripts/install.py jenkinser --target cursor

# 开发模式（Claude/Codex 软链）
python scripts/install.py jenkinser --link
```

并补充：

- 需要凭据的 skill（jenkinser / langfuser / opser）追加配置命令 `python <克隆目录>/skills/<name>/scripts/setup.py`。
- 各 agent 的目标目录说明（`~/.claude/skills/`、`~/.codex/skills/`、`~/.cursor/rules/`、`~/.qoder/rules/`）与 Codex fallback 注记。
- 修正当前 skill 清单：列出 8 个真实 skill（含 bug-killer 套件的子 skill），删除 README 中已不存在的 gitlaber / patent / slser / apifoxer / skills-collect / skills-evolve 等条目。
- 各 skill 的触发词表格保留并按真实 skill 对齐。

## 9. 测试与验收

- 安装器：`--list` 正确列出 8 个 skill；`--dry-run` 打印符合预期的目标路径与渲染片段。
- 对全部 8 个 skill 跑 `install.py --all`：Claude/Codex 目录复制齐全；Cursor/Qoder 各生成 8 个规则文件（frontmatter 正确、`<skill-dir>` 已替换为真实仓库路径、正文未损坏）。
- 抽样人工核对 jenkinser 的 `cursor.mdc`：路径 = 探测到的真实仓库根、`alwaysApply: false`、`description` 与源一致。
- bug-killer 套件下三个子 skill 的规则文件生成正确、无重名冲突。
- 重复运行幂等（覆盖不报错）。

## 10. 实施顺序（供 writing-plans 展开）

1. 编写 `scripts/install.py`：仓库根探测 + skill 发现 + Claude/Codex 复制/软链 + Cursor/Qoder 渲染（frontmatter 重映射 + `<skill-dir>` 替换）+ `--list/--all/--target/--link/--dry-run`。
2. 本地对全部 skill 跑 `install.py --all` 验证。
3. 重写 README（四平台安装说明 + 修正清单 + 触发词表）。
4. 抽样人工核对 + 幂等性自检。
