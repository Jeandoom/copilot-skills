# 多 Agent Skill 安装适配设计（Claude / Codex / Cursor / Qoder）

- 日期：2026-06-12
- 状态：已批准（设计阶段，最终版）
- 背景：当前仓库的 skill 以 Claude Code 的 `SKILL.md` 格式编写，仅服务 Claude 用户。需要让 Qoder、Codex、Cursor 用户也能安装并使用这些 skill，并验证从开发仓库 → 分发仓库 → 用户安装的端到端链路走通。

## 1. 目标与非目标

### 目标

- 让四种 agent（Claude Code / Codex / Cursor / Qoder）都能安装并触发本仓库的 skill。
- 以 `SKILL.md` 为单一信息源，由安装器现场渲染/拷贝各平台原生配置，无多份手抄漂移。
- 安装级别（用户级 / 项目级）由用户按平台能力选择：支持两种的让用户选，只支持项目级的默认项目级。
- 用户可在任意位置 `git clone`，从克隆目录内一条命令完成安装。
- 端到端：维护者 deploy 到分发仓库 `maycur-skills-repository` 后，用户 clone/pull 即可安装；新增 skill 零注册自动被发现。
- 重写 README 安装说明，覆盖四平台，并修正当前已失效的 skill 清单。

### 非目标

- 不向仓库提交预生成的 `adapters/`（路径随用户环境变化，由安装器现场渲染）。
- v1 不实现 skills-push 自动部署根级文件（install.py + README 首次手动 commit 进分发仓库，见第 9 节）。

## 2. 关键事实（已调研确认）

`SKILL.md`（YAML frontmatter，必填 `name` + `description`）现已成为开放标准（[agentskills.io](https://agentskills.io)，源自 Anthropic）。四种 agent 映射到两类格式、两种级别：

| Agent | 格式 | 用户级 | 项目级 | install.py 行为 |
|---|---|---|---|---|
| Claude Code | `SKILL.md`（原生） | `~/.claude/skills/<rel>/` ✅ | `.claude/skills/<rel>/` ✅ | **询问** 级别 |
| Codex | `SKILL.md`（原生，同一标准） | `~/.codex/skills/` ⚠️ 发现不稳 | `.codex/skills/` ✅ 稳 | **询问**（提示项目级更稳） |
| Cursor | `.mdc` 规则（`description`/`alwaysApply`/`globs`） | ⚠️ 用户规则是 settings 文本 | `.cursor/rules/` ✅ | **默认项目级** |
| Qoder | `.md` 规则（与 Cursor 同 frontmatter） | ❌ 不支持 | `.qoder/rules/` ✅ | **默认项目级** |

- **Claude / Codex**：直接消费 `SKILL.md`，复制整个 skill 目录即可（`<skill-dir>` 就地解析）。Codex 与 Claude 共用同一源文件。
- **Cursor / Qoder**：规则是纯文本注入。Qoder 官方文档明确规则**仅项目级**（`.qoder/rules/`），无用户级概念；激活靠 "Model Decision" 类型（AI 评估 `description` 决定应用）→ 等价于 `alwaysApply:false`+description，**触发模型成立**。Cursor 同为 rule-family，按项目级处理。
- **项目级统一机制**：整个 skill（含 `scripts/`）拷进目标项目 → 自包含、相对路径、可 git 分享给团队。

来源：
- [Agent Skills – Codex 官方文档](https://developers.openai.com/codex/skills)
- [Rules – Qoder 官方文档](https://docs.qoder.com/user-guide/rules)（确认仅项目级 + Model Decision 激活）
- [Cursor .mdc frontmatter 实践](https://www.morphllm.com/cursor-rules-best-practices)
- [Codex skills 发现不稳（issue #15136）](https://github.com/openai/codex/issues/15136)、[UTF-8 BOM 导致不加载](https://knightli.com/en/2026/04/29/codex-skill-not-loaded-because-of-utf-8-bom/)

## 3. 安装级别与路径策略

### 用户级（仅 Claude / Codex 可选）

复制（或 `--link` 软链）整个 skill 目录到 `~/.<agent>/skills/<rel-path>/`。`<skill-dir>` 在复制目录内就地解析，目录自包含。装一次，所有项目可用。

### 项目级（Cursor / Qoder 默认；Claude / Codex 可选）

将 skill 安装进用户指定的**目标工作项目** `<project>/`：

- **Claude / Codex**：复制整个 skill 目录到 `<project>/.<agent>/skills/<name>/`（自包含，相对）。
- **Cursor**：渲染 `.mdc` 规则 → `<project>/.cursor/rules/<name>.mdc`；并拷 `scripts/<name>/` → `<project>/scripts/<name>/`；规则正文路径用相对 `./scripts/<name>/...`。
- **Qoder**：渲染 `.md` 规则 → `<project>/.qoder/rules/<name>.md`；同样拷 scripts + 相对路径。

克隆位置自由：用户任意位置 `git clone`，从克隆目录内运行安装器；安装器用 `os.path.dirname` 自动探测仓库根。项目级安装需 `--project <dir>`（用户的工作项目，不是 skills 仓库）。

## 4. 目录结构

不再提交 `adapters/`。仓库只保留源 + 安装器：

```
copilot-skills/                         # 开发仓库（源）
├── skills/
│   ├── jenkinser/{SKILL.md, scripts/}
│   ├── bug-killer/{SKILL.md, bug-analyzer/, bug-fix/, context-manager/}  # 递归
│   ├── langfuser/ …
│   ├── opser/ …
│   └── skills-push/ …
├── scripts/
│   └── install.py                      # 安装器（探测仓库根 + 现场渲染/拷贝）
└── README.md

maycur-skills-repository/               # 分发仓库（用户 clone 的）
├── skills/<name>/...                   # skills-push 推送
├── scripts/install.py                  # ← 首次手动 commit 进来（见第 9 节）
└── README.md                           # ← 首次重写（真实安装说明）
```

当前 `skills/` 下实际 `SKILL.md` 共 8 个（bug-killer 套件 4 个 + jenkinser / langfuser / opser / skills-push）。

## 5. 安装器 `scripts/install.py`

```
python scripts/install.py [skill] [--target {claude,codex,cursor,qoder,all}] \
    [--scope {user,project}] [--project <dir>] [--all] [--link] [--list] [--dry-run]
```

行为：

1. **探测仓库根**：`REPO_ROOT = Path(__file__).resolve().parent.parent`。
2. **发现 skill**：递归扫描 `skills/**/SKILL.md`；按 frontmatter `name` 或相对路径定位。`--list` 列出全部。
3. **交互式（默认，未给 `--target/--scope`）**：
   - 问装哪些 skill（单个 / 全部）。
   - 对每个目标平台按第 2 节规则处理：Claude/Codex **询问** 级别（用户级/项目级，Codex 提示"项目级更稳"）；Cursor/Qoder **默认项目级**不问。
   - 项目级时问/取 `--project <dir>`。
4. **非交互式 flags**：`--target`、`--scope user|project`、`--project <dir>`、`--all`、`--link`（用户级软链）、`--dry-run`（只打印不落盘）。
5. **用户级安装（claude/codex）**：复制（或 `--link`）整个 skill 目录到 `~/.<agent>/skills/<rel-path>/`，保留相对结构。
6. **项目级安装**：要求 `--project <dir>`（缺失则在交互式下询问；非交互式缺失则报错退出）。
   - **claude/codex**：复制整个 skill 目录到 `<project>/.<agent>/skills/<name>/`。
   - **cursor/qoder**：
     - 渲染规则文件（见第 6 节），路径用相对 `./scripts/<name>/...`。
     - 写入 `<project>/.cursor/rules/<name>.mdc` 或 `<project>/.qoder/rules/<name>.md`。
     - 拷贝 `skills/<name>/scripts/**` → `<project>/scripts/<name>/`，**排除敏感文件**（`config.json`、`env-config.json`、`.env`、`credentials.json`）——用户在新位置重跑 `setup.py` 生成自己的凭据。
     - 无 `scripts/` 的纯指令型 skill（如 `skills-push`）只写规则、不拷脚本。
7. **幂等**：覆盖同名文件；每次从当前 `SKILL.md` 重新渲染 → **无漂移**。
8. **文件卫生**（针对 Codex 发现敏感）：写出 `SKILL.md`/规则时文件名精确小写、**无 UTF-8 BOM**、frontmatter 为合法 YAML。

## 6. 规则渲染（Cursor / Qoder）

输出 frontmatter：`description`（原样复制）、`alwaysApply: false`、不写 `globs`（关键词触发 → Model Decision / Agent Requested）；丢弃原 `name:` 键（身份由文件名承载）。正文原样复制，**仅**将 `<skill-dir>` 替换为 `./scripts/<name>`（项目级相对路径）。文件名取 frontmatter `name`；嵌套重名用 `<父目录>-<name>` 规避。

项目级安装产物示例（`<project>/.qoder/rules/jenkinser.md`，Cursor 的 `.mdc` 正文相同）：

```markdown
---
description: Jenkins 自动部署工具 — 通过 REST API 触发构建、等待结果、查看日志。触发词：部署、deploy、jenkins、构建、发布、上线。
alwaysApply: false
---

# Jenkinser — Jenkins 自动部署工具

…正文不变…
python ./scripts/jenkinser/jenkinser.py deploy --project AIR --env prod --branch bugfix/xxx
…
```

## 7. Codex 发现不稳的处理

- Codex 用户级 `~/.codex/skills` 有已知发现 bug（文件名大小写、UTF-8 BOM、新会话不加载）。install.py 按规范写文件规避前两类；**装完需重启 Codex 会话**。
- 交互式询问 Codex 级别时提示"项目级更稳"。
- Fallback：若用户级仍不生效，改用项目级 `.codex/skills/`（重跑 install.py `--scope project`），或在目标项目 `AGENTS.md` 引用 skill。

## 8. README 安装说明结构

重写 `copilot-skills/README.md` 与 `maycur-skills-repository/README.md`，新增「各 Agent 安装方式」：

```bash
# 前置：克隆（位置任意）
git clone https://gitee.com/renkee/copilot-skills.git ~/anywhere/copilot-skills
cd ~/anywhere/copilot-skills

python scripts/install.py --list                    # 列出可装 skill
python scripts/install.py jenkinser                 # 交互式：选平台 + 级别
python scripts/install.py --all                     # 全装
python scripts/install.py jenkinser --target cursor --scope project --project ~/code/myapp
python scripts/install.py jenkinser --target claude --scope user --link   # 开发软链
```

补充：凭据配置命令、四平台目标目录说明、Codex 重启/fallback 注记、修正 skill 清单（8 个真实 skill，删除 README 中已不存在的 gitlaber/patent/slser/apifoxer/skills-collect/skills-evolve 等条目）、触发词表对齐。

## 9. 端到端部署（开发仓库 → 分发仓库）

- **本次更新**：手动把 `scripts/install.py` + 重写后的 README **commit 进 `maycur-skills-repository` 根目录并 push**（当前 `skills-push` 只按 skill 名推 `skills/<name>/`，不会部署根级文件）。两个仓库根都有 `skills/` 同级，install.py 探测自身位置即可工作，无需改动。
- **后续新增 skill**：`skills-push new-skill` 推送 skill 目录即可；install.py 递归自动发现，**零注册**。
- `maycur-skills-repository` 当前 README 是 GitLab 默认模板，需替换为真实安装说明；其现有 skill（bug-killer/gitlaber/langfuser/opser/slser）与开发仓库不完全一致，属既存差异，不在本次范围（除非用户要求同步）。

## 10. 链路验证（回答两个核心问题）

- **Q：deploy 到 maycur-skills-repos → 用户 clone → Qoder 安装能否用？** ✅ 修通后可行。前提：(1) install.py + README 已进 maycur 仓库根（第 9 节）；(2) Qoder 走项目级（用户指定 `--project`，规则 + 脚本落进项目，相对路径，可分享）；(3) Qoder 用 Model Decision 触发，`alwaysApply:false`+description 已匹配。
- **Q：加新 skill 后 Codex 用户能否流畅用？** ✅ 基本可行。install.py 递归发现新 skill（零注册）；前提：install.py 写文件规范（无 BOM、文件名小写、合法 YAML）+ 用户重启 Codex 会话；用户级不稳时 fallback 项目级。

## 11. 测试与验收

- `--list` 列出 8 个 skill；`--dry-run` 打印正确目标路径与渲染片段。
- 用户级（claude/codex）：目录复制齐全，`<skill-dir>` 就地可解析。
- 项目级：cursor/qoder 规则 + `scripts/<name>/` 落进 `<project>`，相对路径正确，敏感文件已排除；claude/codex 项目级目录复制齐全。
- 交互式：claude/codex 正确询问级别；cursor/qoder 默认项目级不问。
- Codex 写出的 `SKILL.md` 无 BOM、文件名小写（用 `file`/hexdump 抽查）。
- bug-killer 套件三子 skill 规则无重名冲突；重复运行幂等。

## 12. 实施顺序（供 writing-plans 展开）

1. 编写 `scripts/install.py`：仓库根探测 + skill 递归发现 + 用户级/项目级双路径 + cursor/qoder 渲染（frontmatter 重映射 + `<skill-dir>`→相对路径 + scripts 拷贝排敏）+ 交互式级别询问 + 全 flags + 无 BOM 写出。
2. 本地全 skill 跑 `install.py --all` 与各 `--target`/`--scope` 组合验证。
3. 重写 `copilot-skills/README.md`。
4. 把 `install.py` + README 手动 commit 进 `maycur-skills-repository` 并 push；重写其 README。
5. 抽样人工核对 + 幂等性 + Codex 文件卫生自检。
