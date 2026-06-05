# SLS Explorer Skill 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建 sls-explorer skill，通过 MCP Server 连接阿里云 SLS 日志服务，支持关键字搜索、错误趋势分析、日志上下文追踪、自然语言查询四大场景。

**Architecture:** 独立 skill，底层使用 `@dong_tech/aliyun-sls-mcp` MCP Server（npm 包，4 个工具），SKILL.md 作为流程编排层指导 Claude 组合使用 MCP 工具。setup.py 脚本负责交互式收集配置并自动注入 settings.json。

**Tech Stack:** SKILL.md (Markdown)、setup.py (Python 3.8+)、config.json (JSON 模板)

---

## File Structure

| 操作 | 文件 | 职责 |
|------|------|------|
| Create | `skills/sls-explorer/config.json` | 配置模板（AK/SK/endpoint/project/logstore），gitignore 忽略 |
| Create | `skills/sls-explorer/setup.py` | 交互式安装脚本，收集配置并写入 settings.json |
| Create | `skills/sls-explorer/SKILL.md` | Skill 主文件，四大场景的流程指引 |
| Modify | `README.md` | 添加 sls-explorer 到目录结构和 skill 列表 |

---

### Task 1: 创建 config.json 模板

**Files:**
- Create: `skills/sls-explorer/config.json`

- [ ] **Step 1: 创建配置模板文件**

```json
{
  "sls_endpoint": "cn-hangzhou.log.aliyuncs.com",
  "access_key_id": "",
  "access_key_secret": "",
  "project": "",
  "logstore": ""
}
```

- [ ] **Step 2: 验证 .gitignore 覆盖**

运行: `cd d:/git/copilot-skills && git check-ignore skills/sls-explorer/config.json`
Expected: `skills/sls-explorer/config.json`（被忽略）

- [ ] **Step 3: Commit**

```bash
git add skills/sls-explorer/config.json
git commit -m "feat(sls-explorer): add config.json template"
```

---

### Task 2: 创建 setup.py 安装脚本

**Files:**
- Create: `skills/sls-explorer/setup.py`

- [ ] **Step 1: 创建 setup.py**

```python
#!/usr/bin/env python3
"""SLS Explorer 配置工具 — 交互式收集阿里云 SLS 配置并注入 Claude Code settings.json。

用法:
    python skills/sls-explorer/setup.py
"""

import json
import os
import platform
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")

# settings.json 路径
if platform.system() == "Windows":
    HOME = os.environ.get("USERPROFILE", os.path.expanduser("~"))
else:
    HOME = os.path.expanduser("~")

USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
PROJECT_SETTINGS = os.path.join(os.getcwd(), ".claude", "settings.json")

MCP_SERVER_NAME = "aliyun-sls"


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    defaults = {
        "sls_endpoint": "cn-hangzhou.log.aliyuncs.com",
        "access_key_id": "",
        "access_key_secret": "",
        "project": "",
        "logstore": "",
    }
    if os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        defaults.update(saved)
    return defaults


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"  ✅ 配置已保存到 {CONFIG_FILE}")


def mask_secret(value: str) -> str:
    """掩码显示 Secret，仅显示前 4 位。"""
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return value[:4] + "****"


def prompt_input(label: str, default: str = "", is_secret: bool = False) -> str:
    """交互式输入，支持默认值和掩码显示。"""
    display_default = mask_secret(default) if is_secret and default else default
    prompt_text = f"  {label}"
    if display_default:
        prompt_text += f" [{display_default}]"
    prompt_text += ": "

    value = input(prompt_text).strip()
    if not value and default:
        return default
    return value


def load_settings(path: str) -> dict:
    """加载 settings.json，不存在则返回空 dict。"""
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_settings(path: str, data: dict) -> None:
    """保存 settings.json，自动创建目录。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def build_mcp_config(cfg: dict) -> dict:
    """构建 MCP Server 配置片段。"""
    return {
        "command": "npx",
        "args": ["-y", "@dong_tech/aliyun-sls-mcp"],
        "env": {
            "SLS_ENDPOINT": cfg["sls_endpoint"],
            "SLS_ACCESS_KEY_ID": cfg["access_key_id"],
            "SLS_ACCESS_KEY_SECRET": cfg["access_key_secret"],
            "SLS_PROJECT": cfg["project"],
            "SLS_LOGSTORE": cfg.get("logstore", ""),
        },
    }


def inject_mcp_config(settings_path: str, cfg: dict) -> None:
    """将 MCP Server 配置注入 settings.json。"""
    settings = load_settings(settings_path)
    if "mcpServers" not in settings:
        settings["mcpServers"] = {}

    settings["mcpServers"][MCP_SERVER_NAME] = build_mcp_config(cfg)
    save_settings(settings_path, settings)
    print(f"  ✅ MCP 配置已写入 {settings_path}")


def main() -> None:
    print("=" * 50)
    print("  SLS Explorer — 阿里云日志服务配置工具")
    print("=" * 50)
    print()

    # Step 1: 收集配置
    cfg = load_config()

    print("📝 请输入阿里云 SLS 配置（留空使用默认值/已有值）：")
    print()

    cfg["sls_endpoint"] = prompt_input(
        "SLS Endpoint", default=cfg["sls_endpoint"]
    )
    cfg["access_key_id"] = prompt_input(
        "Access Key ID", default=cfg["access_key_id"]
    )
    cfg["access_key_secret"] = prompt_input(
        "Access Key Secret", default=cfg["access_key_secret"], is_secret=True
    )
    cfg["project"] = prompt_input(
        "SLS Project", default=cfg["project"]
    )
    cfg["logstore"] = prompt_input(
        "SLS Logstore（可选，留空运行时选择）", default=cfg["logstore"]
    )

    # 校验必填项
    if not cfg["access_key_id"] or not cfg["access_key_secret"]:
        print("\n❌ Access Key ID 和 Secret 为必填项，请重新运行。")
        sys.exit(1)
    if not cfg["project"]:
        print("\n❌ SLS Project 为必填项，请重新运行。")
        sys.exit(1)

    # Step 2: 保存配置
    print()
    save_config(cfg)

    # Step 3: 选择安装级别
    print()
    print("📁 选择安装级别：")
    print(f"  1) 用户级（推荐）— {USER_SETTINGS}")
    print(f"  2) 项目级 — {PROJECT_SETTINGS}")
    print()

    choice = input("  请选择 [1/2，默认 1]: ").strip()
    settings_path = PROJECT_SETTINGS if choice == "2" else USER_SETTINGS

    # Step 4: 注入 MCP 配置
    print()
    inject_mcp_config(settings_path, cfg)

    # Step 5: 完成
    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  使用方式：")
    print("  1. 重启 Claude Code（使 MCP Server 生效）")
    print("  2. 在对话中使用触发词：查日志、看日志、SLS、线上报错")
    print()
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证脚本语法**

运行: `cd d:/git/copilot-skills && python -c "import py_compile; py_compile.compile('skills/sls-explorer/setup.py', doraise=True)"`
Expected: 无输出（编译通过）

- [ ] **Step 3: 验证脚本可执行（dry run 测试 import）**

运行: `cd d:/git/copilot-skills && python -c "import importlib.util; spec = importlib.util.spec_from_file_location('setup', 'skills/sls-explorer/setup.py'); mod = importlib.util.module_from_spec(spec); print('setup.py imports OK')"`
Expected: `setup.py imports OK`

- [ ] **Step 4: Commit**

```bash
git add skills/sls-explorer/setup.py
git commit -m "feat(sls-explorer): add setup.py install script

交互式收集 AK/SK/endpoint/project/logstore 配置，
自动注入到 Claude Code settings.json 中的 MCP Server 配置。

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: 创建 SKILL.md 主文件

**Files:**
- Create: `skills/sls-explorer/SKILL.md`

- [ ] **Step 1: 创建 SKILL.md**

```markdown
---
name: sls-explorer
description: 阿里云 SLS 日志查询与分析。通过自然语言查询线上日志、分析错误趋势、追踪日志上下文，用于定位生产环境 Bug。触发词：查日志、看日志、SLS、日志分析、错误趋势、线上报错。
---

# SLS Explorer — 阿里云日志查询与分析

通过 MCP Server 连接阿里云 SLS 日志服务，支持关键字搜索、错误趋势分析、日志上下文追踪、自然语言查询，帮助快速定位生产环境 Bug。

## 触发条件

- 用户提到"查日志"、"看日志"、"线上报错"、"查 SLS"、"日志分析"、"错误趋势"
- 用户提供了错误信息并要求查线上日志
- 用户描述了线上异常行为，需要从日志角度排查
- 用户要求查看某个时间段的服务状态或错误分布

## 前置条件

使用本 skill 需要：

1. 已运行 `python skills/sls-explorer/setup.py` 完成 MCP Server 配置
2. 已重启 Claude Code 使 MCP Server 生效
3. MCP 工具可用：`list_logstores`、`query_logs`、`analyze_errors`、`search_keyword`

**如果 MCP 工具不可用**，提示用户：

```
⚠️ SLS MCP Server 未检测到。请先运行配置脚本：
  python skills/sls-explorer/setup.py
然后重启 Claude Code。
```

## 输入

- **必须**: 查询意图（至少包含以下之一）：
  - 关键字或错误信息
  - 时间范围描述
  - 自然语言查询需求
- **可选**: Logstore 名称、时间范围、过滤条件

## 可用 MCP 工具

| 工具 | 用途 | 关键参数 |
|------|------|---------|
| `list_logstores` | 列出 Project 下所有日志库 | 无 |
| `query_logs` | 执行 SLS 查询（支持 SQL 聚合） | `query`, `time_range` |
| `analyze_errors` | 分析错误日志分布 | `time_range` |
| `search_keyword` | 按关键字搜索日志（支持分页） | `keyword`, `time_range` |

## 执行流程

收到查询请求后，先判断场景类型，再执行对应流程。

### 首次使用检查

- [ ] 检测 MCP 工具是否可用（尝试调用 `list_logstores`）
- [ ] 如果不可用 → 提示用户运行 setup.py
- [ ] 如果可用 → 展示可用的日志库列表，确认目标 Logstore

### 场景判断

根据用户输入判断场景：

| 用户输入特征 | 场景 |
|-------------|------|
| 包含具体关键字、错误信息、ID | 场景 1：关键字搜索 |
| "趋势"、"分布"、"统计"、"错误率" | 场景 2：错误趋势分析 |
| "前后"、"上下文"、"之前"、"之后"、"追踪" | 场景 3：日志上下文追踪 |
| 自然语言描述，无明显关键字 | 场景 4：自然语言查询 |

如果无法判断，**主动询问用户**想查什么。

---

### 场景 1：关键字搜索日志

**适用**: 用户给出具体关键字或错误信息

- [ ] 确定时间范围（默认最近 1 小时，用户可指定）
- [ ] 构建搜索关键字：
  - 如果用户给出了明确的搜索词 → 直接使用
  - 如果是错误描述 → 提取关键错误信息 + AND ERROR
  - 如果是请求 ID / 用户 ID → 直接搜索
- [ ] 调用 `search_keyword(keyword=搜索关键字, time_range=时间范围)`
- [ ] 呈现搜索结果：
  - 匹配总数
  - Top 20 日志摘要（时间 + 级别 + 关键字段 + 来源 IP）
  - 时间分布概况
- [ ] 如果无结果 → 建议扩大时间范围或调整关键字
- [ ] 询问用户是否需要查看某条日志的上下文 → 进入场景 3

---

### 场景 2：错误趋势分析

**适用**: 用户要求查看错误趋势、错误分布

- [ ] 确定时间范围（默认最近 24 小时）
- [ ] 调用 `analyze_errors(time_range=时间范围)` 获取错误分布
- [ ] 调用 `query_logs(query="* | SELECT date_trunc('hour', __time__) as t, count(*) as cnt, error_type GROUP BY t, error_type ORDER BY t", time_range=时间范围)` 获取时间维度聚合
- [ ] 呈现分析结果：
  - **趋势表格**: 按小时统计的错误数量变化
  - **错误 Top N**: 出现次数最多的错误类型及占比
  - **异常峰值**: 标注错误数突增的时间段
  - **涉及机器**: 错误分布的来源 IP
- [ ] 询问用户选择某个错误类型深入 → 进入场景 1（用该错误类型作为关键字）

---

### 场景 3：日志上下文追踪

**适用**: 用户要求查看某条日志前后发生了什么

- [ ] 提取目标日志的标识信息：
  - `__source__`（来源机器 IP）
  - `__time__`（日志时间戳）
  - 其他唯一标识（如 request_id、trace_id）
- [ ] 确定上下文范围（默认 ±5 分钟，用户可调整）
- [ ] 构建上下文查询：
  - 按同一 `__source__` + 时间范围过滤
  - 如果有 request_id/trace_id → 优先按 ID 追踪跨机器调用链
- [ ] 调用 `query_logs(query=上下文查询条件, time_range=上下文时间范围)`
- [ ] 呈现上下文日志流：
  - 按时间顺序排列所有日志
  - 高亮标记目标日志行
  - 标注 INFO/WARN/ERROR 级别
- [ ] 询问用户是否需要：
  - 扩大时间范围继续追踪
  - 切换到其他 `__source__` 追踪
  - 基于日志内容进入 bug-fixer/localizer 定位代码

---

### 场景 4：自然语言查询

**适用**: 用户用自然语言描述查询需求，无明确关键字

- [ ] 解析自然语言意图，提取：
  - **时间范围**: "最近半小时" → 30m、"今天" → today、"昨天下午" → yesterday 12:00-18:00
  - **过滤条件**: "支付接口" → api: /payment/*、"响应超时" → response_time > threshold
  - **关注字段**: 接口名、响应时间、错误码、用户 ID 等
  - **聚合需求**: "统计"、"趋势"、"Top" → 需要 SQL 聚合
- [ ] 将意图转为 SLS 查询语句：
  - 简单查询: `keyword1 AND keyword2 AND level: ERROR`
  - 聚合查询: `* | SELECT field, count(*) GROUP BY field ORDER BY count(*) DESC`
  - 时间范围过滤: `__time__ > to_unixtime(current_timestamp - interval '30' minute)`
- [ ] 向用户展示转换后的查询语句，确认后执行
- [ ] 调用 `query_logs(query=SLS查询语句, time_range=时间范围)`
- [ ] 呈现结果，解释查询条件和匹配情况
- [ ] 用户追问时 → 修正查询条件或切换到其他场景

---

## 输出格式

所有场景使用统一输出格式：

```markdown
## 📋 SLS 日志查询结果

**查询时间**: YYYY-MM-DD HH:MM:SS
**时间范围**: YYYY-MM-DD HH:MM:SS ~ YYYY-MM-DD HH:MM:SS（描述）
**日志库**: project / logstore
**查询条件**: `SLS 查询语句`

### 查询摘要
- 匹配日志数: N 条
- 涉及机器: N 台（IP 列表）
- 时间分布: 集中在 XX:XX-XX:XX（峰值）

### 关键发现
1. **发现类型**: 具体内容（次数）
   - 详情...
2. ...

### Top N 日志
| 时间 | 级别 | 关键信息 | 来源 |
|------|------|---------|------|

### 下一步建议
- [ ] 操作建议 1
- [ ] 操作建议 2
```

## 通用交互规则

1. **首次使用**: 先调 `list_logstores` 展示可用日志库，让用户确认目标
2. **时间范围**: 默认最近 1 小时，每次查询前确认或提示
3. **结果分页**: 大量结果展示 Top 20，提示用户可翻页查看更多
4. **错误兜底**: MCP 工具调用失败时：
   - 检查是否已运行 setup.py
   - 提示检查网络连通性（SLS Endpoint 是否可达）
   - 建议验证 AK/SK 是否有效
   - 提供重新运行 setup.py 的命令

## 与其他 Skill 的协作

- **bug-fixer/localizer**: 查到错误日志后，可将错误堆栈/异常信息传递给 localizer 定位代码行
- 建议用户串联使用："先用 sls-explorer 查日志 → 再用 bug-fixer 定位代码"

## 依赖

- MCP Server: `@dong_tech/aliyun-sls-mcp`（通过 setup.py 自动配置）
- 工具: `list_logstores`、`query_logs`、`analyze_errors`、`search_keyword`
- 无前置 skill 依赖（可独立使用）
```

- [ ] **Step 2: 验证 SKILL.md frontmatter 格式**

运行: `cd d:/git/copilot-skills && python -c "
import yaml
with open('skills/sls-explorer/SKILL.md', 'r', encoding='utf-8') as f:
    content = f.read()
# Extract frontmatter
parts = content.split('---', 2)
if len(parts) >= 3:
    fm = yaml.safe_load(parts[1])
    print(f'name: {fm[\"name\"]}')
    print(f'description: {fm[\"description\"][:50]}...')
    print('Frontmatter OK')
else:
    print('ERROR: No frontmatter found')
"`
Expected:
```
name: sls-explorer
description: 阿里云 SLS 日志查询与分析。通过自然语言查询线上日志、...
Frontmatter OK
```

- [ ] **Step 3: 验证 install.py 能识别新 skill**

运行: `cd d:/git/copilot-skills && python scripts/install.py --list`
Expected: 输出列表中包含 `sls-explorer`

- [ ] **Step 4: Commit**

```bash
git add skills/sls-explorer/SKILL.md
git commit -m "feat(sls-explorer): add SKILL.md with 4 log query scenarios

支持四大场景：
- 关键字搜索日志
- 错误趋势分析
- 日志上下文追踪
- 自然语言查询

基于 @dong_tech/aliyun-sls-mcp MCP Server 的 4 个工具。

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: 更新 README.md

**Files:**
- Modify: `README.md`

- [ ] **Step 1: 更新目录结构（在 skills/ 下添加 sls-explorer）**

在 README.md 的目录结构中，`bug-fixer` 的 `└── fixer/` 行后面添加：

```
│   └── sls-explorer/     # 阿里云 SLS 日志查询与分析 skill
```

- [ ] **Step 2: 在 skill 列表和触发词表格中添加 sls-explorer**

在触发词表格中添加一行：

```
| **sls-explorer** | "查日志"、"看日志"、"SLS"、"线上报错"、"日志分析" |
```

在当前 Skills 表格中添加一行：

```
| [sls-explorer](skills/sls-explorer/) | 阿里云 SLS 日志查询与分析（关键字搜索/错误趋势/上下文追踪/自然语言查询） | 已就绪 |
```

- [ ] **Step 3: 验证 README 格式**

运行: `cd d:/git/copilot-skills && python -c "
with open('README.md', 'r', encoding='utf-8') as f:
    content = f.read()
assert 'sls-explorer' in content, 'sls-explorer not found in README'
assert '查日志' in content, 'trigger words not found'
print('README OK: sls-explorer references found')
"`
Expected: `README OK: sls-explorer references found`

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: add sls-explorer to README skill list

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review

### Spec Coverage

| Spec 要求 | Task |
|----------|------|
| config.json 模板 | Task 1 |
| setup.py 安装脚本（8 步交互流程） | Task 2 |
| AK/SK 安全处理（掩码 + gitignore） | Task 1 + Task 2 |
| MCP 配置注入 settings.json | Task 2 |
| SKILL.md 四大场景流程 | Task 3 |
| 标准输出格式 | Task 3 |
| 与 bug-fixer 协作声明 | Task 3 |
| README 更新 | Task 4 |

### Placeholder Scan

无 TBD、TODO、"implement later" 等占位符。所有步骤包含完整代码。

### Type Consistency

- config.json 字段名（`sls_endpoint`, `access_key_id`, `access_key_secret`, `project`, `logstore`）在 setup.py 和 SKILL.md 中一致
- MCP Server 名称 `aliyun-sls` 在 setup.py 和 spec 中一致
- MCP 工具名称（`list_logstores`, `query_logs`, `analyze_errors`, `search_keyword`）在 SKILL.md 中一致
