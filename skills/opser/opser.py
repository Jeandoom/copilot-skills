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
