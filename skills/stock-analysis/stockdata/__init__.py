"""stockdata：tushare + ClickHouse 自包含数据访问层（按 task 逐步填充导出）。"""
from stockdata.clickhouse_client import ClickHouseClient, run_sql
from stockdata.config import settings
from stockdata.qfq import query_latest_n_days, query_qfq
from stockdata.tushare_client import (
    convert_code_to_ts_code,
    convert_ts_code_to_code,
    get_pro_api,
    init_tushare,
)
from stockdata.wide import query_wide, query_wide_batch

__all__ = [
    "settings",
    "get_pro_api",
    "init_tushare",
    "convert_code_to_ts_code",
    "convert_ts_code_to_code",
    "ClickHouseClient",
    "run_sql",
    "query_qfq",
    "query_latest_n_days",
    "query_wide",
    "query_wide_batch",
]
