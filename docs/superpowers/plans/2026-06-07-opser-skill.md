# Opser Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create the `opser` skill — a Python CLI tool that queries the Ops platform API to retrieve git repository and branch info for projects across environments.

**Architecture:** Single-file CLI (`opser.py`) with an `OpsClient` class wrapping the Ops REST API, an `argparse`-based CLI exposing subcommands, and a `SKILL.md` that teaches Claude how to use the CLI. Follows the exact pattern established by the `jihulab` skill.

**Tech Stack:** Python 3.8+, `requests`, `argparse`, `json`

---

## File Structure

```
skills/opser/
├── SKILL.md          # Skill definition (trigger, flow, output format)
├── opser.py          # CLI tool: OpsClient + argparse subcommands
├── setup.py          # Interactive config collector (username/password)
└── config.json       # { "username": "...", "password": "..." } (gitignored, not committed)
```

The install script (`scripts/install.py`) already skips `config.json` via `SKIP_FILES`. The `.gitignore` already covers `skills/**/config.json`.

---

### Task 1: Create opser.py — OpsClient class with login and auth

**Files:**
- Create: `skills/opser/opser.py`

- [ ] **Step 1: Create the file with OpsClient class and login method**

```python
#!/usr/bin/env python3
"""Ops 平台 CLI 工具 — 查询项目部署信息、git 仓库地址和分支。"""

import argparse
import json
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("ERROR: 'requests' library not installed. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

BASE_URL = "https://ops.maycur.com/api"
SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
TIMEOUT = 30


# ── Config helpers ──────────────────────────────────────────────────

def load_config():
    """Load config.json, return dict with username/password."""
    if not CONFIG_FILE.exists():
        return None
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def require_config():
    """Load config or exit with setup instructions."""
    cfg = load_config()
    if not cfg or not cfg.get("username") or not cfg.get("password"):
        print(
            "ERROR: Ops credentials not configured.\n"
            f"Run: python {SCRIPT_DIR / 'setup.py'}",
            file=sys.stderr,
        )
        sys.exit(1)
    return cfg


# ── OpsClient ───────────────────────────────────────────────────────

class OpsClient:
    """Ops 平台 API 客户端。"""

    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.token = None

    @classmethod
    def from_config(cls):
        """Create client from config.json."""
        cfg = require_config()
        return cls(cfg["username"], cfg["password"])

    def _ensure_auth(self):
        """Ensure we have a valid token, login if needed."""
        if not self.token:
            self.login()

    def login(self):
        """POST /api/token/ — login and cache JWT token."""
        resp = self.session.post(
            f"{BASE_URL}/token/",
            json={"username": self.username, "password": self.password},
            headers={
                "accept": "application/json, text/plain, */*",
                "content-type": "application/json",
            },
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        self.token = data.get("token") or data.get("access")
        if not self.token:
            print(f"ERROR: Login succeeded but no token in response: {data}", file=sys.stderr)
            sys.exit(1)
        self.session.headers["Authorization"] = f"Bearer {self.token}"

    def _get(self, path, params=None):
        """Authenticated GET request."""
        self._ensure_auth()
        resp = self.session.get(
            f"{BASE_URL}{path}",
            params=params,
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('skills/opser/opser.py').read()); print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add skills/opser/opser.py
git commit -m "feat(opser): add OpsClient with login and auth helpers"
```

---

### Task 2: Add API methods and CLI subcommands to opser.py

**Files:**
- Modify: `skills/opser/opser.py`

- [ ] **Step 1: Add API methods to OpsClient**

Append these methods to the `OpsClient` class (after `_get`):

```python
    def get_products(self, limit=1000):
        """GET /api/product/ — list all products."""
        return self._get("/product/", params={"limit": limit})

    def get_product(self, product_id):
        """GET /api/product/{id}/ — product detail."""
        return self._get(f"/product/{product_id}/")

    def get_projects(self, limit=1000):
        """GET /api/project/ — list all projects."""
        return self._get("/project/", params={"limit": limit})

    def get_clusters(self, limit=1000):
        """GET /api/cluster/ — list all clusters/environments."""
        return self._get("/cluster/", params={"limit": limit})

    def get_deployments(self, project, cluster="", offset=0, limit=10):
        """GET /api/deployment/request/ — deployment history for a project."""
        params = {
            "biz_type": "PROJECT_DEPLOYMENT",
            "project": str(project),
            "offset": str(offset),
            "limit": str(limit),
            "cluster": str(cluster),
        }
        return self._get("/deployment/request/", params=params)
```

- [ ] **Step 2: Add CLI subcommand functions**

Append after the `OpsClient` class:

```python
# ── Helpers ─────────────────────────────────────────────────────────

def handle_error(exc):
    """Print friendly error message and exit."""
    if isinstance(exc, requests.exceptions.ConnectionError):
        print(f"ERROR: Cannot connect to Ops platform ({BASE_URL}). Check network.", file=sys.stderr)
    elif isinstance(exc, requests.exceptions.HTTPError):
        status = exc.response.status_code
        if status == 401:
            print("ERROR: Authentication failed. Check your credentials in config.json.", file=sys.stderr)
        elif status == 403:
            print("ERROR: Permission denied. Check your Ops account permissions.", file=sys.stderr)
        else:
            print(f"ERROR: API returned HTTP {status}: {exc.response.text[:200]}", file=sys.stderr)
    else:
        print(f"ERROR: {exc}", file=sys.stderr)
    sys.exit(1)


def find_by_name(items, name, field="name"):
    """Find items matching name (case-insensitive substring match).
    Returns list of matching items."""
    name_lower = name.lower()
    return [item for item in items if name_lower in str(item.get(field, "")).lower()]


def format_as_json(data):
    """Print data as formatted JSON."""
    print(json.dumps(data, indent=2, ensure_ascii=False))


# ── Subcommands ─────────────────────────────────────────────────────

def cmd_login(args):
    """Test login and show token status."""
    client = OpsClient.from_config()
    try:
        data = client.login()
        print(f"Login successful. Token: {client.token[:20]}...")
    except Exception as e:
        handle_error(e)


def cmd_products(args):
    """List all products."""
    client = OpsClient.from_config()
    try:
        data = client.get_products(limit=args.limit)
        format_as_json(data)
    except Exception as e:
        handle_error(e)


def cmd_projects(args):
    """List all projects."""
    client = OpsClient.from_config()
    try:
        data = client.get_projects(limit=args.limit)
        format_as_json(data)
    except Exception as e:
        handle_error(e)


def cmd_clusters(args):
    """List all clusters/environments."""
    client = OpsClient.from_config()
    try:
        data = client.get_clusters(limit=args.limit)
        format_as_json(data)
    except Exception as e:
        handle_error(e)


def cmd_deployments(args):
    """Query deployment history for a project."""
    client = OpsClient.from_config()
    try:
        data = client.get_deployments(
            project=args.project,
            cluster=args.cluster or "",
            limit=args.limit,
        )
        format_as_json(data)
    except Exception as e:
        handle_error(e)


def cmd_git_info(args):
    """Core command: find git repo and branch for a project in an environment."""
    client = OpsClient.from_config()
    try:
        # Step 1: Find project by name
        projects_data = client.get_projects()
        # Handle both paginated {results: [...]} and plain list [...]
        if isinstance(projects_data, dict):
            projects = projects_data.get("results", projects_data.get("data", []))
        else:
            projects = projects_data

        matches = find_by_name(projects, args.project)
        if not matches:
            print(f"ERROR: Project '{args.project}' not found. Available projects:", file=sys.stderr)
            for p in projects[:20]:
                print(f"  - {p.get('name', '?')} (id={p.get('id', '?')})", file=sys.stderr)
            sys.exit(1)
        if len(matches) > 1:
            print(f"Multiple projects match '{args.project}':", file=sys.stderr)
            for m in matches:
                print(f"  - {m.get('name', '?')} (id={m.get('id', '?')})", file=sys.stderr)
            print("Please provide a more specific name.", file=sys.stderr)
            sys.exit(1)

        project = matches[0]
        project_id = project.get("id")

        # Step 2: Find cluster by name
        clusters_data = client.get_clusters()
        if isinstance(clusters_data, dict):
            clusters = clusters_data.get("results", clusters_data.get("data", []))
        else:
            clusters = clusters_data

        cluster_matches = find_by_name(clusters, args.env)
        if not cluster_matches:
            print(f"ERROR: Environment '{args.env}' not found. Available clusters:", file=sys.stderr)
            for c in clusters[:20]:
                print(f"  - {c.get('name', '?')} (id={c.get('id', '?')})", file=sys.stderr)
            sys.exit(1)

        cluster = cluster_matches[0]
        cluster_id = cluster.get("id")

        # Step 3: Get latest deployment
        deployments_data = client.get_deployments(
            project=project_id,
            cluster=cluster_id,
            limit=1,
        )
        if isinstance(deployments_data, dict):
            deployments = deployments_data.get("results", deployments_data.get("data", []))
        else:
            deployments = deployments_data

        if not deployments:
            print(f"No deployment records found for project '{project.get('name')}' in environment '{cluster.get('name')}'.")
            return

        deploy = deployments[0]

        # Step 4: Extract git info and format output
        # Field names depend on actual API response — use defensive extraction
        git_repo = (
            deploy.get("git_repo")
            or deploy.get("repo_url")
            or deploy.get("git_url")
            or deploy.get("repository")
            or "N/A"
        )
        branch = (
            deploy.get("branch")
            or deploy.get("git_branch")
            or deploy.get("ref")
            or "N/A"
        )
        deploy_time = (
            deploy.get("created_at")
            or deploy.get("deploy_time")
            or deploy.get("updated_at")
            or "N/A"
        )
        status = (
            deploy.get("status")
            or deploy.get("state")
            or "N/A"
        )

        # Print Markdown table
        print(f"## 项目 {project.get('name', '?')} 在 {cluster.get('name', '?')} 环境的部署信息\n")
        print("| 字段 | 值 |")
        print("|------|------|")
        print(f"| 项目 | {project.get('name', '?')} |")
        print(f"| 环境 | {cluster.get('name', '?')} |")
        print(f"| Git 仓库 | {git_repo} |")
        print(f"| 部署分支 | {branch} |")
        print(f"| 最近部署时间 | {deploy_time} |")
        print(f"| 部署状态 | {status} |")

    except Exception as e:
        handle_error(e)
```

- [ ] **Step 3: Add argparse CLI entry point**

Append the `main()` function and `__main__` block:

```python
# ── CLI ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="opser",
        description="Ops 平台 CLI — 查询项目部署信息、git 仓库和分支",
    )
    sub = parser.add_subparsers(dest="command")

    # login
    sub.add_parser("login", help="测试登录")

    # products
    p_products = sub.add_parser("products", help="列出所有产品")
    p_products.add_argument("--limit", type=int, default=1000, help="返回数量")

    # projects
    p_projects = sub.add_parser("projects", help="列出所有项目")
    p_projects.add_argument("--limit", type=int, default=1000, help="返回数量")

    # clusters
    p_clusters = sub.add_parser("clusters", help="列出所有集群/环境")
    p_clusters.add_argument("--limit", type=int, default=1000, help="返回数量")

    # deployments
    p_deploy = sub.add_parser("deployments", help="查询项目部署历史")
    p_deploy.add_argument("--project", required=True, help="项目 ID")
    p_deploy.add_argument("--cluster", default="", help="集群 ID（可选）")
    p_deploy.add_argument("--limit", type=int, default=10, help="返回数量")

    # git-info
    p_git = sub.add_parser("git-info", help="查询项目在指定环境的 git 仓库和分支")
    p_git.add_argument("--project", required=True, help="项目名称（模糊匹配）")
    p_git.add_argument("--env", required=True, help="环境名称（如 prod、uat）")

    args = parser.parse_args()

    commands = {
        "login": cmd_login,
        "products": cmd_products,
        "projects": cmd_projects,
        "clusters": cmd_clusters,
        "deployments": cmd_deployments,
        "git-info": cmd_git_info,
    }

    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Verify syntax and run help**

Run: `python skills/opser/opser.py --help`
Expected: Shows usage with subcommands (login, products, projects, clusters, deployments, git-info)

Run: `python skills/opser/opser.py git-info --help`
Expected: Shows `--project` and `--env` required arguments

- [ ] **Step 5: Commit**

```bash
git add skills/opser/opser.py
git commit -m "feat(opser): add API methods, CLI subcommands, and git-info"
```

---

### Task 3: Create setup.py — interactive config collector

**Files:**
- Create: `skills/opser/setup.py`

- [ ] **Step 1: Create setup.py**

```python
#!/usr/bin/env python3
"""Ops 配置工具 — 交互式收集 Ops 平台用户名密码并保存到 config.json。

用法:
    python skills/opser/setup.py
"""

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    defaults = {"username": "", "password": ""}
    if CONFIG_FILE.exists():
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        defaults.update(saved)
    return defaults


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  ✅ 配置已保存到 {CONFIG_FILE}")


def mask(value: str) -> str:
    """掩码显示，仅显示前 2 位。"""
    if not value:
        return ""
    if len(value) <= 2:
        return "****"
    return value[:2] + "****"


def prompt(label: str, default: str = "", is_secret: bool = False) -> str:
    """交互式输入，支持默认值和掩码显示。"""
    display = mask(default) if is_secret and default else default
    text = f"  {label}"
    if display:
        text += f" [{display}]"
    text += ": "
    value = input(text).strip()
    return value if value else default


def main() -> None:
    print("=" * 50)
    print("  Ops 平台配置工具")
    print("=" * 50)
    print()
    print("📝 请输入 Ops 平台凭据（留空使用已有值）：")
    print()

    cfg = load_config()
    cfg["username"] = prompt("用户名（工号）", default=cfg["username"])
    cfg["password"] = prompt("密码", default=cfg["password"], is_secret=True)

    if not cfg["username"] or not cfg["password"]:
        print("\n❌ 用户名和密码为必填项，请重新运行。")
        sys.exit(1)

    save_config(cfg)

    # 验证登录
    print()
    print("🔍 验证登录...")
    try:
        import requests
        resp = requests.post(
            "https://ops.maycur.com/api/token/",
            json={"username": cfg["username"], "password": cfg["password"]},
            headers={"content-type": "application/json"},
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ 登录验证成功！")
        else:
            print(f"  ⚠️  登录返回 HTTP {resp.status_code}，请检查凭据。")
    except Exception as e:
        print(f"  ⚠️  网络错误，无法验证: {e}")

    print()
    print("=" * 50)
    print("  使用方式：")
    print("  在对话中提到 ops、部署信息、git 分支等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Verify syntax**

Run: `python -c "import ast; ast.parse(open('skills/opser/setup.py').read()); print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add skills/opser/setup.py
git commit -m "feat(opser): add interactive setup.py for credential collection"
```

---

### Task 4: Create SKILL.md — skill definition

**Files:**
- Create: `skills/opser/SKILL.md`

- [ ] **Step 1: Create SKILL.md**

```markdown
---
name: opser
description: 查询 Ops 平台项目部署信息、git 仓库地址和分支。ops, 部署, git分支, 环境, deployment, cluster, 项目部署, 什么分支, 哪个分支, 发布
---

# Ops 平台查询 Skill

通过 Ops 平台 API 查询项目在各环境的部署信息，包括 git 仓库地址和部署分支。

## 前置条件

- Python 3.8+ 已安装
- `requests` 库已安装（`pip install requests`）
- 已配置 Ops 凭据

### 首次配置

如果用户提到 ops 相关查询但尚未配置凭据，引导运行：

```bash
python <skill-dir>/setup.py
```

交互式输入用户名（工号）和密码，自动保存到 config.json 并验证登录。

## 工具位置

```
<skill-dir>/opser.py
```

## 查询项目 Git 信息（核心功能）

当用户问"xxx 项目在 xxx 环境部署的是什么分支"、"prod 环境的 git 地址是什么"时：

```bash
python <skill-dir>/opser.py git-info --project <项目名> --env <环境名>
```

**参数说明**：
- `--project` — 项目名称（支持模糊匹配，如 AIR）
- `--env` — 环境名称（支持模糊匹配，如 prod、uat）

**执行流程**：
- [ ] 确认用户提供了项目名称和环境名称
  - 如果缺少项目名：运行 `python <skill-dir>/opser.py projects` 列出项目供选择
  - 如果缺少环境名：运行 `python <skill-dir>/opser.py clusters` 列出环境供选择
- [ ] 运行 `python <skill-dir>/opser.py git-info --project <name> --env <env>`
- [ ] 将返回的 Markdown 表格直接呈现给用户

**示例**：
- "AIR 项目在 prod 部署的是哪个分支？" → `python <skill-dir>/opser.py git-info --project AIR --env prod`
- "uat 环境的 api-service 用的什么分支" → `python <skill-dir>/opser.py git-info --project api-service --env uat`

## 浏览项目列表

当用户问"有哪些项目"、"列出所有项目"时：

```bash
python <skill-dir>/opser.py projects [--limit N]
```

## 浏览环境/集群列表

当用户问"有哪些环境"、"列出集群"时：

```bash
python <skill-dir>/opser.py clusters [--limit N]
```

## 查询部署历史

当用户问"xxx 项目最近的部署记录"、"部署历史"时：

```bash
python <skill-dir>/opser.py deployments --project <项目ID> [--cluster <集群ID>] [--limit N]
```

**注意**：此命令需要项目 ID（数字），不是项目名称。如果用户只有名称，先通过 `projects` 命令查找 ID。

## 浏览产品列表

当用户问"有哪些产品"时：

```bash
python <skill-dir>/opser.py products [--limit N]
```

## 注意事项

- 所有命令在项目根目录下执行
- 首次使用前必须先运行 setup.py 配置凭据
- `git-info` 命令返回 Markdown 表格，其他命令返回 JSON（由 Claude 解析后呈现给用户）
- 项目名和环境名均支持模糊匹配（不区分大小写）
- 如果匹配到多个结果，会列出供用户进一步确认
```

- [ ] **Step 2: Commit**

```bash
git add skills/opser/SKILL.md
git commit -m "feat(opser): add SKILL.md with trigger conditions and execution flows"
```

---

### Task 5: Add README entry and verify install

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add opser to the README skill list**

Find the skill list section in README.md and add an entry for opser:

```markdown
| opser | 查询 Ops 平台项目部署信息、git 仓库地址和分支 | `ops`, `部署`, `git分支`, `环境` |
```

- [ ] **Step 2: Verify install script recognizes the new skill**

Run: `python scripts/install.py --list`
Expected: `opser` appears in the list

- [ ] **Step 3: Run opser CLI help as smoke test**

Run: `python skills/opser/opser.py --help`
Expected: Shows all 6 subcommands

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: add opser to README skill list"
```

---

### Task 6: Manual integration test (requires real credentials)

This task requires actual Ops platform credentials. It should be run by the user to verify the full flow.

- [ ] **Step 1: Run setup.py and enter real credentials**

Run: `python skills/opser/setup.py`
Expected: Prompts for username/password, saves config, verifies login

- [ ] **Step 2: Test projects listing**

Run: `python skills/opser/opser.py projects`
Expected: JSON array of projects

- [ ] **Step 3: Test git-info with a real project and environment**

Run: `python skills/opser/opser.py git-info --project AIR --env prod`
Expected: Markdown table with git repo URL, branch, deploy time, status

- [ ] **Step 4: Verify output field mapping**

If `git-info` output shows "N/A" for git repo or branch, check the actual API response structure:

Run: `python skills/opser/opser.py deployments --project <id> --limit 1`

Look at the JSON response field names for git repo and branch, then update the defensive field extraction in `cmd_git_info` to match the actual API response keys.
