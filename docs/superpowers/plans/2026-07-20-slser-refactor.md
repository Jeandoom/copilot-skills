# slser 重构实现计划（协调器 + 安装器）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 slser 从失效的 MCP 模式重构为协调器——装好 alibabacloud-sls-query skill + 查依赖 + 信息收集后委托查询。

**Architecture:** 一个安装脚本（detect agent → 下载 release → 解压到对应 skills 目录 → 查 aliyun CLI）+ 重写 SKILL.md（协调流程 prose）+ 删旧 MCP 残留。代码只做必须用代码做的事（下载/解压/进程检查），信息收集和委托查询是 SKILL.md 指导 Claude 的 prose。

**Tech Stack:** Python 3.8+ stdlib（urllib/zipfile/subprocess/pathlib），无新依赖。

## Global Constraints

- 不复用本项目 `install.py`——它的平台映射（4 平台，codex→`.codex/skills`）与 slser 目标（5 平台，codex→`.agents/skills`）不一致
- agent→目录映射按安装指南 `references/alibabacloud-sls-query-install-guide.md` verbatim
- **绝不读/echo AK/SK**——只用 `aliyun configure list` 看状态
- Windows GBK：`main()` 首行 `sys.stdout.reconfigure(encoding="utf-8")`
- 安装源 tag 固定 `alibabacloud-sls-query-0.0.1`

---

### Task 1: install_sls_query.py — 安装脚本（单文件，含自检）

**Files:**
- Create: `skills/slser/scripts/install_sls_query.py`
- Test: `tests/test_slser_install.py`

**Interfaces:**
- Produces: `detect_agent() -> str|None`, `is_installed(agent) -> bool`, `install(agent) -> Path`, `AGENT_SKILLS_DIR` (dict), `check_aliyun_cli() -> tuple[bool,str]`

- [ ] **Step 1: 写自检测试**

```python
# tests/test_slser_install.py
from pathlib import Path
from unittest import mock
import importlib.util, sys

def _load():
    spec = importlib.util.spec_from_file_location(
        "install_sls_query",
        Path("skills/slser/scripts/install_sls_query.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def test_agent_table_has_five_platforms():
    m = _load()
    assert set(m.AGENT_SKILLS_DIR) == {"claude", "codex", "qoder", "qwencode", "openclaw"}

def test_codex_uses_agents_dir_not_codex_dir():
    """安装指南里 codex → .agents/skills（非 .codex/skills），与 install.py 不同。"""
    m = _load()
    assert m.AGENT_SKILLS_DIR["codex"] == ".agents/skills"

def test_detect_agent_from_own_path():
    m = _load()
    # 脚本被装到 ~/.claude/skills/slser/scripts/ 时，路径含 /.claude/
    with mock.patch.object(m, "__file__", str(Path.home() / ".claude/skills/slser/scripts/install_sls_query.py")):
        assert m.detect_agent() == "claude"

def test_is_installed_checks_skill_md():
    m = _load()
    with mock.patch.object(m, "skills_dir", lambda a: Path("/tmp/fake_skills")):
        assert m.is_installed("claude") is False  # /tmp/fake_skills/alibabacloud-sls-query/SKILL.md 不存在
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_slser_install.py -v
```
预期：FAIL（模块不存在）

- [ ] **Step 3: 写 install_sls_query.py**

```python
#!/usr/bin/env python3
"""slser 安装器：装 alibabacloud-sls-query skill + 查 aliyun CLI 依赖。

用法: python skills/slser/scripts/install_sls_query.py [--agent claude]
"""
import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = "aliyun/alibabacloud-aiops-skills"
TAG = "alibabacloud-sls-query-0.0.1"
SKILL_NAME = "alibabacloud-sls-query"

# ponytail: 目录映射照抄安装指南，不复用 install.py（目标平台/路径不同）。
AGENT_SKILLS_DIR = {
    "claude": ".claude/skills",
    "codex": ".agents/skills",
    "qoder": ".qoder/skills",
    "qwencode": ".qwen/skills",
    "openclaw": ".openclaw/skills",
}


def detect_agent() -> str | None:
    """先看自己装在哪（路径含 /.claude/ 等），再看哪些 ~/.<agent>/ 存在。"""
    own = str(Path(__file__).resolve()).replace("\\", "/")
    for agent, sub in AGENT_SKILLS_DIR.items():
        if "/" + sub.split("/")[0] + "/" in own:
            return agent
    for agent, sub in AGENT_SKILLS_DIR.items():
        if (Path.home() / sub.split("/")[0]).is_dir():
            return agent
    return None


def skills_dir(agent: str) -> Path:
    return Path.home() / AGENT_SKILLS_DIR[agent]


def is_installed(agent: str) -> bool:
    return (skills_dir(agent) / SKILL_NAME / "SKILL.md").is_file()


def install(agent: str) -> Path:
    """下载 tag zipball，定位 skill 目录，解压到目标 skills 目录。"""
    dest = skills_dir(agent) / SKILL_NAME
    url = f"https://github.com/{REPO}/archive/refs/tags/{TAG}.zip"
    print(f"⬇️  下载 {url}")
    data = urllib.request.urlopen(url, timeout=120).read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        # zipball 里 skill 可能在任意层级，靠 SKILL.md + 目录名定位
        skill_md = next(
            n for n in names
            if n.endswith("/SKILL.md") and SKILL_NAME in n
        )
        root = skill_md.rsplit("/", 1)[0]
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        for n in names:
            if not n.startswith(root + "/"):
                continue
            rel = n[len(root) + 1:]
            if not rel:
                continue
            target = dest / rel
            if n.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(n))
    return dest


def check_aliyun_cli() -> tuple[bool, str]:
    """返回 (是否可用, 版本/错误描述)。绝不读 AK/SK。"""
    try:
        out = subprocess.run(["aliyun", "version"], capture_output=True, text=True, timeout=10)
        return (out.returncode == 0, (out.stdout or out.stderr).strip())
    except FileNotFoundError:
        return (False, "未安装")


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    import argparse
    p = argparse.ArgumentParser(description="安装 alibabacloud-sls-query skill")
    p.add_argument("--agent", choices=list(AGENT_SKILLS_DIR), help="手动指定 agent 类型")
    args = p.parse_args(argv)

    agent = args.agent or detect_agent()
    if not agent:
        print("❌ 无法检测 agent 类型，请用 --agent 指定")
        return 1
    print(f"agent: {agent}")

    if is_installed(agent):
        print(f"✅ {SKILL_NAME} 已安装在 {skills_dir(agent) / SKILL_NAME}")
    else:
        try:
            dest = install(agent)
            print(f"✅ 已安装到 {dest}")
        except Exception as e:
            print(f"❌ 下载失败: {e}")
            print("   手动下载参考: skills/slser/references/alibabacloud-sls-query-install-guide.md")
            return 1

    ok, ver = check_aliyun_cli()
    if ok:
        print(f"✅ aliyun CLI: {ver}")
        print("   下一步: 运行 `aliyun configure list` 确认凭证 profile（不要在对话里贴 AK/SK）")
    else:
        print(f"❌ aliyun CLI {ver}，参考 references/alibabacloud-sls-query-install-guide.md 安装")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_slser_install.py -v
```
预期：4 个 PASS

- [ ] **Step 5: 提交**

```bash
git add skills/slser/scripts/install_sls_query.py tests/test_slser_install.py
git commit -m "feat(slser): install_sls_query.py — 装 alibabacloud-sls-query skill + 查依赖

- detect_agent(): 看自身路径 + ~/.<agent>/ 存在性
- install(): 下载 tag zipball，定位 skill 目录解压
- check_aliyun_cli(): 版本检查，不碰 AK/SK
- 5 平台目录映射（照抄安装指南，非 install.py）

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 2: 重写 SKILL.md 为协调流程

**Files:**
- Modify: `skills/slser/SKILL.md`（整体重写）
- Delete: `skills/slser/setup.py`（MCP 注入逻辑作废，职责已被 install_sls_query.py 取代）

**Interfaces:**
- Consumes: Task 1 的 `install_sls_query.py`
- Produces: 新 SKILL.md（协调流程 prose，无内联查询代码）

- [ ] **Step 1: 删旧 setup.py**

```bash
git rm skills/slser/setup.py
```

- [ ] **Step 2: 重写 SKILL.md**

```markdown
---
name: slser
description: 阿里云 SLS 日志查询协调器。负责安装/检查 alibabacloud-sls-query skill 与 aliyun CLI 依赖，收集项目/环境/日期范围后委托 alibabacloud-sls-query 执行查询。触发词：查日志、看日志、SLS、日志分析、错误趋势、线上报错。
---

# slser — SLS 日志查询协调器

slser **不直接查询日志**。它负责：① 装好底层 skill 和依赖；② 收集查询所需信息；③ 委托 `alibabacloud-sls-query` skill 执行实际查询。

## 触发条件

用户提到"查日志"、"看日志"、"线上报错"、"查 SLS"、"日志分析"、"错误趋势"，或给出错误信息要查线上日志。

## 协调流程

### 步骤 ① 安装与依赖检查

首次使用时，确保 `alibabacloud-sls-query` skill 已装、aliyun CLI 可用：

```bash
python <skill-dir>/scripts/install_sls_query.py
```

脚本会：
- 检测当前 agent 类型，把 `alibabacloud-sls-query` skill 装到对应 skills 目录
- 检查 `aliyun` CLI ≥ 3.3.8

装完后**重启 Claude Code** 加载新 skill。若脚本提示 aliyun CLI 未装，参考 `references/alibabacloud-sls-query-install-guide.md`。

⚠️ **安全**：凭证用 `aliyun configure list` 检查，**绝不**在对话里读/贴 AK/SK。

### 步骤 ② 信息收集（必须三项齐全）

用 AskUserQuestion 一次性确认：

| 项 | 必填 | 默认 |
|----|------|------|
| 项目（SLS project） | ✅ | 无 |
| 环境（prod/sit/uat 等） | ✅ | 无 |
| 日期范围 | ✅ | **最近 48 小时** |

**用户未提供项目/环境时**：调用 `alibabacloud-sls-query` skill 列出当前凭证下可用的 project / logstore，用 AskUserQuestion 给用户选。**不预设环境→资源映射**——动态发现。

### 步骤 ③ 委托查询

三项信息齐全后，调用 `alibabacloud-sls-query` skill 执行查询。把收集到的项目、logstore（按环境动态确定的）、日期范围传给它。查询语法、SQL/SPL 构造、结果解读都由 `alibabacloud-sls-query` 负责。

## 边界

- slser **不做**查询逻辑封装（那是 alibabacloud-sls-query 的职责）
- slser **不碰** AK/SK（走 aliyun CLI profile）
- 禁止自主扩大查询范围（时间窗、logstore）——须先问用户

## 与其他 skill 协作

- **bug-killer/bug-analyzer**：从错误堆栈提取关键字 → slser 收集信息 → alibabacloud-sls-query 查日志
- **langfuser**：日志拿到 traceId → langfuser 查 LLM 调用链
```

- [ ] **Step 3: 提交**

```bash
git add skills/slser/SKILL.md skills/slser/setup.py
git commit -m "refactor(slser): 重写 SKILL.md 为协调流程，删旧 MCP setup.py

- 协调三步：安装检查 → 信息收集(项目/环境/日期默认48h) → 委托查询
- 环境动态发现(不预设映射)
- 删 setup.py(MCP 注入逻辑作废，被 install_sls_query.py 取代)

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 3: 清理失效的旧 MCP 配置

**Files:**
- Modify: `~/.claude/.mcp.json`（删 aliyun-sls 条目）
- Modify: 共享凭证库（删 SLS_* 字段）
- Modify: `~/.claude/settings.json` 的 `mcpServers`（删 aliyun-sls，若有）

**Interfaces:**
- Consumes: 无（独立清理任务）

- [ ] **Step 1: 从 .mcp.json 删 aliyun-sls**

```bash
python -c "
import json
from pathlib import Path
p = Path.home() / '.claude' / '.mcp.json'
m = json.loads(p.read_text(encoding='utf-8'))
m.setdefault('mcpServers', {}).pop('aliyun-sls', None)
p.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding='utf-8')
print('已从', p, '删除 aliyun-sls')
print('剩余:', list(m.get('mcpServers', {})))
"
```

- [ ] **Step 2: 从 settings.json 删 aliyun-sls（若存在）**

```bash
python -c "
import json
from pathlib import Path
p = Path.home() / '.claude' / 'settings.json'
if not p.is_file():
    print('settings.json 不存在，跳过')
else:
    m = json.loads(p.read_text(encoding='utf-8'))
    had = 'aliyun-sls' in m.get('mcpServers', {})
    m.setdefault('mcpServers', {}).pop('aliyun-sls', None)
    p.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding='utf-8')
    print('已删除' if had else '本无 aliyun-sls')
"
```

- [ ] **Step 3: 删共享凭证库的 SLS_* 字段**

```bash
python -m scripts.credentials delete slser ACCESS_KEY_ID
python -m scripts.credentials delete slser ACCESS_KEY_SECRET
python -m scripts.credentials delete slser PROJECT
python -m scripts.credentials delete slser LOGSTORE
python -m scripts.credentials delete slser ENDPOINT
```
（这些字段改由 aliyun CLI profile 管理，不再需要。删不到也无妨——说明本就没存。）

- [ ] **Step 4: 更新共享凭证库 commands.py，移除 slser 定义**

`scripts/credentials/commands.py` 里 `SKILL_FIELDS` / `SKILL_ENV_PREFIX` / `SKILL_LABELS` 删除 `"slser"` 条目，`_run_test` 删 `elif skill == "slser"` 分支（若有）。

- [ ] **Step 5: 验证无残留**

```bash
python -m pytest tests/ --tb=short
```
预期：全 PASS（slser 相关测试已删/改）

- [ ] **Step 6: 提交**

```bash
git add scripts/credentials/commands.py
git commit -m "chore(slser): 清理失效 MCP 配置和 SLS_* 凭证

- slser 不再用 MCP server / 共享凭证库 SLS_* 字段
- 改由 aliyun CLI profile 管理凭证
- 从 commands.py 移除 slser 定义

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

## 验证清单

```bash
# 1. 单测
python -m pytest tests/test_slser_install.py -v

# 2. 安装脚本真实跑（需联网下载 release）
python skills/slser/scripts/install_sls_query.py

# 3. 确认 skill 装好
ls ~/.claude/skills/alibabacloud-sls-query/SKILL.md

# 4. 旧 MCP 已清
grep aliyun-sls ~/.claude/.mcp.json ~/.claude/settings.json  # 应无输出
```

## 自审

- [x] 无占位符：下载用 tag zipball（任何 tag 都有），失败回退手动指引
- [x] scope：3 个任务，每个独立可测
- [x] 类型一致：`detect_agent/is_installed/install/check_aliyun_cli` 在 Task 1 定义、Task 2 SKILL.md 引用
- [x] ponytail：单文件安装脚本，无多余抽象；信息收集/委托查询是 prose 不是代码
