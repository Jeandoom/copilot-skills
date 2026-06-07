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
