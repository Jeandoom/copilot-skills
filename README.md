# Copilot Skills

Claude Code Skills 开发与版本控制仓库。集中管理自研和常用的 Skills，支持一键安装和快速分发。

## 目录结构

```
copilot-skills/
├── skills/                 # Skill 源目录（版本控制主体）
│   ├── jihulab/           # Jihulab (GitLab) 代码查询 skill
│   ├── patent/            # 专利文档生成 skill
│   ├── skills-collect/    # Skill 集成与更新工具
│   └── bug-fixer/         # Bug 定位/分析/评估/修复套件
│       ├── localizer/     #   子 skill：bug 定位
│       ├── analyzer/      #   子 skill：bug 分析
│       ├── assessor/      #   子 skill：影响评估
│       └── fixer/         #   子 skill：修复执行
│   └── sls-explorer/     # 阿里云 SLS 日志查询与分析 skill
│   └── opser/            # Ops 平台部署信息查询 skill
├── scripts/
│   ├── install.py         # 安装脚本（其他用户使用）
│   ├── deploy.py          # 部署脚本（开发者使用，复制到目标项目）
│   └── ops.py             # Ops 平台 API 工具
├── docs/
│   └── superpowers/
│       ├── specs/         # 设计文档
│       └── plans/         # 实现计划
└── .gitignore
```

## 快速开始

### 克隆仓库

```bash
git clone https://gitee.com/renkee/copilot-skills.git
cd copilot-skills
```

### 安装 Skill

**查看所有可用 skill：**

```bash
python scripts/install.py --list
```

**安装到用户级（推荐，所有项目可用）：**

```bash
python scripts/install.py patent
```

**安装到当前项目（仅本项目可用）：**

```bash
python scripts/install.py patent --project
```

**安装所有 skill：**

```bash
python scripts/install.py --all
```

**开发模式（符号链接，修改即时生效）：**

```bash
python scripts/install.py patent --link
```

### 安装后使用

安装 skill 后，在 Claude Code 中直接使用对应的触发词即可自动调用：

| Skill | 触发词示例 |
|---|---|
| **patent** | "写专利"、"专利文档"、"对比代码生成专利" |
| **jihulab** | "查看 jihulab 上的代码"、"查看提交记录" |
| **bug-fixer** | "帮我定位这个 bug"、"分析这个异常" |
| **sls-explorer** | "查日志"、"看日志"、"SLS"、"线上报错"、"日志分析" |
| **opser** | "ops"、"部署信息"、"git分支"、"哪个分支"、"环境" |
| **skills-collect** | "集成 skill"、"更新 skill"、"skill 同步" |

## 开发者指南

### 添加新 Skill

1. 在 `skills/` 下创建目录：

```bash
mkdir skills/my-skill
```

2. 创建 `SKILL.md`（必须包含 frontmatter）：

```markdown
---
name: my-skill
description: 一句话描述，用于触发匹配
---

# My Skill

## 触发条件
- ...

## 流程
- ...
```

3. 验证部署脚本识别：

```bash
python scripts/deploy.py --list
```

4. 部署到目标项目测试：

```bash
python scripts/deploy.py my-skill /path/to/target-project
```

### SKILL.md 规范

```markdown
---
name: <skill-name>
description: <一句话描述，用于触发匹配>
---

# <Skill 名称>

## 触发条件
- 关键词/场景描述

## 输入
- 需要的信息

## 流程
- 执行步骤 checklist

## 输出
- 交付物格式

## 依赖
- 需要的工具和依赖的其他 skill
```

### 敏感文件管理

以下文件名会被 `.gitignore` 和部署脚本自动跳过（不提交、不复制）：

- `config.json` — 含 token/密钥
- `env-config.json` — 环境配置
- `.env` — 环境变量
- `credentials.json` — 凭据文件

如需在开发时保留本地配置，直接放在 `skills/<name>/` 下即可，不会被提交。

## 当前 Skills

| Skill | 说明 | 状态 |
|---|---|---|
| [jihulab](skills/jihulab/) | Jihulab (GitLab) 代码查询与变更记录 | 已就绪 |
| [patent](skills/patent/) | 代码对比 → 创新点识别 → 专利文档生成 | 已就绪 |
| [skills-collect](skills/skills-collect/) | 自动化 skill 集成与更新（依赖收集+路径定制） | 已就绪 |
| [bug-fixer](skills/bug-fixer/) | Bug 定位/分析/评估/修复套件 | localizer 已就绪 |
| [sls-explorer](skills/sls-explorer/) | 阿里云 SLS 日志查询与分析（关键字搜索/错误趋势/上下文追踪/自然语言查询） | 已就绪 |
| [opser](skills/opser/) | Ops 平台部署信息查询（项目 git 仓库地址、分支、环境） | 已就绪 |

## 依赖

- Python 3.8+
- Claude Code（使用 skills 的目标环境）
- 各 skill 可能有额外依赖，详见各自的 SKILL.md
