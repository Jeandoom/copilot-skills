"""stockdata 冒烟测试。纯函数必跑；需 tushare/ClickHouse 的集成测试在无连接时跳过。"""
from __future__ import annotations

import pytest


# ---- config：env 覆盖 ----
def test_settings_env_override(monkeypatch):
    from stockdata.config import Settings

    monkeypatch.setenv("TUSHARE_TOKEN", "envtoken123")
    monkeypatch.setenv("CLICKHOUSE_HOST", "ch.example.com")
    monkeypatch.setenv("CLICKHOUSE_PORT", "9999")
    s = Settings()
    assert s.TUSHARE_TOKEN == "envtoken123"
    assert s.CLICKHOUSE_HOST == "ch.example.com"
    assert s.CLICKHOUSE_PORT == 9999


def test_settings_defaults():
    from stockdata.config import Settings

    s = Settings()
    assert s.CLICKHOUSE_DATABASE == "stock_analysis"
    assert s.CLICKHOUSE_SECURE is False
