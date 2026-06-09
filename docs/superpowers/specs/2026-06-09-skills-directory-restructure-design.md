# Design: Skills 目录结构重组

## 背景

当前项目的脚本分散在 `scripts/` 和 `skills/` 两个位置，且 `scripts/deploy.py` 和 `scripts/install.py` 的功能已被 `skills-collect` skill 覆盖。需要统一结构：每个 skill 的脚本放到 `skills/{skill}/scripts/` 子目录下，删除已废弃的项目级脚本。

## 目标

- 每个 skill 的脚本统一放在 `skills/{skill}/scripts/` 下
- 删除已废弃的 `scripts/deploy.py` 和 `scripts/install.py`
- 更新 SKILL.md 中对脚本的路径引用

## 变更清单

| 操作 | 来源 | 目标 |
|------|------|------|
| 移动 | `scripts/ops.py` | `skills/opser/scripts/ops.py` |
| 移动 | `skills/langfuser/setup.py` | `skills/langfuser/scripts/setup.py` |
| 删除 | `scripts/deploy.py` | — |
| 删除 | `scripts/install.py` | — |
| 新建 | — | `skills/opser/SKILL.md`（从全局集成） |
| 更新 | `skills/langfuser/SKILL.md` | 脚本路径引用 `setup.py` → `scripts/setup.py` |
| 更新 | `skills/opser/SKILL.md` | 脚本路径引用 |

## 最终目录结构

```
skills/
├── bug-killer/
│   ├── SKILL.md
│   ├── bug-analyzer/SKILL.md
│   ├── bug-fix/SKILL.md
│   └── context-manager/SKILL.md
├── langfuser/
│   ├── SKILL.md
│   └── scripts/
│       └── setup.py
├── opser/
│   ├── SKILL.md
│   └── scripts/
│       └── ops.py
└── skills-push/
    └── SKILL.md

scripts/              ← 删除整个目录
```

## 详细变更

### 1. opser skill 集成 + ops.py 移动

opser 目前仅在全局 `~/.claude/skills/opser/` 存在，项目中没有。需要：

1. 从全局复制 opser SKILL.md 到 `skills/opser/`
2. 将 `scripts/ops.py` 移动到 `skills/opser/scripts/ops.py`
3. 更新 opser SKILL.md 中的路径引用：`opser.py` → `<skill-dir>/scripts/ops.py` 或 `scripts/ops.py`
4. 排除敏感文件（如有）

### 2. langfuser setup.py 移动

1. 创建 `skills/langfuser/scripts/` 目录
2. 移动 `skills/langfuser/setup.py` → `skills/langfuser/scripts/setup.py`
3. 更新 langfuser SKILL.md 中 `setup.py` 的路径引用：
   - `python skills/langfuser/setup.py` → `python <skill-dir>/scripts/setup.py`

### 3. 删除旧 scripts/ 目录

```bash
rm scripts/deploy.py
rm scripts/install.py
rmdir scripts/  # 删除空目录（ops.py 已移走）
```

### 4. 更新 SKILL.md 路径引用

**langfuser SKILL.md** 中引用 setup.py 的位置：

- 前置条件：`python skills/langfuser/setup.py` → `python <skill-dir>/scripts/setup.py`

**opser SKILL.md** 中引用 ops.py 的位置：

- `<skill-dir>/opser.py` → `<skill-dir>/scripts/ops.py`
- `<skill-dir>/setup.py` → `<skill-dir>/scripts/setup.py`（如有）

## 验证方式

1. 确认 `scripts/` 目录已不存在
2. 确认 `skills/langfuser/scripts/setup.py` 存在且可执行
3. 确认 `skills/opser/scripts/ops.py` 存在
4. 确认 SKILL.md 中无残留的旧路径引用
5. `git log --oneline` 确认提交记录
