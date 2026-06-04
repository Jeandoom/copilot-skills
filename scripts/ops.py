"""Ops 平台 API 对接模块，用于 UAT/PROD 环境的项目部署管理。"""

import os
import requests

BASE_URL = "https://ops.maycur.com/api"


class OpsClient:
    """Ops 平台客户端。"""

    def __init__(self, username: str | None = None, password: str | None = None):
        self.username = username or os.getenv("OPS_USERNAME", "")
        self.password = password or os.getenv("OPS_PASSWORD", "")
        self.session = requests.Session()
        self.token: str | None = None

    def login(self) -> dict:
        """调用 /api/token/ 登录，获取认证 token。

        Returns:
            API 返回的完整响应 dict（通常包含 token、refresh 等）。

        Raises:
            requests.HTTPError: 登录请求失败时抛出。
        """
        resp = self.session.post(
            f"{BASE_URL}/token/",
            json={"username": self.username, "password": self.password},
            headers={
                "accept": "application/json, text/plain, */*",
                "content-type": "application/json",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        self.token = data.get("token") or data.get("access")

        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

        return data


if __name__ == "__main__":
    client = OpsClient()
    result = client.login()
    print(f"Login success, token: {client.token[:20]}..." if client.token else f"Response: {result}")
