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

# 接入共享凭证管理：scripts/credentials（仓库内按祖先目录定位，部署环境回退 ~/.claude/scripts）
_scripts = next(
    (p / "scripts" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "credentials" / "__init__.py").exists()),
    Path.home() / ".claude" / "scripts",
)
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
from credentials import get_credential, CredentialNotFound

TIMEOUT = 30
POLL_INTERVAL = 5  # seconds between build status polls


# ── Config helpers ──────────────────────────────────────────────────

def require_config():
    """从共享凭证库读取 JENKINS_* 凭证，缺失则退出并提示配置。"""
    try:
        url = get_credential("JENKINS", "URL")
        username = get_credential("JENKINS", "USERNAME")
        api_token = get_credential("JENKINS", "API_TOKEN")
    except CredentialNotFound as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    return {"jenkins_url": url, "username": username, "api_token": api_token}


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
        """Create client from shared credentials store."""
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
