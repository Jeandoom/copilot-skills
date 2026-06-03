#!/usr/bin/env python3
"""Jihulab (GitLab) code query tool - CLI wrapper around GitLab API V4."""

import argparse
import json
import sys
import re
from pathlib import Path
from urllib.parse import quote

try:
    import requests
except ImportError:
    print("ERROR: 'requests' library not installed. Run: pip install requests", file=sys.stderr)
    sys.exit(1)

BASE_URL = "https://jihulab.com/api/v4"
SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
ENV_CONFIG_FILE = SCRIPT_DIR / "env-config.json"
TIMEOUT = 30


# ── Config helpers ──────────────────────────────────────────────────

def load_token():
    if not CONFIG_FILE.exists():
        return None
    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return data.get("token")


def save_token(token):
    CONFIG_FILE.write_text(json.dumps({"token": token}, indent=2), encoding="utf-8")


def mask_token(token):
    if not token or len(token) < 8:
        return "****"
    return token[:6] + "****" + token[-4:]


def load_env_config():
    if not ENV_CONFIG_FILE.exists():
        return {}
    return json.loads(ENV_CONFIG_FILE.read_text(encoding="utf-8"))


def save_env_config(data):
    ENV_CONFIG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def resolve_branch(branch_or_env):
    """If the value matches an environment name, resolve to mapped branch."""
    if not branch_or_env:
        return None
    env_map = load_env_config()
    return env_map.get(branch_or_env, branch_or_env)


def require_token():
    token = load_token()
    if not token:
        print('ERROR: Token not configured. Run: python jihulab.py token set <your-token>', file=sys.stderr)
        sys.exit(1)
    return token


# ── API helpers ─────────────────────────────────────────────────────

def encode_project(project):
    """URL-encode project path (group/project -> group%2Fproject)."""
    return quote(project, safe="")


def api_headers(token):
    return {"PRIVATE-TOKEN": token}


def handle_error(resp):
    if resp.status_code == 401:
        print("ERROR: Authentication failed. Check your token.", file=sys.stderr)
        sys.exit(1)
    if resp.status_code == 404:
        print(f"ERROR: Resource not found (404). Check project path, file path, or branch.", file=sys.stderr)
        sys.exit(1)
    if resp.status_code == 429:
        print("ERROR: Rate limited (429). Please retry later.", file=sys.stderr)
        sys.exit(1)
    if resp.status_code >= 400:
        print(f"ERROR: API returned {resp.status_code}: {resp.text[:200]}", file=sys.stderr)
        sys.exit(1)


# ── Subcommands ─────────────────────────────────────────────────────

def cmd_token_set(args):
    save_token(args.value)
    print(f"Token saved: {mask_token(args.value)}")


def cmd_token_show(args):
    token = load_token()
    if not token:
        print("No token configured.")
    else:
        print(f"Current token: {mask_token(token)}")


def cmd_env_set(args):
    cfg = load_env_config()
    cfg[args.name] = args.branch
    save_env_config(cfg)
    print(f"Environment mapped: {args.name} -> {args.branch}")


def cmd_env_list(args):
    cfg = load_env_config()
    if not cfg:
        print("No environment mappings configured.")
        return
    for env, branch in cfg.items():
        print(f"  {env} -> {branch}")


def cmd_env_remove(args):
    cfg = load_env_config()
    if args.name not in cfg:
        print(f"Environment '{args.name}' not found.")
        return
    del cfg[args.name]
    save_env_config(cfg)
    print(f"Environment '{args.name}' removed.")


def cmd_file(args):
    token = require_token()
    branch = resolve_branch(args.branch)
    project_enc = encode_project(args.project)
    file_path_enc = quote(args.file_path, safe="")

    url = f"{BASE_URL}/projects/{project_enc}/repository/files/{file_path_enc}/raw"
    params = {}
    if branch:
        params["ref"] = branch

    resp = requests.get(url, headers=api_headers(token), params=params, timeout=TIMEOUT)
    handle_error(resp)

    content = resp.text
    lines = content.split("\n")

    # Determine line range
    total = len(lines)
    start = (args.start or 1) - 1  # Convert to 0-based
    end = args.end or total

    # Clamp
    start = max(0, min(start, total))
    end = max(start, min(end, total))

    selected = lines[start:end]
    for i, line in enumerate(selected, start=start + 1):
        print(f"{i:>6}\t{line}")


def cmd_commits(args):
    token = require_token()
    branch = resolve_branch(args.branch)
    project_enc = encode_project(args.project)

    url = f"{BASE_URL}/projects/{project_enc}/repository/commits"
    params = {}
    if branch:
        params["ref_name"] = branch
    if args.path:
        params["path"] = args.path
    if args.since:
        params["since"] = args.since
    if args.until:
        params["until"] = args.until
    params["per_page"] = args.limit or 20

    resp = requests.get(url, headers=api_headers(token), params=params, timeout=TIMEOUT)
    handle_error(resp)

    commits = resp.json()
    if not commits:
        print("No commits found.")
        return

    for c in commits:
        date = c.get("committed_date", "")[:10]
        print(f"{c.get('short_id', '?')}  {date}  {c.get('author_name', '?')}")
        print(f"         {c.get('title', '')}")
        print()


# ── CLI ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="jihulab",
        description="Jihulab (GitLab) code query tool",
    )
    sub = parser.add_subparsers(dest="command")

    # token
    tok = sub.add_parser("token", help="Manage personal access token")
    tok_sub = tok.add_subparsers(dest="action")
    tok_set = tok_sub.add_parser("set", help="Set token")
    tok_set.add_argument("value", help="Personal access token (glpat-xxx)")
    tok_sub.add_parser("show", help="Show current token (masked)")

    # env
    env = sub.add_parser("env", help="Manage environment-branch mappings")
    env_sub = env.add_subparsers(dest="action")
    env_set = env_sub.add_parser("set", help="Map environment to branch")
    env_set.add_argument("name", help="Environment name (e.g., prod)")
    env_set.add_argument("branch", help="Branch name (e.g., master)")
    env_sub.add_parser("list", help="List all mappings")
    env_rm = env_sub.add_parser("remove", help="Remove a mapping")
    env_rm.add_argument("name", help="Environment name to remove")

    # file
    f = sub.add_parser("file", help="View file contents")
    f.add_argument("project", help="Project path (group/project)")
    f.add_argument("file_path", help="File path in repository")
    f.add_argument("--branch", "-b", help="Branch name or environment name")
    f.add_argument("--start", type=int, help="Start line number (1-based)")
    f.add_argument("--end", type=int, help="End line number (inclusive)")

    # commits
    co = sub.add_parser("commits", help="View commit history")
    co.add_argument("project", help="Project path (group/project)")
    co.add_argument("--path", help="Filter by file path")
    co.add_argument("--branch", "-b", help="Branch name or environment name")
    co.add_argument("--since", help="Start date (ISO format, e.g., 2024-01-01)")
    co.add_argument("--until", help="End date (ISO format)")
    co.add_argument("--limit", type=int, default=20, help="Number of commits (default: 20)")

    args = parser.parse_args()

    if args.command == "token":
        if args.action == "set":
            cmd_token_set(args)
        elif args.action == "show":
            cmd_token_show(args)
        else:
            tok.print_help()
    elif args.command == "env":
        if args.action == "set":
            cmd_env_set(args)
        elif args.action == "list":
            cmd_env_list(args)
        elif args.action == "remove":
            cmd_env_remove(args)
        else:
            env.print_help()
    elif args.command == "file":
        cmd_file(args)
    elif args.command == "commits":
        cmd_commits(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
