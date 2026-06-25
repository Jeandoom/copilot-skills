"""stockdata 配置：从 env / .env 加载 tushare 与 ClickHouse 凭据。

env 变量名与 stock-analysis 宿主项目 app/common/setting.py 一致，
便于直接复用其 .env。
"""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Tushare
    TUSHARE_TOKEN: str = ""

    # ClickHouse
    CLICKHOUSE_HOST: str = "localhost"
    CLICKHOUSE_PORT: int = 8123
    CLICKHOUSE_USER: str = "default"
    CLICKHOUSE_PASSWORD: str = ""
    CLICKHOUSE_DATABASE: str = "stock_analysis"
    CLICKHOUSE_CONNECT_TIMEOUT: int = 10
    CLICKHOUSE_SEND_RECEIVE_TIMEOUT: int = 300
    CLICKHOUSE_SECURE: bool = False


settings = Settings()
