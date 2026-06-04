# Skills Monorepo 重构设计

## 概述

将 `copilot-skills` 项目重构为专用的 skills 开发和版本控制仓库。采用顶级 `skills/` 目录管理所有 skill，通过部署脚本分发到目标项目。当前重点开发 `bug-fixer` 套件——一个模块化的 bug 定位、分析、评估、修复 skill 组合。

## 决策记录

| 决策项 | 选择 | 理由 |
|---|---|---|
| 目标平台 | Claude Code 优先，预留多平台扩展 | 当前主用 Claude Code |
| 目录结构 | 顶级 `skills/` 目录 | 每个 skill 自治，物理隔离清晰 |
| 同步机制 | 复制/符号链接部署 | Windows 兼容性好 |
| Bug-fixer 范围 | 模块化子 skill 组合 | 各阶段可独立使用也可端到端 |
| 语言 | 中文 | 用户偏好 |

## 项目结构

```
copilot-skills/
├── skills/                     # 所有 skill 的源目录（版本控制的主体）
│   ├── bug-fixer/              # bug 修复套件
│   │   ├── SKILL.md            # 套件入口：编排子 skill 的端到端流程
│   │   ├── localizer/          # 子 skill：bug 定位
│   │   │   └── SKILL.md
│   │   ├── analyzer/           # 子 skill：bug 分析
│   │   │   └── SKILL.md
│   │   ├── assessor/           # 子 skill：影响评估
│   │   │   └── SKILL.md
│   │   └── fixer/              # 子 skill：修复执行
│   │       └── SKILL.md
│   └── jihulab/                # 已有 skill（迁移自 .claude/skills/）
│       ├── SKILL.md
│       ├── jihulab.py
│       ├── config.json         # gitignored
│       └── env-config.json     # gitignored
├── scripts/
│   ├── deploy.py               # 部署脚本：复制/符号链接 skill 到目标项目
│   └── ops.py                  # 已有
├── docs/
│   └── superpowers/specs/      # 设计文档
├── .claude/                    # 本项目的 Claude 配置
│   ├── settings.local.json
│   └── skills/                 # 符号链接指向 ../skills/ 或按需部署
└── .gitignore
```

### 约定

- `skills/` 是唯一的 skill 源目录，所有 skill 的开发都在这里进行
- 每个 skill 目录必须包含 `SKILL.md` 作为入口
- 子 skill 嵌套最深 2 级：`skills/<suite>/<sub-skill>/SKILL.md`
- 配置文件（含 token）跟随 skill 目录，但加入 `.gitignore`

## 部署与同步

### deploy.py 用法

```bash
python scripts/deploy.py <skill-name> <target-project-path>
python scripts/deploy.py bug-fixer /path/to/my-project            # 部署整个套件
python scripts/deploy.py bug-fixer/localizer /path/to/my-project  # 部署单个子 skill
python scripts/deploy.py jihulab /path/to/my-project              # 部署普通 skill
python scripts/deploy.py --all /path/to/my-project                # 部署全部
python scripts/deploy.py --list                                    # 列出所有可用 skill
```

### 行为

1. 读取 `skills/` 下的指定 skill 目录
2. 在目标项目的 `.claude/skills/` 下创建对应目录
3. Windows 优先用复制（符号链接权限问题多），Linux/Mac 优先用符号链接
4. 跳过 gitignored 文件（config.json、env-config.json 等敏感文件不复制）
5. 已存在的同名 skill 提示覆盖确认

### 本项目自身的同步

- 开发阶段用 deploy 脚本 `--link` 模式将 `skills/` 链接到 `.claude/skills/`
- 运行 `python scripts/deploy.py --link .` 即可设置

## Bug-Fixer 套件设计

### 流程

```
bug 报告/描述 → [localizer] → [analyzer] → [assessor] → [fixer] → 验证
                   定位根因      分析机理     评估影响范围   执行修复
```

- 套件 SKILL.md 按顺序编排子 skill，每个 stage 输出作为下一个的输入
- 用户可在任意阶段暂停、跳过、或单独调用某个子 skill
- 套件 skill 负责上下文传递和流程控制

### 子 skill 职责

| 子 skill | 输入 | 输出 | 核心动作 |
|---|---|---|---|
| localizer | bug 描述 + 代码库 | 根因文件/函数/行号 | 搜索、堆栈分析、日志追踪、codegraph 定位 |
| analyzer | 定位结果 + 代码上下文 | bug 机理描述 + 根因链 | 阅读代码、追踪调用链、理解数据流 |
| assessor | 分析结果 | 影响范围 + 风险等级 + 修复建议 | 影响分析、依赖追踪、回归风险评估 |
| fixer | 评估结果 + 修复建议 | 代码变更 + 测试建议 | 编写修复代码、生成测试用例 |

### 上下文传递

子 skill 之间通过 SKILL.md 中的协议约定传递结构化输出：

- 每个子 skill 的 SKILL.md 定义其输出格式（markdown 结构）
- 套件 skill 按顺序调用，将上一个输出摘要作为上下文传入下一个
- 用户可手动提供部分上下文，跳过前面的阶段

### 开发优先级

1. localizer — 定位是基础，独立使用频率最高
2. analyzer — 依赖 localizer 输出
3. assessor — 依赖 analyzer 输出
4. fixer — 需要前三者完整上下文

## SKILL.md 规范

每个 SKILL.md 遵循统一模板：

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

## 迁移计划

### 步骤 1：建骨架 + 迁移 jihulab

- 创建 `skills/` 目录结构
- 将 `.claude/skills/jihulab/` 移动到 `skills/jihulab/`
- 编写 `scripts/deploy.py` 基础版本
- 用 deploy 脚本重建本项目的 `.claude/skills/` 链接
- 更新 `.gitignore`

### 步骤 2：创建 bug-fixer 套件骨架

- 创建 `skills/bug-fixer/SKILL.md`（套件入口）
- 创建 4 个子 skill 目录 + 基础 SKILL.md（仅框架，待填充）
- 部署到本项目验证结构正确

### 步骤 3：实现 localizer 子 skill

- 填充 `skills/bug-fixer/localizer/SKILL.md` 的完整内容
- 端到端测试：给定一个 bug 描述，验证定位流程

后续的 analyzer、assessor、fixer 留待后续迭代。
