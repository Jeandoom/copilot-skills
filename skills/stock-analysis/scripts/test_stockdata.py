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


# ---- tushare_client：纯函数 + token 缺失 ----
def test_convert_code_sh():
    from stockdata import convert_code_to_ts_code

    assert convert_code_to_ts_code("600519") == "600519.SH"
    assert convert_code_to_ts_code("688981") == "688981.SH"


def test_convert_code_sz():
    from stockdata import convert_code_to_ts_code

    assert convert_code_to_ts_code("000001") == "000001.SZ"
    assert convert_code_to_ts_code("300750") == "300750.SZ"


def test_convert_code_already_ts_code():
    from stockdata import convert_code_to_ts_code

    assert convert_code_to_ts_code("600519.SH") == "600519.SH"
    assert convert_code_to_ts_code("  600519  ") == "600519.SH"  # 去空格后正常转换


def test_convert_ts_code_to_code():
    from stockdata import convert_ts_code_to_code

    assert convert_ts_code_to_code("600519.SH") == "600519"
    assert convert_ts_code_to_code("000001") == "000001"


def test_get_pro_api_missing_token(monkeypatch):
    import stockdata.tushare_client as tc

    monkeypatch.setattr(tc.settings, "TUSHARE_TOKEN", "")
    tc._pro_api = None  # 重置单例
    with pytest.raises(ValueError, match="Tushare token is required"):
        tc.get_pro_api()


# ---- clickhouse_client：构造（env 驱动）----
def test_ch_client_reads_settings(monkeypatch):
    import stockdata.clickhouse_client as cc

    monkeypatch.setattr(cc.settings, "CLICKHOUSE_HOST", "ch.example.com")
    monkeypatch.setattr(cc.settings, "CLICKHOUSE_PORT", 8123)
    monkeypatch.setattr(cc.settings, "CLICKHOUSE_DATABASE", "stock_analysis")
    monkeypatch.setattr(cc.settings, "CLICKHOUSE_USER", "alice")
    monkeypatch.setattr(cc.settings, "CLICKHOUSE_PASSWORD", "secret")
    c = cc.ClickHouseClient()
    assert c.host == "ch.example.com"
    assert c.port == 8123
    assert c.database == "stock_analysis"
    assert c.user == "alice"
    assert c.password == "secret"
    assert c._client is None  # 懒加载，未触发连接


def test_ch_client_explicit_override(monkeypatch):
    import stockdata.clickhouse_client as cc

    c = cc.ClickHouseClient(host="override.host", database="other_db")
    assert c.host == "override.host"
    assert c.database == "other_db"


# ---- qfq：代码路由纯函数 ----
def test_detect_code_type():
    from stockdata.qfq import _detect_code_type

    assert _detect_code_type("600519") == "stock"
    assert _detect_code_type("000001") == "stock"
    assert _detect_code_type("880904TDX") == "block"
    assert _detect_code_type("000001.SH") == "index"
    assert _detect_code_type("399001.SZ") == "index"


def test_normalize_code():
    from stockdata.qfq import _normalize_code

    assert _normalize_code("880904TDX") == "880904.TDX"
    assert _normalize_code("000001SH") == "000001.SH"
    assert _normalize_code("600519") == "600519"
    assert _normalize_code("600519.SH") == "600519.SH"


# ---- wide：空入参守卫 ----
def test_query_wide_batch_empty():
    from stockdata import query_wide_batch
    from datetime import date

    df = query_wide_batch([], date(2025, 1, 1), date(2025, 6, 1))
    assert df.empty


# ---- 集成测试：需可达 ClickHouse，否则自动跳过 ----
@pytest.mark.integration
def test_integration_query_wide_columns():
    from datetime import date

    from stockdata import query_wide

    try:
        df = query_wide("600519", date(2025, 6, 1), date(2025, 6, 20))
    except Exception as e:
        pytest.skip(f"ClickHouse 不可达：{e}")
    if df.empty:
        pytest.skip("宽表无 600519 该区间数据")
    for col in ("yellow", "white", "close_qfq", "ma_20", "kdj_k"):
        assert col in df.columns
