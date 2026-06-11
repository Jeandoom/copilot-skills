# Jenkinser Skill 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 创建 jenkinser skill，通过 Jenkins REST API 完成自动部署（触发构建 + 等待结果 + 日志）。

**Architecture:** 与 opser 同构 — Python CLI 脚本 + setup.py 配置 + SKILL.md。4 个子命令：deploy、jobs、status、log。认证方式：Basic Auth + CRUMB。

**Tech Stack:** Python 3.8+, requests, argparse

---

### Task 1: 创建 setup.py

**Files:**
- Create: `D:/git/copilot-skills/skills/jenkinser/scripts/setup.py`

- [ ] **Step 1: 创建目录结构**

```bash
mkdir -p D:/git/copilot-skills/skills/jenkinser/scripts
```

- [ ] **Step 2: 创建 setup.py**

```python
#!/usr/bin/env python3
"""Jenkins 配置工具 — 交互式收集 Jenkins 凭据并保存到 config.json。

用法:
    python skills/jenkinser/scripts/setup.py
"""

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"

DEFAULTS = {
    "jenkins_url": "",
    "username": "",
    "api_token": "",
}


def load_config() -> dict:
    """加载已有配置，不存在则返回默认值。"""
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg.update(saved)
    return cfg


def save_config(cfg: dict) -> None:
    """保存配置到 config.json。"""
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  ✅ 配置已保存到 {CONFIG_FILE}")


def mask(value: str) -> str:
    """掩码显示，仅显示前 4 位。"""
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return value[:4] + "****"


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
    print("  Jenkinser — Jenkins 配置工具")
    print("=" * 50)
    print()

    cfg = load_config()

    print("📝 请输入 Jenkins 配置（留空使用已有值）：")
    print()
    cfg["jenkins_url"] = prompt("Jenkins URL", default=cfg["jenkins_url"])
    cfg["username"] = prompt("用户名", default=cfg["username"])
    cfg["api_token"] = prompt("API Token", default=cfg["api_token"], is_secret=True)

    if not cfg["jenkins_url"] or not cfg["username"] or not cfg["api_token"]:
        print("\n❌ 所有字段均为必填项，请重新运行。")
        sys.exit(1)

    # 去掉末尾斜杠
    cfg["jenkins_url"] = cfg["jenkins_url"].rstrip("/")

    save_config(cfg)

    # 验证连通性
    print()
    print("🔍 验证 Jenkins 连通性...")
    try:
        import requests
        from urllib3.exceptions import InsecureRequestWarning
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

        resp = requests.get(
            f"{cfg['jenkins_url']}/api/json",
            auth=(cfg["username"], cfg["api_token"]),
            verify=False,
            timeout=15,
        )
        if resp.status_code == 200:
            print("  ✅ Jenkins 连通性验证成功！")
        elif resp.status_code == 401:
            print("  ❌ 认证失败，请检查用户名和 API Token。")
        else:
            print(f"  ⚠️  返回 HTTP {resp.status_code}，请检查 Jenkins URL。")
    except Exception as e:
        print(f"  ⚠️  网络错误，无法验证: {e}")

    print()
    print("=" * 50)
    print("  ✅ 配置完成！")
    print()
    print("  使用方式：")
    print("  在对话中提到 部署、deploy、jenkins 等关键词即可触发")
    print("  如需修改配置，重新运行此脚本即可。")
    print("=" * 50)


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: 验证文件**

Read 文件确认内容正确。

---

### Task 2: 创建 jenkinser.py

**Files:**
- Create: `D:/git/copilot-skills/skills/jenkinser/scripts/jenkinser.py`

- [ ] **Step 1: 创建 jenkinser.py**

```python
#!/usr/bin/env python3
"""Jenkins CLI 工具 — 通过 REST API 触发部署、查询状态、查看日志。"""

import argparse
import json
import sys
import time
from pathlib import Path

try:
    import requests
    from urllib3.exceptions import InsecureRequestWarning
    requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
except ImportError:
    print("ERROR: 'requests' library not installed. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
TIMEOUT = 30
POLL_INTERVAL = 5  # seconds between build status polls


# ── Config helpers ──────────────────────────────────────────────────

def load_config():
    """Load config.json, return dict with jenkins_url/username/api_token."""
    if not CONFIG_FILE.exists():
        return None
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def require_config():
    """Load config or exit with setup instructions."""
    cfg = load_config()
    if not cfg or not cfg.get("jenkins_url") or not cfg.get("username") or not cfg.get("api_token"):
        print(
            "ERROR: Jenkins credentials not configured.\n"
            f"Run: python {SCRIPT_DIR / 'setup.py'}",
            file=sys.stderr,
        )
        sys.exit(1)
    return cfg


# ── JenkinsClient ───────────────────────────────────────────────────

class JenkinsClient:
    """Jenkins REST API 客户端。"""

    def __init__(self, url: str, username: str, api_token: str):
        self.base_url = url.rstrip("/")
        self.username = username
        self.api_token = api_token
        self.session = requests.Session()
        self.session.auth = (username, api_token)
        self.session.verify = False  # 内网 Jenkins 通常自签证书
        self.session.headers["Content-Type"] = "application/json"
        self._crumb = None
        self._crumb_field = None

    @classmethod
    def from_config(cls):
        """Create client from config.json."""
        cfg = require_config()
        return cls(cfg["jenkins_url"], cfg["username"], cfg["api_token"])

    def _get_crumb(self):
        """Get CSRF crumb from Jenkins."""
        if self._crumb:
            return
        try:
            resp = self.session.get(
                f"{self.base_url}/crumbIssuer/api/json",
                timeout=TIMEOUT,
            )
            if resp.status_code == 200:
                data = resp.json()
                self._crumb = data.get("crumb")
                self._crumb_field = data.get("crumbRequestField", "Jenkins-Crumb")
            # If 404, Jenkins may not have CSRF enabled, continue without crumb
        except Exception:
            pass  # Non-fatal, continue without crumb

    def _request(self, method, path, **kwargs):
        """Make authenticated request with optional CRUMB."""
        self._get_crumb()
        headers = kwargs.pop("headers", {})
        if self._crumb:
            headers[self._crumb_field] = self._crumb
        resp = self.session.request(
            method,
            f"{self.base_url}{path}",
            headers=headers,
            timeout=TIMEOUT,
            **kwargs,
        )
        return resp

    def get_jobs(self):
        """GET /api/json — list all jobs."""
        resp = self._request("GET", "/api/json?tree=jobs[name,url,color]")
        resp.raise_for_status()
        return resp.json().get("jobs", [])

    def get_job_info(self, job_name):
        """GET /job/{name}/api/json — job details."""
        resp = self._request("GET", f"/job/{job_name}/api/json")
        resp.raise_for_status()
        return resp.json()

    def trigger_build(self, job_name, params=None):
        """POST /job/{name}/build or /job/{name}/buildWithParameters"""
        if params:
            query = "&".join(f"{k}={v}" for k, v in params.items())
            resp = self._request("POST", f"/job/{job_name}/buildWithParameters?{query}")
        else:
            resp = self._request("POST", f"/job/{job_name}/build")
        resp.raise_for_status()
        # Get queue URL from Location header
        queue_url = resp.headers.get("Location", "")
        return queue_url

    def get_queue_item(self, queue_url):
        """GET /queue/item/{id}/api/json — queue item status."""
        if not queue_url:
            return None
        # queue_url is absolute, extract path
        api_url = queue_url.rstrip("/") + "/api/json"
        resp = self.session.get(api_url, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    def get_build_info(self, job_name, build_number):
        """GET /job/{name}/{number}/api/json — build details."""
        resp = self._request("GET", f"/job/{job_name}/{build_number}/api/json")
        resp.raise_for_status()
        return resp.json()

    def get_build_log(self, job_name, build_number, start=0):
        """GET /job/{name}/{number}/consoleText — build log."""
        resp = self._request("GET", f"/job/{job_name}/{build_number}/consoleText")
        resp.raise_for_status()
        return resp.text


# ── Helpers ─────────────────────────────────────────────────────────

def handle_error(exc):
    """Print friendly error message and exit."""
    if isinstance(exc, requests.exceptions.ConnectionError):
        print("ERROR: Cannot connect to Jenkins. Check URL and network.", file=sys.stderr)
    elif isinstance(exc, requests.exceptions.HTTPError):
        status = exc.response.status_code
        if status == 401:
            print("ERROR: Authentication failed. Check username and API Token.", file=sys.stderr)
        elif status == 403:
            print("ERROR: Permission denied. Check your Jenkins permissions.", file=sys.stderr)
        elif status == 404:
            print(f"ERROR: Resource not found (404). Check job name.", file=sys.stderr)
        else:
            print(f"ERROR: HTTP {status}: {exc.response.text[:200]}", file=sys.stderr)
    else:
        print(f"ERROR: {exc}", file=sys.stderr)
    sys.exit(1)


def match_jobs(jobs, project, env):
    """Match jobs by project and env keywords. Returns list of matching job names."""
    project_lower = project.lower()
    env_lower = env.lower()
    matched = []
    for job in jobs:
        name = job.get("name", "").lower()
        if project_lower in name and env_lower in name:
            matched.append(job.get("name"))
    return matched


def print_json(data):
    """Print data as formatted JSON."""
    print(json.dumps(data, indent=2, ensure_ascii=False))


# ── Subcommands ─────────────────────────────────────────────────────

def cmd_jobs(args):
    """List all Jenkins jobs."""
    client = JenkinsClient.from_config()
    try:
        jobs = client.get_jobs()
        if args.filter:
            keyword = args.filter.lower()
            jobs = [j for j in jobs if keyword in j.get("name", "").lower()]
        if not jobs:
            print("No jobs found.")
            return
        print(f"Found {len(jobs)} job(s):\n")
        for job in jobs:
            name = job.get("name", "?")
            color = job.get("color", "")
            status = "●" if "blue" in color else "○" if "red" in color else "◌"
            print(f"  {status} {name}")
    except Exception as e:
        handle_error(e)


def cmd_deploy(args):
    """Core command: trigger deploy and wait for result."""
    client = JenkinsClient.from_config()
    try:
        # Step 1: Match job
        jobs = client.get_jobs()
        matched = match_jobs(jobs, args.project, args.env)

        if not matched:
            print(f"ERROR: No job matches project='{args.project}' env='{args.env}'.", file=sys.stderr)
            print("Use 'jenkinser.py jobs' to see available jobs.", file=sys.stderr)
            sys.exit(1)
        if len(matched) > 1:
            print(f"Multiple jobs match '{args.project}' + '{args.env}':")
            for i, name in enumerate(matched, 1):
                print(f"  {i}. {name}")
            print()
            choice = input("Select job number (or 'q' to quit): ").strip()
            if choice.lower() == "q":
                sys.exit(0)
            try:
                job_name = matched[int(choice) - 1]
            except (ValueError, IndexError):
                print("Invalid choice.", file=sys.stderr)
                sys.exit(1)
        else:
            job_name = matched[0]

        print(f"\n📦 Job: {job_name}")
        print(f"🌿 Branch: {args.branch}")
        print()

        # Step 2: Trigger build
        print("🚀 Triggering build...")
        queue_url = client.trigger_build(job_name, params={"branch": args.branch})
        print(f"  Queue URL: {queue_url}")

        # Step 3: Wait for build to leave queue
        print("\n⏳ Waiting for build to start...")
        build_number = None
        max_wait = 120  # 2 minutes max in queue
        waited = 0
        while waited < max_wait:
            time.sleep(POLL_INTERVAL)
            waited += POLL_INTERVAL
            queue_item = client.get_queue_item(queue_url)
            if not queue_item:
                break
            executable = queue_item.get("executable")
            if executable:
                build_number = executable.get("number")
                build_url = executable.get("url")
                break
            cancelled = queue_item.get("cancelled", False)
            if cancelled:
                print("\n❌ Build was cancelled in queue.")
                sys.exit(1)

        if not build_number:
            # Fallback: get latest build number
            print("  Could not get build number from queue, fetching latest...")
            job_info = client.get_job_info(job_name)
            last_build = job_info.get("lastBuild")
            if last_build:
                build_number = last_build.get("number")
            if not build_number:
                print("ERROR: Could not determine build number.", file=sys.stderr)
                sys.exit(1)

        print(f"  Build #{build_number} started.")

        # Step 4: Wait for build to complete
        print(f"\n⏳ Waiting for build #{build_number} to complete...")
        while True:
            build_info = client.get_build_info(job_name, build_number)
            if not build_info.get("building", False):
                break
            duration = build_info.get("duration", 0) // 1000
            print(f"  Building... ({duration}s)", end="\r")
            time.sleep(POLL_INTERVAL)

        # Step 5: Output result
        result = build_info.get("result", "UNKNOWN")
        duration = build_info.get("duration", 0) // 1000
        print()
        status_emoji = {"SUCCESS": "✅", "FAILURE": "❌", "UNSTABLE": "⚠️", "ABORTED": "🚫"}.get(result, "❓")
        print(f"\n{status_emoji} Build #{build_number} {result} (took {duration}s)")
        print(f"  URL: {build_info.get('url', 'N/A')}")

        # Step 6: Show log tail
        print(f"\n📋 Build log (last {args.log_lines} lines):")
        print("-" * 60)
        try:
            log = client.get_build_log(job_name, build_number)
            lines = log.strip().split("\n")
            for line in lines[-args.log_lines:]:
                print(line)
        except Exception:
            print("  (Could not fetch build log)")
        print("-" * 60)

    except Exception as e:
        handle_error(e)


def cmd_status(args):
    """Query build status."""
    client = JenkinsClient.from_config()
    try:
        job_name = args.job
        build_number = args.build

        if not build_number:
            # Get last build number
            job_info = client.get_job_info(job_name)
            last_build = job_info.get("lastBuild")
            if not last_build:
                print(f"No builds found for job '{job_name}'.")
                return
            build_number = last_build.get("number")

        build_info = client.get_build_info(job_name, build_number)
        building = build_info.get("building", False)
        result = build_info.get("result", "BUILDING" if building else "UNKNOWN")
        duration = build_info.get("duration", 0) // 1000

        print(f"Job: {job_name}")
        print(f"Build: #{build_number}")
        print(f"Status: {result}")
        print(f"Duration: {duration}s")
        print(f"URL: {build_info.get('url', 'N/A')}")

    except Exception as e:
        handle_error(e)


def cmd_log(args):
    """Get build log."""
    client = JenkinsClient.from_config()
    try:
        job_name = args.job
        build_number = args.build

        if not build_number:
            job_info = client.get_job_info(job_name)
            last_build = job_info.get("lastBuild")
            if not last_build:
                print(f"No builds found for job '{job_name}'.")
                return
            build_number = last_build.get("number")

        log = client.get_build_log(job_name, build_number)
        lines = log.strip().split("\n")
        tail = lines[-args.lines:]
        print(f"📋 {job_name} #{build_number} — last {len(tail)} lines:")
        print("-" * 60)
        for line in tail:
            print(line)
        print("-" * 60)

    except Exception as e:
        handle_error(e)


# ── CLI ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="jenkinser",
        description="Jenkins CLI — 触发部署、查询状态、查看日志",
    )
    sub = parser.add_subparsers(dest="command")

    # jobs
    p_jobs = sub.add_parser("jobs", help="列出所有 Jenkins Jobs")
    p_jobs.add_argument("--filter", default="", help="关键词过滤")

    # deploy
    p_deploy = sub.add_parser("deploy", help="触发部署并等待结果")
    p_deploy.add_argument("--project", required=True, help="项目名称（模糊匹配 Job）")
    p_deploy.add_argument("--env", required=True, help="环境名称（如 prod、uat）")
    p_deploy.add_argument("--branch", required=True, help="部署分支")
    p_deploy.add_argument("--log-lines", type=int, default=50, help="构建日志显示行数（默认 50）")

    # status
    p_status = sub.add_parser("status", help="查询构建状态")
    p_status.add_argument("--job", required=True, help="Job 名称")
    p_status.add_argument("--build", type=int, default=None, help="构建号（默认最后一次）")

    # log
    p_log = sub.add_parser("log", help="获取构建日志")
    p_log.add_argument("--job", required=True, help="Job 名称")
    p_log.add_argument("--build", type=int, default=None, help="构建号（默认最后一次）")
    p_log.add_argument("--lines", type=int, default=50, help="显示行数（默认 50）")

    args = parser.parse_args()

    commands = {
        "jobs": cmd_jobs,
        "deploy": cmd_deploy,
        "status": cmd_status,
        "log": cmd_log,
    }

    if args.command in commands:
        commands[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证文件语法**

```bash
python -c "import ast; ast.parse(open('D:/git/copilot-skills/skills/jenkinser/scripts/jenkinser.py').read()); print('OK')"
```

Expected: `OK`

---

### Task 3: 创建 SKILL.md

**Files:**
- Create: `D:/git/copilot-skills/skills/jenkinser/SKILL.md`

- [ ] **Step 1: 创建 SKILL.md**

```markdown
---
name: jenkinser
description: Jenkins 自动部署工具 — 通过 REST API 触发构建、等待结果、查看日志。触发词：部署、deploy、jenkins、构建、发布、上线。
---

# Jenkinser — Jenkins 自动部署工具

通过 Jenkins REST API 完成自动部署：指定项目、环境、分支即可触发构建并跟踪结果。

## 触发条件

- 用户提到"部署"、"deploy"、"发布"、"上线"
- 用户提到"Jenkins"、"构建"、"触发构建"
- 用户提供了项目名+环境+分支要求部署

## 前置条件

- Python 3.8+ 已安装
- `requests` 库已安装（`pip install requests`）
- 已配置 Jenkins 凭据

### 首次配置

如果用户提到部署相关操作但尚未配置凭据，引导运行：

```bash
python <skill-dir>/scripts/setup.py
```

交互式输入 Jenkins URL、用户名、API Token，自动保存到 config.json 并验证连通性。

## 工具位置

```
<skill-dir>/scripts/jenkinser.py
```

## 核心功能：部署

当用户说"部署 xxx 项目到 xxx 环境，分支 xxx"时：

```bash
python <skill-dir>/scripts/jenkinser.py deploy --project <项目名> --env <环境名> --branch <分支>
```

**参数说明**：
- `--project` — 项目名称（模糊匹配 Jenkins Job 名称）
- `--env` — 环境名称（如 prod、uat、sit）
- `--branch` — 部署分支
- `--log-lines` — 构建日志显示行数（默认 50）

**执行流程**：
- [ ] 确认用户提供了项目名、环境名和分支
  - 如果缺少项目名：运行 `python <skill-dir>/scripts/jenkinser.py jobs` 列出 Jobs 供选择
  - 如果缺少环境名：询问用户确认环境
  - 如果缺少分支：询问用户确认分支
- [ ] 运行 `python <skill-dir>/scripts/jenkinser.py deploy --project <name> --env <env> --branch <branch>`
- [ ] 展示部署结果（成功/失败 + 日志）

**Job 自动匹配**：
- 从 Jenkins 获取所有 Jobs
- 按 project + env 关键词模糊匹配 Job 名称（不区分大小写）
- 匹配到 0 个 → 提示用 `jobs` 命令查看
- 匹配到多个 → 列出候选列表让用户确认
- 匹配到 1 个 → 直接使用

**示例**：
- "部署 AIR 项目到 prod，分支 bugfix/xxx" → `python <skill-dir>/scripts/jenkinser.py deploy --project AIR --env prod --branch bugfix/xxx`
- "uat 环境部署 api-service，用 feature-123 分支" → `python <skill-dir>/scripts/jenkinser.py deploy --project api-service --env uat --branch feature-123`

## 列出可用 Jobs

当用户问"有哪些 Jenkins Job"、"列出构建任务"时：

```bash
python <skill-dir>/scripts/jenkinser.py jobs [--filter <keyword>]
```

## 查询构建状态

当用户问"xxx 项目的构建状态"、"构建到哪了"时：

```bash
python <skill-dir>/scripts/jenkinser.py status --job <job_name> [--build <number>]
```

## 查看构建日志

当用户问"构建日志"、"构建报错了看看日志"时：

```bash
python <skill-dir>/scripts/jenkinser.py log --job <job_name> [--build <number>] [--lines N]
```

## 与其他 Skill 的协作

- **bug-killer/bug-fix**：步骤 ⑤ 推送代码后，可调用 jenkinser 完成部署验证
- **opser**：先用 opser 确认项目在目标环境的当前分支，再用 jenkinser 部署新分支
- 建议串联："opser 确认分支 → 代码推送 → jenkinser 部署"

## 通用交互规则

1. **首次使用**：先检查 config.json 和 SDK 可用性，不可用则提示运行 setup.py
2. **部署确认**：触发部署前向用户展示匹配到的 Job 名称、目标分支，用户确认后执行
3. **禁止自主扩大范围**：部署失败时不得自主重试，必须先向用户说明情况
4. **敏感信息**：日志中可能包含敏感信息，展示时注意脱敏

## 注意事项

- 内网 Jenkins 通常使用自签证书，脚本已禁用 SSL 验证
- Jenkins CRUMB（CSRF 防护）会自动获取和附加
- 如果 Job 不支持 `branch` 参数化构建，需确认 Job 配置
- 所有命令在项目根目录下执行

## 依赖

- Python 3.8+
- `requests` 库
- config.json（通过 setup.py 配置）
- 无前置 skill 依赖（可独立使用）
```

- [ ] **Step 2: 验证文件**

Read 文件确认内容完整。

---

### Task 4: 提交

- [ ] **Step 1: 提交到 git**

```bash
cd D:/git/copilot-skills
git add skills/jenkinser/
git commit -m "feat: add jenkinser skill — Jenkins auto-deploy

Files:
- SKILL.md (skill definition)
- scripts/setup.py (interactive config)
- scripts/jenkinser.py (Jenkins API CLI)

Commands:
- deploy: trigger build + wait + log
- jobs: list available jobs
- status: query build status
- log: fetch build console output

Auth: Basic Auth + CRUMB (CSRF)
Job matching: fuzzy match by project + env keywords

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```
