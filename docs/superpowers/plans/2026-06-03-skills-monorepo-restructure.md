# Skills Monorepo 重构实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 copilot-skills 项目重构为 skills 开发版本控制仓库，迁移 jihulab skill，创建 bug-fixer 套件骨架，并实现 localizer 子 skill。

**Architecture:** 顶级 `skills/` 目录作为 skill 源目录，部署脚本负责复制/链接到目标项目的 `.claude/skills/`。bug-fixer 套件由 4 个独立子 skill 组合，通过 SKILL.md 协议约定传递上下文。

**Tech Stack:** Python 3.8+（部署脚本）、Markdown（SKILL.md）、Claude Code Skills API

---

## File Map

| 操作 | 路径 | 职责 |
|---|---|---|
| Create | `skills/jihulab/` | 从 `.claude/skills/jihulab/` 迁移 |
| Create | `skills/bug-fixer/SKILL.md` | bug-fixer 套件入口 |
| Create | `skills/bug-fixer/localizer/SKILL.md` | bug 定位子 skill |
| Create | `skills/bug-fixer/analyzer/SKILL.md` | bug 分析子 skill（骨架） |
| Create | `skills/bug-fixer/assessor/SKILL.md` | 影响评估子 skill（骨架） |
| Create | `skills/bug-fixer/fixer/SKILL.md` | 修复执行子 skill（骨架） |
| Create | `scripts/deploy.py` | skill 部署脚本 |
| Modify | `.gitignore` | 添加 skills 下的敏感文件规则 |
| Delete | `.claude/skills/jihulab/` | 迁移后清除原位置 |

---

### Task 1: 创建 skills/ 目录并迁移 jihulab

**Files:**
- Create: `skills/jihulab/`（从 `.claude/skills/jihulab/` 复制）
- Modify: `.gitignore`

- [ ] **Step 1: 创建 skills/ 目录结构**

```bash
mkdir -p skills
```

- [ ] **Step 2: 将 jihulab skill 从 .claude/skills/ 迁移到 skills/**

```bash
cp -r .claude/skills/jihulab skills/jihulab
```

- [ ] **Step 3: 更新 .gitignore，添加 skills 下敏感文件的通用规则**

将 `.gitignore` 更新为：

```
# CodeGraph local index data
.codegraph/

# MCP server config (contains sensitive tokens)
.mcp.json

# Skill configs with sensitive data (tokens, credentials)
skills/**/config.json
skills/**/env-config.json
skills/**/.env
skills/**/credentials.json

# Legacy paths (keep for reference)
.claude/skills/jihulab/config.json
.claude/skills/jihulab/env-config.json
```

- [ ] **Step 4: 更新 skills/jihulab/SKILL.md 中的路径引用**

将 SKILL.md 中所有 `.claude/skills/jihulab/jihulab.py` 路径替换为 `skills/jihulab/jihulab.py`。具体替换：

- 第 18 行：`.claude/skills/jihulab/jihulab.py` → `skills/jihulab/jihulab.py`
- 第 29 行：`python .claude/skills/jihulab/jihulab.py` → `python skills/jihulab/jihulab.py`
- 第 37-39 行：同上替换
- 第 51 行：同上替换
- 第 61-63 行：同上替换
- 第 70 行：同上替换
- 第 80-81 行：同上替换
- 第 94 行：`python .claude/skills/jihulab/jihulab.py` → `python skills/jihulab/jihulab.py`

使用 replace_all 将 `.claude/skills/jihulab/jihulab.py` 替换为 `skills/jihulab/jihulab.py`。

- [ ] **Step 5: 删除 .claude/skills/ 下的 jihulab 原目录**

```bash
rm -rf .claude/skills/jihulab
```

- [ ] **Step 6: 验证迁移结果**

```bash
ls skills/jihulab/
```

Expected: 看到 `SKILL.md  jihulab.py  config.json  env-config.json`

```bash
grep -c "skills/jihulab/jihulab.py" skills/jihulab/SKILL.md
```

Expected: 至少 10 处匹配（所有路径已更新）

- [ ] **Step 7: Commit**

```bash
git add skills/ .gitignore
git commit -m "refactor: 迁移 jihulab skill 到顶级 skills/ 目录"
```

---

### Task 2: 编写部署脚本 scripts/deploy.py

**Files:**
- Create: `scripts/deploy.py`

- [ ] **Step 1: 编写 deploy.py**

```python
"""Skills 部署工具 — 将 skills/ 下的 skill 部署到目标项目。

用法:
    python scripts/deploy.py --list
    python scripts/deploy.py <skill-name> <target-path>
    python scripts/deploy.py bug-fixer /path/to/project
    python scripts/deploy.py bug-fixer/localizer /path/to/project
    python scripts/deploy.py --all /path/to/project
    python scripts/deploy.py --link .
"""

import argparse
import os
import platform
import shutil
import sys

SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")

# 敏感文件名，部署时跳过
SKIP_FILES = {"config.json", "env-config.json", ".env", "credentials.json"}


def list_skills(skills_dir: str) -> list[str]:
    """列出 skills/ 下所有可用的 skill（含子 skill）。"""
    result = []
    for entry in sorted(os.listdir(skills_dir)):
        entry_path = os.path.join(skills_dir, entry)
        if not os.path.isdir(entry_path):
            continue
        skill_md = os.path.join(entry_path, "SKILL.md")
        if os.path.isfile(skill_md):
            result.append(entry)
        # 检查子 skill（套件模式）
        for sub in sorted(os.listdir(entry_path)):
            sub_path = os.path.join(entry_path, sub)
            if os.path.isdir(sub_path) and os.path.isfile(os.path.join(sub_path, "SKILL.md")):
                result.append(f"{entry}/{sub}")
    return result


def _should_skip(filename: str) -> bool:
    return filename in SKIP_FILES


def _copy_skill(src: str, dst: str) -> None:
    """复制 skill 目录到目标位置，跳过敏感文件。"""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        dst_dir = os.path.join(dst, rel) if rel != "." else dst
        os.makedirs(dst_dir, exist_ok=True)
        for f in files:
            if _should_skip(f):
                continue
            shutil.copy2(os.path.join(root, f), os.path.join(dst_dir, f))


def _link_skill(src: str, dst: str) -> None:
    """创建符号链接。失败时回退到复制。"""
    if os.path.exists(dst):
        if os.path.islink(dst):
            os.remove(dst)
        else:
            shutil.rmtree(dst)
    try:
        os.symlink(src, dst, target_is_directory=True)
        print(f"  linked: {dst} -> {src}")
    except OSError:
        _copy_skill(src, dst)
        print(f"  copied: {src} -> {dst} (symlink failed, used copy)")


def deploy_skill(skill_name: str, target_path: str, use_link: bool = False) -> None:
    """部署单个 skill 到目标项目。"""
    src = os.path.join(SKILLS_DIR, skill_name)
    if not os.path.isdir(src):
        print(f"Error: skill '{skill_name}' not found in {SKILLS_DIR}")
        sys.exit(1)

    skills_target = os.path.join(os.path.abspath(target_path), ".claude", "skills")
    os.makedirs(skills_target, exist_ok=True)

    dst = os.path.join(skills_target, os.path.basename(skill_name))

    if use_link or platform.system() != "Windows":
        _link_skill(os.path.abspath(src), dst)
    else:
        _copy_skill(os.path.abspath(src), dst)
        print(f"  copied: {src} -> {dst}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Skills 部署工具")
    parser.add_argument("--list", action="store_true", help="列出所有可用 skill")
    parser.add_argument("--all", action="store_true", help="部署所有 skill")
    parser.add_argument("--link", action="store_true", help="使用符号链接（默认 Windows 用复制）")
    parser.add_argument("skill", nargs="?", help="skill 名称，如 bug-fixer 或 bug-fixer/localizer")
    parser.add_argument("target", nargs="?", help="目标项目路径")

    args = parser.parse_args()

    if args.list:
        skills = list_skills(SKILLS_DIR)
        if not skills:
            print(f"No skills found in {SKILLS_DIR}")
        for s in skills:
            print(f"  {s}")
        return

    if args.all:
        if not args.target:
            print("Error: --all requires a target path")
            sys.exit(1)
        for skill_name in list_skills(SKILLS_DIR):
            # 只部署顶级 skill（跳过子 skill，它们随套件一起部署）
            if "/" not in skill_name:
                print(f"Deploying {skill_name}...")
                deploy_skill(skill_name, args.target, use_link=args.link)
        print("Done.")
        return

    if not args.skill:
        parser.print_help()
        sys.exit(1)

    target = args.target or "."
    deploy_skill(args.skill, target, use_link=args.link)
    print(f"Deployed '{args.skill}' to {os.path.abspath(target)}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证 deploy.py --list**

```bash
python scripts/deploy.py --list
```

Expected: 输出 `jihulab`

- [ ] **Step 3: 验证部署 jihulab 到本项目（链接模式）**

```bash
python scripts/deploy.py jihulab . --link
```

Expected: `linked: .claude/skills/jihulab -> .../skills/jihulab` 或 `copied: ...`

```bash
ls .claude/skills/jihulab/
```

Expected: 看到 SKILL.md 和 jihulab.py（不含 config.json 和 env-config.json）

- [ ] **Step 4: Commit**

```bash
git add scripts/deploy.py
git commit -m "feat: 添加 skill 部署脚本 scripts/deploy.py"
```

---

### Task 3: 创建 bug-fixer 套件骨架

**Files:**
- Create: `skills/bug-fixer/SKILL.md`
- Create: `skills/bug-fixer/localizer/SKILL.md`
- Create: `skills/bug-fixer/analyzer/SKILL.md`
- Create: `skills/bug-fixer/assessor/SKILL.md`
- Create: `skills/bug-fixer/fixer/SKILL.md`

- [ ] **Step 1: 创建目录结构**

```bash
mkdir -p skills/bug-fixer/localizer skills/bug-fixer/analyzer skills/bug-fixer/assessor skills/bug-fixer/fixer
```

- [ ] **Step 2: 编写套件入口 skills/bug-fixer/SKILL.md**

```markdown
---
name: bug-fixer
description: Bug 定位、分析、评估、修复的端到端技能套件。当用户报告 bug、需要排查问题、定位缺陷、分析根因时使用。
---

# Bug Fixer 套件

Bug 修复的端到端流程编排器，按顺序调用子 skill 完成从定位到修复的全流程。

## 触发条件

- 用户报告了一个 bug 或异常行为
- 用户要求排查、定位、分析、修复一个代码缺陷
- 用户提到"bug"、"缺陷"、"异常"、"报错"、"崩溃"、"不工作"
- 用户提供了错误日志、堆栈信息或异常描述

## 输入

- **必须**: bug 的描述或现象说明
- **可选**: 错误日志、堆栈信息、复现步骤、相关代码片段

## 流程

1. 调用 `bug-fixer/localizer` 定位 bug 根因位置
2. 将定位结果传递给 `bug-fixer/analyzer` 分析 bug 机理
3. 将分析结果传递给 `bug-fixer/assessor` 评估影响范围
4. 将评估结果传递给 `bug-fixer/fixer` 执行修复
5. 验证修复结果

**用户可在任意阶段暂停、跳过、或重新执行某个阶段。**

如果用户只要求执行某个阶段（如"帮我定位这个 bug"），则只调用对应的子 skill。

## 输出

完整的 bug 修复报告，包含：
- 根因定位（文件:函数:行号）
- 机理分析（为什么出错）
- 影响评估（影响范围和风险等级）
- 修复代码（代码变更 + 测试建议）

## 依赖

- 子 skill: `localizer`、`analyzer`、`assessor`、`fixer`
- 工具: codegraph（如果可用）、grep、read、bash
```

- [ ] **Step 3: 编写 localizer 骨架 skills/bug-fixer/localizer/SKILL.md**

```markdown
---
name: bug-fixer/localizer
description: Bug 根因定位 — 根据错误描述和代码库定位 bug 的根因文件、函数和行号。
---

# Bug Localizer（Bug 定位器）

根据 bug 描述、错误日志或异常信息，在代码库中定位根因位置。

## 触发条件

- 用户要求定位 bug 位置
- 用户提供了错误日志或堆栈信息需要分析
- 用户说"帮我找到问题在哪"、"这个 bug 在哪里"

## 输入

- **必须**: bug 描述（现象、错误信息、异常行为）
- **可选**: 错误日志、堆栈信息、复现步骤

## 流程

1. 解析 bug 描述，提取关键线索（错误消息、模块名、函数名、文件路径）
2. 如果有堆栈信息，从堆栈底部向上追溯用户代码
3. 使用 codegraph 或 grep 搜索相关代码符号
4. 阅读候选代码，确认根因位置
5. 输出定位结果

## 输出

```markdown
## 定位结果

### 根因位置
- **文件**: `path/to/file.py`
- **函数**: `function_name`
- **行号**: 42-45

### 关键线索
- [列出定位过程中发现的关键信息]

### 相关代码上下文
- [相关文件/函数的简要说明]

### 置信度
- 高/中/低 [并说明原因]
```

## 依赖

- 工具: codegraph_search、codegraph_trace、codegraph_context、Grep、Read
```

- [ ] **Step 4: 编写 analyzer 骨架 skills/bug-fixer/analyzer/SKILL.md**

```markdown
---
name: bug-fixer/analyzer
description: Bug 机理分析 — 深入分析 bug 的根因链和数据流，解释为什么出错。
---

# Bug Analyzer（Bug 分析器）

基于定位结果，深入分析 bug 的机理、根因链和数据流。

## 触发条件

- 用户要求分析 bug 原因
- 已完成 bug 定位，需要深入理解出错机理
- 用户说"分析这个 bug"、"为什么会出现这个问题"

## 输入

- **必须**: 定位结果（来自 localizer 或用户手动提供）
- **可选**: 相关代码上下文

## 流程

1. 阅读根因位置的代码
2. 追踪数据流和调用链（codegraph_trace）
3. 分析错误传播路径
4. 理解为什么正确的逻辑会产生错误结果
5. 输出分析结果

## 输出

```markdown
## 分析结果

### Bug 机理
[描述 bug 的本质原因]

### 根因链
1. A 触发了 B
2. B 导致了 C
3. C 产生了最终错误

### 数据流
[关键变量的流转过程，标注出错点]

### 前提条件
[触发这个 bug 需要满足的条件]
```

## 依赖

- 工具: codegraph_trace、codegraph_callees、codegraph_callers、Read
- 可选前置: bug-fixer/localizer
```

- [ ] **Step 5: 编写 assessor 骨架 skills/bug-fixer/assessor/SKILL.md**

```markdown
---
name: bug-fixer/assessor
description: Bug 影响评估 — 评估 bug 的影响范围、风险等级，并给出修复建议。
---

# Bug Assessor（Bug 评估器）

基于分析结果，评估 bug 的影响范围、风险等级，并给出修复方向建议。

## 触发条件

- 用户要求评估 bug 的影响
- 已完成 bug 分析，需要评估修复方案
- 用户说"评估影响范围"、"修复风险大吗"

## 输入

- **必须**: 分析结果（来自 analyzer 或用户手动提供）

## 流程

1. 基于分析结果，识别所有受影响的模块和功能
2. 使用 codegraph_impact 分析修改的传播范围
3. 评估修复的复杂度和风险
4. 提出修复方向建议

## 输出

```markdown
## 评估结果

### 影响范围
- 直接影响: [受影响的模块/功能]
- 间接影响: [可能受影响的相关模块]

### 风险等级
- **等级**: 低/中/高
- **理由**: [为什么是这个等级]

### 修复建议
- **方向**: [修复的主要思路]
- **注意事项**: [修复时需要特别关注的点]
- **回归风险**: [修复可能引入的新问题]

### 影响的调用方
[列出受影响的上下游调用方]
```

## 依赖

- 工具: codegraph_impact、codegraph_callers、Read
- 可选前置: bug-fixer/analyzer
```

- [ ] **Step 6: 编写 fixer 骨架 skills/bug-fixer/fixer/SKILL.md**

```markdown
---
name: bug-fixer/fixer
description: Bug 修复执行 — 根据评估结果编写修复代码和测试用例。
---

# Bug Fixer（Bug 修复器）

基于评估结果，编写修复代码并生成测试建议。

## 触发条件

- 用户要求修复 bug
- 已完成 bug 评估，准备执行修复
- 用户说"帮我修这个 bug"、"写修复代码"

## 输入

- **必须**: 评估结果（来自 assessor 或用户手动提供的修复方向）
- **推荐**: 分析结果和定位结果作为额外上下文

## 流程

1. 基于评估建议确定修复策略
2. 编写修复代码（使用 Edit 工具）
3. 确保修复不引入新问题
4. 生成测试建议
5. 输出修复结果

## 输出

```markdown
## 修复结果

### 修复策略
[简述修复方案]

### 代码变更
- `path/to/file.py:42-45` — [变更说明]

### 测试建议
1. [测试用例 1: 验证修复]
2. [测试用例 2: 验证不引入回归]

### 验证步骤
- [ ] 运行相关测试套件
- [ ] 手动验证修复效果
```

## 依赖

- 工具: Edit、Write、Bash（运行测试）
- 可选前置: bug-fixer/assessor
```

- [ ] **Step 7: 验证 deploy.py 能识别新 skill**

```bash
python scripts/deploy.py --list
```

Expected: 输出包含：
```
  bug-fixer
  bug-fixer/analyzer
  bug-fixer/assessor
  bug-fixer/fixer
  bug-fixer/localizer
  jihulab
```

- [ ] **Step 8: Commit**

```bash
git add skills/bug-fixer/
git commit -m "feat: 创建 bug-fixer 套件骨架（localizer/analyzer/assessor/fixer）"
```

---

### Task 4: 充实 localizer 子 skill 内容

**Files:**
- Modify: `skills/bug-fixer/localizer/SKILL.md`

Task 3 创建了 localizer 的骨架，现在填充完整的定位方法论。

- [ ] **Step 1: 将 skills/bug-fixer/localizer/SKILL.md 替换为完整版本**

```markdown
---
name: bug-fixer/localizer
description: Bug 根因定位 — 根据错误描述和代码库定位 bug 的根因文件、函数和行号。当用户报告 bug、异常、报错，或需要排查问题时使用。
---

# Bug Localizer（Bug 定位器）

根据 bug 描述、错误日志或异常信息，在代码库中定位根因位置。

## 触发条件

- 用户报告了一个 bug 或异常行为
- 用户提供了错误日志、堆栈信息、异常描述
- 用户说"帮我定位这个 bug"、"找到问题在哪"、"这个报错什么原因"
- 套件 `bug-fixer` 编排流程的第一阶段

## 输入

- **必须**: bug 描述（至少包含以下之一）：
  - 错误现象描述
  - 错误消息或异常类型
  - 堆栈信息（traceback）
  - 复现步骤
- **可选**: 用户猜测的可能原因、相关代码片段

## 定位方法论

根据输入类型选择定位策略：

### 策略 A：有堆栈信息

1. 从堆栈最底部（最内层）开始，找到**第一个项目自身的代码帧**（跳过第三方库和框架代码）
2. 阅读该帧对应的代码行，判断是直接出错还是被上游错误传播
3. 如果是错误传播，向上追溯堆栈中的下一个项目代码帧
4. 重复直到找到根因帧

### 策略 B：有错误消息，无堆栈

1. 提取错误消息中的关键标识（错误类型、错误文本、模块名）
2. 使用 `codegraph_search` 搜索抛出该错误的代码位置
3. 使用 `Grep` 搜索错误消息字符串在代码中的出现位置
4. 阅读候选位置，确认是抛出点还是捕获/处理点
5. 从抛出点向上追踪数据流，找到根因

### 策略 C：只有现象描述

1. 从描述中提取关键词（功能名、模块名、操作名）
2. 使用 `codegraph_context` 获取相关模块的上下文
3. 使用 `Grep` 搜索相关功能代码
4. 根据功能模块推断可能的出错位置
5. 阅读 Read 相关代码，缩小定位范围

### 通用步骤（所有策略都执行）

6. 定位到候选代码后，使用 `codegraph_trace` 追踪调用链，验证数据流
7. 使用 `Read` 阅读根因代码及其上下文（前后各 20 行）
8. 确认定位结果，评估置信度

## 流程（Checklist）

- [ ] 解析输入，确定可用的定位线索
- [ ] 选择定位策略（A/B/C）
- [ ] 执行策略中的搜索和追踪步骤
- [ ] 阅读候选代码，确认根因
- [ ] 追踪调用链验证定位
- [ ] 输出定位结果

## 输出

```markdown
## 定位结果

### 根因位置
- **文件**: `path/to/file.ext`
- **函数/方法**: `function_name`
- **行号范围**: 42-45

### 关键线索
- [列出定位过程中发现的关键信息，如错误类型、关键变量值]

### 相关代码上下文
- [列出相关的上下游函数/模块，帮助后续分析]

### 定位路径
- [简述定位过程：从哪里开始，经过哪些步骤，为什么锁定这个位置]

### 置信度
- **等级**: 高/中/低
- **理由**: [为什么是这个置信度]
```

## 依赖

- 工具:
  - `codegraph_search` — 按名称搜索符号
  - `codegraph_context` — 获取任务相关上下文
  - `codegraph_trace` — 追踪调用链
  - `codegraph_callers` — 查找调用方
  - `Grep` — 搜索错误消息字符串
  - `Read` — 阅读代码文件
- 无前置 skill 依赖（可独立使用）
```

- [ ] **Step 2: 验证文件完整性**

```bash
wc -l skills/bug-fixer/localizer/SKILL.md
```

Expected: 大约 90-100 行

- [ ] **Step 3: Commit**

```bash
git add skills/bug-fixer/localizer/SKILL.md
git commit -m "feat: 充实 bug-fixer/localizer 子 skill 的完整定位方法论"
```

---

### Task 5: 部署验证并清理

**Files:**
- Modify: `.claude/skills/`（通过 deploy 脚本更新）

- [ ] **Step 1: 清理 .claude/skills/ 并重新部署全部 skill**

```bash
rm -rf .claude/skills/*
python scripts/deploy.py --all . --link
```

Expected: 输出每个 skill 的部署结果

- [ ] **Step 2: 验证部署结果**

```bash
ls .claude/skills/
```

Expected: 看到 `bug-fixer` 和 `jihulab`

```bash
ls .claude/skills/bug-fixer/
```

Expected: 看到 `SKILL.md`、`localizer`、`analyzer`、`assessor`、`fixer`

```bash
ls .claude/skills/jihulab/
```

Expected: 看到 `SKILL.md` 和 `jihulab.py`（不含 config.json 和 env-config.json）

- [ ] **Step 3: Commit 最终状态**

```bash
git add -A
git status
```

检查是否有不该提交的文件（config.json、env-config.json 等）。确认无误后：

```bash
git commit -m "chore: 完成项目重构，部署验证通过"
```
