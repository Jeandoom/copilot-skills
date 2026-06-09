# Skills 目录结构重组 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将脚本从 `scripts/` 和 skill 根目录移到 `skills/{skill}/scripts/` 子目录，删除废弃脚本。

**Architecture:** 纯文件移动 + SKILL.md 路径引用更新。3 个 task 串行执行（opser 集成 → langfuser 移动 → 清理旧目录）。

**Tech Stack:** 文件操作（git mv）、Edit（SKILL.md 路径更新）

---

### Task 1: 集成 opser skill + 移动 ops.py

**Files:**
- Create: `skills/opser/SKILL.md`（从全局复制）
- Move: `scripts/ops.py` → `skills/opser/scripts/ops.py`
- Note: opser 的 `opser.py` 和 `setup.py` 也需从全局复制到 `skills/opser/scripts/`
- Note: `config.json` 含凭据，排除

- [ ] **Step 1: 创建 opser skill 目录结构**

```bash
mkdir -p skills/opser/scripts
```

- [ ] **Step 2: 从全局复制 opser skill 文件**

```bash
cp "C:/Users/admin/.claude/skills/opser/SKILL.md" skills/opser/
cp "C:/Users/admin/.claude/skills/opser/opser.py" skills/opser/scripts/
cp "C:/Users/admin/.claude/skills/opser/setup.py" skills/opser/scripts/
```

排除 `config.json`（含凭据）。

- [ ] **Step 3: 移动项目 scripts/ops.py 到 opser**

```bash
git mv scripts/ops.py skills/opser/scripts/ops.py
```

- [ ] **Step 4: 更新 opser SKILL.md 路径引用**

将所有 `<skill-dir>/opser.py` 替换为 `<skill-dir>/scripts/opser.py`，`<skill-dir>/setup.py` 替换为 `<skill-dir>/scripts/setup.py`：

具体替换（共 11 处）：
- Line 21: `python <skill-dir>/setup.py` → `python <skill-dir>/scripts/setup.py`
- Line 29: `<skill-dir>/opser.py` → `<skill-dir>/scripts/opser.py`
- Line 37: `python <skill-dir>/opser.py git-info` → `python <skill-dir>/scripts/opser.py git-info`
- Line 46: `python <skill-dir>/opser.py projects` → `python <skill-dir>/scripts/opser.py projects`
- Line 47: `python <skill-dir>/opser.py clusters` → `python <skill-dir>/scripts/opser.py clusters`
- Line 48: `python <skill-dir>/opser.py git-info` → `python <skill-dir>/scripts/opser.py git-info`
- Line 52: `python <skill-dir>/opser.py git-info` → `python <skill-dir>/scripts/opser.py git-info`
- Line 53: `python <skill-dir>/opser.py git-info` → `python <skill-dir>/scripts/opser.py git-info`
- Line 60: `python <skill-dir>/opser.py projects` → `python <skill-dir>/scripts/opser.py projects`
- Line 68: `python <skill-dir>/opser.py clusters` → `python <skill-dir>/scripts/opser.py clusters`
- Line 76: `python <skill-dir>/opser.py deployments` → `python <skill-dir>/scripts/opser.py deployments`
- Line 86: `python <skill-dir>/opser.py products` → `python <skill-dir>/scripts/opser.py products`
- Line 92: `setup.py` → `scripts/setup.py`

最快方法：`<skill-dir>/opser.py` → `<skill-dir>/scripts/opser.py`（replace_all），`<skill-dir>/setup.py` → `<skill-dir>/scripts/setup.py`（replace_all）。

- [ ] **Step 5: 更新 opser scripts/setup.py 中的自身路径引用**

setup.py 中引用了 `skills/opser/setup.py`，需更新：

```bash
grep -n "skills/opser" skills/opser/scripts/setup.py
```

如有引用，更新为 `skills/opser/scripts/setup.py`。

- [ ] **Step 6: 提交**

```bash
git add skills/opser/ scripts/ops.py
git commit -m "feat: 集成 opser skill，脚本移至 scripts/ 子目录

文件清单：
- SKILL.md（从全局复制）
- scripts/opser.py（从全局复制）
- scripts/setup.py（从全局复制）
- scripts/ops.py（从项目 scripts/ 移入）

路径更新：
- <skill-dir>/opser.py → <skill-dir>/scripts/opser.py
- <skill-dir>/setup.py → <skill-dir>/scripts/setup.py

排除：config.json（含凭据）"
```

---

### Task 2: 移动 langfuser setup.py

**Files:**
- Move: `skills/langfuser/setup.py` → `skills/langfuser/scripts/setup.py`
- Modify: `skills/langfuser/SKILL.md`（路径引用更新）

- [ ] **Step 1: 创建目录并移动文件**

```bash
mkdir -p skills/langfuser/scripts
git mv skills/langfuser/setup.py skills/langfuser/scripts/setup.py
```

- [ ] **Step 2: 更新 langfuser SKILL.md 路径引用**

3 处引用需更新：

Line 22:
```
原文: 已运行 `python skills/langfuser/setup.py` 完成配置
替换: 已运行 `python <skill-dir>/scripts/setup.py` 完成配置
```

Line 235:
```
原文: 不可用则提示运行 setup.py
替换: 不可用则提示运行 scripts/setup.py
```

Line 251:
```
原文: 配置: `skills/langfuser/config.json`（通过 setup.py 配置）
替换: 配置: `skills/langfuser/config.json`（通过 scripts/setup.py 配置）
```

- [ ] **Step 3: 更新 setup.py 中的自身路径引用**

```bash
grep -n "skills/langfuser" skills/langfuser/scripts/setup.py
```

如果有引用路径，更新为 `skills/langfuser/scripts/`。

- [ ] **Step 4: 提交**

```bash
git add skills/langfuser/
git commit -m "refactor: move langfuser setup.py to scripts/ subdirectory

路径更新：
- skills/langfuser/setup.py → skills/langfuser/scripts/setup.py
- SKILL.md 中引用同步更新"
```

---

### Task 3: 删除旧 scripts/ 目录

**Files:**
- Delete: `scripts/deploy.py`
- Delete: `scripts/install.py`
- Delete: `scripts/` 目录（ops.py 已在 Task 1 移走）

- [ ] **Step 1: 删除废弃脚本**

```bash
git rm scripts/deploy.py scripts/install.py
```

- [ ] **Step 2: 确认 scripts/ 目录状态**

```bash
ls scripts/ 2>/dev/null && echo "目录仍有文件" || echo "目录已空或不存在"
```

如果目录仍有文件，检查是否需要保留。如果已空，git 会自动忽略空目录。

- [ ] **Step 3: 检查项目其他文件是否引用 scripts/ 目录**

```bash
grep -rn "scripts/deploy\|scripts/install\|scripts/ops" --include="*.md" --include="*.py" .
```

Expected: 无引用（deploy/install 已废弃，ops 已更新路径）。

- [ ] **Step 4: 提交**

```bash
git add -A scripts/
git commit -m "chore: remove deprecated scripts/ directory

删除：
- scripts/deploy.py（功能已由 skills-collect skill 覆盖）
- scripts/install.py（功能已由 skills-collect skill 覆盖）
- scripts/ops.py（已移至 skills/opser/scripts/ops.py）"
```
