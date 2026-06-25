"""tushare pro API 客户端（懒加载单例）+ 代码转换。

移植自宿主 app/common/config/tushare_config.py，token 改从 stockdata.config.settings 读取。
"""
from __future__ import annotations

from typing import Optional

import tushare as ts
from loguru import logger

from stockdata.config import settings

_pro_api: Optional[ts.pro_api] = None


def init_tushare(token: str | None = None) -> ts.pro_api:
    """初始化 tushare pro API 客户端。token 缺省从 settings 读取。"""
    global _pro_api
    if _pro_api is not None:
        return _pro_api

    tushare_token = token or settings.TUSHARE_TOKEN
    if not tushare_token:
        raise ValueError(
            "Tushare token is required. Set TUSHARE_TOKEN in env or "
            ".env (e.g. TUSHARE_TOKEN=xxxx in skills/stock-analysis/.env)."
        )
    try:
        ts.set_token(tushare_token)
        _pro_api = ts.pro_api()
        logger.info("Tushare pro API initialized successfully")
        return _pro_api
    except Exception as e:
        logger.error(f"Failed to initialize Tushare pro API: {e}")
        raise


def get_pro_api() -> ts.pro_api:
    """获取 tushare pro API 客户端（懒加载）。"""
    if _pro_api is None:
        return init_tushare()
    return _pro_api


def convert_code_to_ts_code(code: str) -> str:
    """6 位股票代码转 tushare 格式（.SH/.SZ）。已是 ts_code 则原样返回。"""
    code = str(code).strip()
    if len(code) == 6:
        if code.startswith("6"):
            return f"{code}.SH"
        if code.startswith(("0", "3")):
            return f"{code}.SZ"
        logger.warning(f"Unknown exchange for code {code}, defaulting to .SZ")
        return f"{code}.SZ"
    if "." in code:
        return code
    logger.warning(f"Unexpected code format: {code}")
    return code


def convert_ts_code_to_code(ts_code: str) -> str:
    """tushare 格式代码转 6 位数字代码。"""
    if "." in ts_code:
        return ts_code.split(".")[0]
    return ts_code
