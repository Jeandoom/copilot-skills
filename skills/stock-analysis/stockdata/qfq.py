"""前复权日线查询（v_stock_daily_qfq 视图，自动兼容股票/板块/指数）。

移植自宿主 app/domain/daily_qfq/stock_daily_qfq_view_dao.py 的读方法，
返回 pandas DataFrame（丢弃 polars 转换层）。
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from loguru import logger

from stockdata.clickhouse_client import ClickHouseClient

_BLOCK_SUFFIX = "TDX"
_INDEX_SUFFIXES = ("SH", "SZ")

_ALT_SELECT = """
    ts_code  AS stock_code,
    trade_date,
    close_price AS close_qfq,
    open_price  AS open_qfq,
    high_price  AS high_qfq,
    low_price   AS low_qfq,
    volume,
    amount,
    1.0 AS adj_factor
"""
_STOCK_SELECT = (
    "stock_code, trade_date, close_qfq, open_qfq, high_qfq, low_qfq, "
    "volume, amount, adj_factor"
)


def _detect_code_type(code: str) -> str:
    """返回 'block' / 'index' / 'stock'。"""
    upper = code.upper()
    if upper.endswith(_BLOCK_SUFFIX):
        return "block"
    if any(upper.endswith(s) for s in _INDEX_SUFFIXES) and upper[:3] in ("000", "399"):
        return "index"
    return "stock"


def _normalize_code(code: str) -> str:
    """前端代码还原为库存储格式：'880904TDX' → '880904.TDX'，'000001SH' → '000001.SH'。"""
    upper = code.upper()
    for suffix in (_BLOCK_SUFFIX, *_INDEX_SUFFIXES):
        if upper.endswith(suffix) and "." not in code:
            return code[: -len(suffix)] + "." + code[-len(suffix):]
    return code


def _resolve_source(
    client: ClickHouseClient, code: str
) -> tuple[str, str, str, str]:
    """返回 (表/视图名, 代码列名, SELECT 列片段, 规范化代码)。"""
    normalized = _normalize_code(code)
    code_type = _detect_code_type(code)
    if code_type == "block":
        return f"{client.database}.block_daily", "ts_code", _ALT_SELECT, normalized
    if code_type == "index":
        return f"{client.database}.index_daily", "ts_code", _ALT_SELECT, normalized
    return (
        f"{client.database}.v_stock_daily_qfq",
        "stock_code",
        _STOCK_SELECT,
        normalized,
    )


def query_qfq(
    stock_code: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: Optional[int] = None,
    order_desc: bool = False,
    client: Optional[ClickHouseClient] = None,
):
    """查询前复权日线（自动兼容股票/板块/指数）。返回 pandas DataFrame。"""
    cli = client or ClickHouseClient()
    table, code_col, select_cols, norm_code = _resolve_source(cli, stock_code)

    conditions = [f"{code_col} = '{norm_code}'"]
    if _detect_code_type(stock_code) != "stock":
        conditions.append("is_deleted = 0")
    if start_date:
        conditions.append(f"trade_date >= '{start_date}'")
    if end_date:
        conditions.append(f"trade_date <= '{end_date}'")

    where_clause = " AND ".join(conditions)
    order_clause = "DESC" if order_desc else "ASC"
    limit_clause = f"LIMIT {limit}" if limit else ""

    query = f"""
    SELECT {select_cols}
    FROM {table}
    WHERE {where_clause}
    ORDER BY trade_date {order_clause}
    {limit_clause}
    """
    logger.debug(f"Query QFQ data for {norm_code}")
    return cli.execute_query(query)


def query_latest_n_days(
    stock_code: str,
    n_days: int = 500,
    client: Optional[ClickHouseClient] = None,
):
    """查询最近 N 个交易日的前复权数据（兼容股票/板块/指数）。返回 pandas DataFrame（升序）。"""
    import pandas as pd

    cli = client or ClickHouseClient()
    table, code_col, select_cols, norm_code = _resolve_source(cli, stock_code)
    is_deleted_filter = (
        "AND is_deleted = 0" if _detect_code_type(stock_code) != "stock" else ""
    )
    query = f"""
    SELECT {select_cols}
    FROM {table}
    WHERE {code_col} = '{norm_code}' {is_deleted_filter}
    ORDER BY trade_date DESC
    LIMIT {n_days}
    """
    df = cli.execute_query(query)
    if df.empty:
        return df
    return df.sort_values("trade_date").reset_index(drop=True)
