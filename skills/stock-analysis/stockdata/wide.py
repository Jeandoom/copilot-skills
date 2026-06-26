"""stock_wide 宽表查询：qfq + MA + 黄白线 + BBI + KDJ。

移植自宿主 app/domain/indicator/stock_wide_table_dao.py 的读方法，
仅保留 query_by_stock / query_by_stocks_batch（重命名为 query_wide / query_wide_batch）。
"""
from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd
from loguru import logger

from stockdata.clickhouse_client import ClickHouseClient

_WIDE_COLUMNS = """
    stock_code,
    trade_date,
    open_qfq,
    close_qfq,
    high_qfq,
    low_qfq,
    volume,
    amount,
    ma_5,
    ma_10,
    ma_20,
    ma_60,
    bbi,
    yellow,
    white,
    kdj_k,
    kdj_d,
    kdj_j
"""


def query_wide(
    stock_code: str,
    start_date: date,
    end_date: date,
    client: Optional[ClickHouseClient] = None,
) -> pd.DataFrame:
    """查询单只股票宽表（qfq + MA + 黄白线 + BBI + KDJ）。返回 pandas DataFrame。"""
    cli = client or ClickHouseClient()
    query = f"""
    SELECT {_WIDE_COLUMNS}
    FROM {cli.database}.stock_wide
    WHERE is_deleted = 0
        AND stock_code = '{stock_code}'
        AND trade_date >= '{start_date}'
        AND trade_date <= '{end_date}'
    ORDER BY trade_date ASC
    """
    logger.debug(f"Query wide table for {stock_code}")
    return cli.execute_query(query)


def query_wide_batch(
    stock_codes: list[str],
    start_date: date,
    end_date: date,
    client: Optional[ClickHouseClient] = None,
) -> pd.DataFrame:
    """批量查询多只股票宽表。返回 pandas DataFrame（按 stock_code, trade_date 升序）。"""
    if not stock_codes:
        return pd.DataFrame()
    cli = client or ClickHouseClient()
    codes_str = "', '".join(stock_codes)
    query = f"""
    SELECT {_WIDE_COLUMNS}
    FROM {cli.database}.stock_wide
    WHERE is_deleted = 0
        AND stock_code IN ('{codes_str}')
        AND trade_date >= '{start_date}'
        AND trade_date <= '{end_date}'
    ORDER BY stock_code ASC, trade_date ASC
    """
    return cli.execute_query(query)
