"""ClickHouse 只读查询客户端（env 驱动）。

移植自宿主 app/common/dao/base/clickhouse_dao.py 的 client 与 execute_query，
连接参数改从 stockdata.config.settings 读取。仅保留只读路径。
"""
from __future__ import annotations

from typing import Any, Optional

import clickhouse_connect
import pandas as pd
from clickhouse_connect.driver.client import Client
from clickhouse_connect.driver.exceptions import ClickHouseError
from loguru import logger

from stockdata.config import settings


class ClickHouseClient:
    """ClickHouse 只读查询客户端。"""

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        user: str | None = None,
        password: str | None = None,
        database: str | None = None,
        connect_timeout: int | None = None,
        send_receive_timeout: int | None = None,
        secure: bool | None = None,
    ):
        self.host = host or settings.CLICKHOUSE_HOST
        self.port = port or settings.CLICKHOUSE_PORT
        self.user = user or settings.CLICKHOUSE_USER
        self.password = password or settings.CLICKHOUSE_PASSWORD
        self.database = database or settings.CLICKHOUSE_DATABASE
        self.connect_timeout = connect_timeout or settings.CLICKHOUSE_CONNECT_TIMEOUT
        self.send_receive_timeout = (
            send_receive_timeout or settings.CLICKHOUSE_SEND_RECEIVE_TIMEOUT
        )
        self.secure = secure if secure is not None else settings.CLICKHOUSE_SECURE
        self._client: Optional[Client] = None

    @property
    def client(self) -> Client:
        """获取 ClickHouse 客户端（懒加载）。"""
        if self._client is None:
            try:
                self._client = clickhouse_connect.get_client(
                    host=self.host,
                    port=self.port,
                    username=self.user,
                    password=self.password,
                    database=self.database,
                    connect_timeout=self.connect_timeout,
                    send_receive_timeout=self.send_receive_timeout,
                    secure=self.secure,
                )
                logger.info(
                    f"Connected to ClickHouse: {self.host}:{self.port}/{self.database}"
                )
            except Exception as e:
                logger.error(f"Failed to connect to ClickHouse: {e}")
                raise
        return self._client

    def execute_query(
        self, query: str, parameters: Optional[dict[str, Any]] = None
    ) -> pd.DataFrame:
        """执行查询并返回 pandas DataFrame。"""
        try:
            query_settings = {
                "max_memory_usage": 4_000_000_000,
                "max_bytes_before_external_sort": 4_000_000_000,
                "max_bytes_before_external_group_by": 4_000_000_000,
                "join_algorithm": "hash",
                "max_bytes_in_join": 400_000_000,
                "max_threads": 4,
                "allow_experimental_analyzer": 0,
            }
            result = self.client.query(query, parameters=parameters, settings=query_settings)
            logger.debug(f"ClickHouse query SQL: {query}")
            if hasattr(result, "result_df"):
                df = result.result_df
                if df is None or df.empty:
                    return pd.DataFrame()
                return df
            if hasattr(result, "result_rows") and result.result_rows:
                columns = (
                    result.column_names
                    if hasattr(result, "column_names")
                    else [f"col_{i}" for i in range(len(result.result_rows[0]))]
                )
                return pd.DataFrame(result.result_rows, columns=columns)
            return pd.DataFrame()
        except ClickHouseError as e:
            logger.error(f"Failed to execute query: {e}, SQL: {query}")
            raise

    def close(self):
        if self._client:
            try:
                self._client.close()
                logger.info("ClickHouse connection closed")
            except Exception as e:
                logger.warning(f"Error closing ClickHouse: {e}")
            finally:
                self._client = None


_default_client: Optional[ClickHouseClient] = None


def run_sql(sql: str, parameters: Optional[dict[str, Any]] = None) -> pd.DataFrame:
    """用默认连接执行 SQL，返回 pandas DataFrame。"""
    global _default_client
    if _default_client is None:
        _default_client = ClickHouseClient()
    return _default_client.execute_query(sql, parameters)
