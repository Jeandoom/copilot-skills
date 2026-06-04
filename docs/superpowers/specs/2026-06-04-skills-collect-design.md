# Skills-Collect Skill 设计规格

## 概述

skills-collect 是一个 Claude Code skill，用于自动化将外部 skill 集成到本项目的 `skills/` 目录中，并处理依赖收集和路径定制。支持两种模式：全新集成和增量更新。

## 文件位置

```
skills/skills-collect/SKILL.md
```

## 触发条件

- "集成 skill"、"收集 skill"、"更新 skill"
- "skills-collect"、"skill 同步"
- 用户提到要将某个 skill 加入本项目

## 输入

- **必须**：skill 名称（如 `patent`、`jihulab`）
- **可选**：源路径（不提供时自动查找 `~/.claude/skills/`）

## 执行流程

### 步骤 1：定位源 skill

查找优先级：
1. `~/.claude/skills/<name>/`
2. `~/.claude/plugins/` 下递归搜索
3. 仍未找到 → 询问用户提供路径

### 步骤 2：收集全部文件

1. 列出源目录下所有文件（排除 `__pycache__`、`.pyc`）
2. 扫描 SKILL.md 内容，提取所有引用的文件/目录路径（如 `tools/md2docx.py`、`模板/`）
3. 对每个引用路径：在源目录下存在 → 包含；不存在 → 提示用户提供实际位置
4. 汇总完整文件清单，展示给用户确认

### 步骤 3：复制到 skills/ 目录

按原始相对路径结构复制所有文件到 `skills/<name>/`。

### 步骤 4：路径扫描与定制

扫描 SKILL.md 中的可疑硬编码：

- **绝对路径**（如 `C:\Python313\python.exe`、`/usr/local/bin/`）→ 提示用户是否替换为通用形式
- **项目特定路径**（如 `tools/md2docx.py`）→ 提示是否替换为 `<skill-dir>/tools/md2docx.py`
- 用户确认后执行替换

### 步骤 5：更新检测（仅更新模式）

当 `skills/<name>/` 已存在时：

1. 对比源目录和 `skills/<name>/` 的文件列表差异（新增/删除/修改）
2. 对修改的文件展示 diff 摘要
3. 用户确认后覆盖更新
4. **保留路径定制**：对比更新前后 SKILL.md，将源文件中与已有定制路径对应的新内容，按已定制的形式写入（如源文件新增了 `tools/xxx.py` 的引用，而已有定制为 `<skill-dir>/tools/`，则新引用也使用 `<skill-dir>/tools/` 前缀）

### 步骤 6：提交

生成 commit，内容包含：
- 集成/更新标记
- 文件清单
- 路径定制说明（如有）

## 依赖

- 工具：Bash（文件操作、git）、Read（扫描 SKILL.md）、Edit（路径替换）
- 无前置 skill 依赖

## 边界情况处理

| 场景 | 处理方式 |
|---|---|
| skill 依赖散落在多个目录 | 步骤 2 中检测到缺失时，逐个询问用户提供路径 |
| SKILL.md 引用了不存在的路径 | 警告用户，跳过该引用，不中断流程 |
| 更新时源 skill 有新增文件 | 正常包含新文件，diff 摘要中体现 |
| 更新时源 skill 删除了文件 | diff 摘要中标注，用户确认后删除 |
| 路径定制与新增内容冲突 | 保留已有定制，新增内容不做自动替换 |
