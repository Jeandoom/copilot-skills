# stock-analysis skill 独立化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 `skills/stock-analysis` 改造为完全自包含——自带 `stockdata` 包封装 tushare 客户端 + ClickHouse 只读查询层，去除一切 `import app.common.*`，任意目录 `uv run` 可执行。

**Architecture:** 在 skill 目录内新建 `stockdata` Python 包（flat layout），通过 `pyproject.toml` 声明依赖与本包，`uv sync` 安装后任意脚本可 `from stockdata import ...`。配置层用 pydantic-settings 从 env/.env 加载 tushare token 与 ClickHouse 凭据（env 名与宿主一致→零回归）。指标数据（qfq/黄白线/MA/BBI/KDJ）改从 ClickHouse `stock_wide` 宽表查；原始行情/财务仍走 tushare。

**Tech Stack:** Python ≥3.10、uv、pydantic-settings、tushare、clickhouse-connect、pandas、matplotlib、MyTT、markdown、pytest。

## Global Constraints

- Python `>=3.10`（源码用 `str | None` 联合类型）。
- 包名 `stockdata`，flat layout（`skills/stock-analysis/stockdata/`）。
- env 变量名固定：`TUSHARE_TOKEN`、`CLICKHOUSE_HOST/PORT/USER/PASSWORD/DATABASE/CONNECT_TIMEOUT/SEND_RECEIVE_TIMEOUT/SECURE`（与宿主 `app/common/setting.py` 一致，便于 `.env` 复用）。
- 默认值：`CLICKHOUSE_HOST=localhost`、`CLICKHOUSE_PORT=8123`、`CLICKHOUSE_USER=default`、`CLICKHOUSE_PASSWORD=""`、`CLICKHOUSE_DATABASE=stock_analysis`、`CLICKHOUSE_CONNECT_TIMEOUT=10`、`CLICKHOUSE_SEND_RECEIVE_TIMEOUT=300`、`CLICKHOUSE_SECURE=False`、`TUSHARE_TOKEN=""`。
- 所有脚本通过 `cd skills/stock-analysis && uv run python <脚本>`（或 `uv run --project skills/stock-analysis python <脚本>`）执行。
- **禁止**任何 `import app.common.*` 或 `from app....` —— 全部改走 `stockdata`。
- 输出目录默认 `./docs/reports/`（相对 CWD），可由 `SA_REPORTS_DIR` 覆盖。
- 所有 Python 文件以 `from __future__ import annotations` 开头（兼容 3.10 类型语法）。
- 测试一律在 skill 目录内运行：`cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v`。

**参考源（移植来源，只读对照）：**
- `E:\PyCharmProjects\stock-analysis\app\common\config\tushare_config.py`
- `E:\PyCharmProjects\stock-analysis\app\common\dao\base\clickhouse_dao.py`
- `E:\PyCharmProjects\stock-analysis\app\domain\daily_qfq\stock_daily_qfq_view_dao.py`
- `E:\PyCharmProjects\stock-analysis\app\domain\indicator\stock_wide_table_dao.py`
- `E:\PyCharmProjects\stock-analysis\app\common\setting.py`

---

### Task 1: 脚手架 —— pyproject.toml + 空 __init__ + 验证 uv 可装

**Files:**
- Create: `skills/stock-analysis/pyproject.toml`
- Create: `skills/stock-analysis/stockdata/__init__.py`

**Interfaces:**
- Produces: 可 `uv sync` 的项目；空包 `stockdata` 可被 `import`（后续 task 填充导出）。

- [ ] **Step 1: 创建 pyproject.toml**

```toml
[project]
name = "stockdata"
version = "0.1.0"
description = "Self-contained tushare + ClickHouse data layer for the stock-analysis skill"
requires-python = ">=3.10"
dependencies = [
    "tushare",
    "pandas",
    "numpy",
    "matplotlib",
    "python-dotenv",
    "pydantic-settings",
    "clickhouse-connect",
    "markdown",
    "pyarrow",
    "MyTT",
    "loguru",
]

[dependency-groups]
dev = ["pytest>=7"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["stockdata"]
```

- [ ] **Step 2: 创建空 __init__.py**

```python
"""stockdata：tushare + ClickHouse 自包含数据访问层（按 task 逐步填充导出）。"""
```

- [ ] **Step 3: 验证 uv sync 装好本包**

Run（在仓库根 `D:/git/copilot-skills`）：
```bash
cd skills/stock-analysis && uv sync && uv run python -c "import stockdata; print('import ok')"
```
Expected: uv 解析依赖、创建 `.venv`、构建并安装 `stockdata`；末行打印 `import ok`。

> 若 `import stockdata` 失败（uv 未自动装本包），在 pyproject `[tool.uv]` 段加 `package = true`，重跑 `uv sync`。

- [ ] **Step 4: 验证 MyTT 包名正确**

Run：
```bash
cd skills/stock-analysis && uv run python -c "from MyTT import MA, MACD, RSI; print('mytt ok')"
```
Expected: `mytt ok`。若报 `ModuleNotFoundError`，将 pyproject 中 `MyTT` 改为实际 PyPI 名（查 `https://pypi.org/project/MyTT/`），重跑 `uv sync`，并记录到 Task 10 验证清单。

- [ ] **Step 5: 添加 .gitignore（排除 .venv / 缓存）**

Create `skills/stock-analysis/.gitignore`：
```
.venv/
__pycache__/
*.pyc
tmp/
.env
```

- [ ] **Step 6: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/pyproject.toml skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/.gitignore
git commit -m "feat(stock-analysis): 脚手架 pyproject + stockdata 空包"
```

---

### Task 2: config.py —— pydantic-settings 配置层

**Files:**
- Create: `skills/stock-analysis/stockdata/config.py`
- Modify: `skills/stock-analysis/stockdata/__init__.py`（导出 `settings`）
- Test: `skills/stock-analysis/scripts/test_stockdata.py`（新建）

**Interfaces:**
- Produces: `settings: Settings` 单例；字段见 Global Constraints 默认值表。后续模块以 `from stockdata.config import settings` 使用。

- [ ] **Step 1: 写失败测试**

Create `skills/stock-analysis/scripts/test_stockdata.py`：
```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: FAIL（`ModuleNotFoundError: No module named 'stockdata.config'`，或 collection error）。

- [ ] **Step 3: 实现 config.py**

Create `skills/stock-analysis/stockdata/config.py`：
```python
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
```

- [ ] **Step 4: 导出 settings**

Modify `skills/stock-analysis/stockdata/__init__.py`，全文替换为：
```python
"""stockdata：tushare + ClickHouse 自包含数据访问层（按 task 逐步填充导出）。"""
from stockdata.config import settings

__all__ = ["settings"]
```

- [ ] **Step 5: 运行测试确认通过**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 2 passed。

- [ ] **Step 6: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/stockdata/config.py skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/scripts/test_stockdata.py
git commit -m "feat(stock-analysis): config.py pydantic-settings 配置层"
```

---

### Task 3: tushare_client.py —— tushare 客户端 + 代码转换

**Files:**
- Create: `skills/stock-analysis/stockdata/tushare_client.py`
- Modify: `skills/stock-analysis/stockdata/__init__.py`（追加导出）
- Test: `skills/stock-analysis/scripts/test_stockdata.py`（追加用例）

**Interfaces:**
- Consumes: `from stockdata.config import settings`（读 `settings.TUSHARE_TOKEN`）。
- Produces:
  - `get_pro_api() -> ts.pro_api`
  - `init_tushare(token: str | None = None) -> ts.pro_api`
  - `convert_code_to_ts_code(code: str) -> str`
  - `convert_ts_code_to_code(ts_code: str) -> str`

- [ ] **Step 1: 追加失败测试**

在 `scripts/test_stockdata.py` 末尾追加：
```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 新增 5 个用例 FAIL（`cannot import name 'convert_code_to_ts_code'`）。

- [ ] **Step 3: 实现 tushare_client.py**

Create `skills/stock-analysis/stockdata/tushare_client.py`（逐行对照宿主 `tushare_config.py`）：
```python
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
```

- [ ] **Step 4: 追加导出**

Modify `skills/stock-analysis/stockdata/__init__.py`，全文替换为：
```python
"""stockdata：tushare + ClickHouse 自包含数据访问层（按 task 逐步填充导出）。"""
from stockdata.config import settings
from stockdata.tushare_client import (
    convert_code_to_ts_code,
    convert_ts_code_to_code,
    get_pro_api,
    init_tushare,
)

__all__ = [
    "settings",
    "get_pro_api",
    "init_tushare",
    "convert_code_to_ts_code",
    "convert_ts_code_to_code",
]
```

- [ ] **Step 5: 运行测试确认通过**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 7 passed（原 2 + 新 5）。

- [ ] **Step 6: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/stockdata/tushare_client.py skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/scripts/test_stockdata.py
git commit -m "feat(stock-analysis): tushare_client.py 客户端 + 代码转换"
```

---

### Task 4: clickhouse_client.py —— ClickHouse 只读客户端

**Files:**
- Create: `skills/stock-analysis/stockdata/clickhouse_client.py`
- Modify: `skills/stock-analysis/stockdata/__init__.py`（追加导出）
- Test: `skills/stock-analysis/scripts/test_stockdata.py`（追加用例）

**Interfaces:**
- Consumes: `from stockdata.config import settings`。
- Produces:
  - `class ClickHouseClient`（构造参数均可选，缺省从 settings 取；属性 `client`、`database`；方法 `execute_query(query, parameters=None) -> pd.DataFrame`、`close()`）
  - `run_sql(sql: str, parameters=None) -> pd.DataFrame`（默认连接便捷函数）

- [ ] **Step 1: 追加失败测试**

在 `scripts/test_stockdata.py` 末尾追加：
```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 新增 2 用例 FAIL（`cannot import name 'ClickHouseClient'`）。

- [ ] **Step 3: 实现 clickhouse_client.py**

Create `skills/stock-analysis/stockdata/clickhouse_client.py`（移植 `ClickHouseDaoBase` 的 client + execute_query，丢弃写方法）：
```python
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
```

- [ ] **Step 4: 追加导出**

Modify `skills/stock-analysis/stockdata/__init__.py`，在 import 块追加：
```python
from stockdata.clickhouse_client import ClickHouseClient, run_sql
```
并在 `__all__` 列表追加 `"ClickHouseClient"`、`"run_sql"`。

- [ ] **Step 5: 运行测试确认通过**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 9 passed。

- [ ] **Step 6: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/stockdata/clickhouse_client.py skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/scripts/test_stockdata.py
git commit -m "feat(stock-analysis): clickhouse_client.py 只读客户端"
```

---

### Task 5: qfq.py —— 前复权查询（兼容股票/板块/指数）

**Files:**
- Create: `skills/stock-analysis/stockdata/qfq.py`
- Modify: `skills/stock-analysis/stockdata/__init__.py`（追加导出）
- Test: `skills/stock-analysis/scripts/test_stockdata.py`（追加用例）

**Interfaces:**
- Consumes: `from stockdata.clickhouse_client import ClickHouseClient`。
- Produces:
  - `query_qfq(stock_code, start_date=None, end_date=None, limit=None, order_desc=False, client=None) -> pd.DataFrame`
  - `query_latest_n_days(stock_code, n_days=500, client=None) -> pd.DataFrame`

- [ ] **Step 1: 追加失败测试**

在 `scripts/test_stockdata.py` 末尾追加：
```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 新增 2 用例 FAIL（`No module named 'stockdata.qfq'`）。

- [ ] **Step 3: 实现 qfq.py**

Create `skills/stock-analysis/stockdata/qfq.py`（移植 `StockDailyQfqViewDao` 读方法，返回 pandas，丢弃 polars 转换）：
```python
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
```

- [ ] **Step 4: 追加导出**

Modify `skills/stock-analysis/stockdata/__init__.py`，追加 import：
```python
from stockdata.qfq import query_latest_n_days, query_qfq
```
`__all__` 追加 `"query_qfq"`、`"query_latest_n_days"`。

- [ ] **Step 5: 运行测试确认通过**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 11 passed。

- [ ] **Step 6: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/stockdata/qfq.py skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/scripts/test_stockdata.py
git commit -m "feat(stock-analysis): qfq.py 前复权查询（股票/板块/指数路由）"
```

---

### Task 6: wide.py —— 宽表查询（qfq + MA + 黄白线 + BBI + KDJ）

**Files:**
- Create: `skills/stock-analysis/stockdata/wide.py`
- Modify: `skills/stock-analysis/stockdata/__init__.py`（追加导出）
- Test: `skills/stock-analysis/scripts/test_stockdata.py`（追加用例）

**Interfaces:**
- Consumes: `from stockdata.clickhouse_client import ClickHouseClient`。
- Produces:
  - `query_wide(stock_code, start_date, end_date, client=None) -> pd.DataFrame`
  - `query_wide_batch(stock_codes, start_date, end_date, client=None) -> pd.DataFrame`

- [ ] **Step 1: 追加失败测试**

在 `scripts/test_stockdata.py` 末尾追加：
```python
# ---- wide：空入参守卫 ----
def test_query_wide_batch_empty():
    from stockdata import query_wide_batch
    from datetime import date

    df = query_wide_batch([], date(2025, 1, 1), date(2025, 6, 1))
    assert df.empty
```

- [ ] **Step 2: 运行测试确认失败**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 新增 1 用例 FAIL（`cannot import name 'query_wide_batch'`）。

- [ ] **Step 3: 实现 wide.py**

Create `skills/stock-analysis/stockdata/wide.py`（移植 `StockWideTableDao.query_by_stock/_batch`，丢弃写方法）：
```python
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
```

- [ ] **Step 4: 追加导出**

Modify `skills/stock-analysis/stockdata/__init__.py`，追加 import：
```python
from stockdata.wide import query_wide, query_wide_batch
```
`__all__` 追加 `"query_wide"`、`"query_wide_batch"`。

- [ ] **Step 5: 运行测试确认通过**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 12 passed。

- [ ] **Step 6: 追加集成测试（有 ClickHouse 才跑）**

在 `scripts/test_stockdata.py` 末尾追加：
```python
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
```

> `@pytest.mark.integration` 仅为标记（便于 `pytest -m integration` 单独跑实连用例）；默认运行时该用例会执行，连不上则经 try/except `pytest.skip` 安全跳过——无需额外 hook 或 conftest。若担心未注册 marker 的 warning，可在 `skills/stock-analysis/pytest.ini` 加 `markers = integration: 需外部连接的集成测试`（可选）。

Run（默认：纯函数全过，集成用例 skip）：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py -v
```
Expected: 12 passed, 1 skipped（`test_integration_query_wide_columns`）。

- [ ] **Step 7: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/stockdata/wide.py skills/stock-analysis/stockdata/__init__.py skills/stock-analysis/scripts/test_stockdata.py
git commit -m "feat(stock-analysis): wide.py 宽表查询（qfq+黄白线+MA+BBI+KDJ）"
```

---

### Task 7: 新增 references/clickhouse-schema.md

**Files:**
- Create: `skills/stock-analysis/references/clickhouse-schema.md`

**Interfaces:** 无（纯文档，供阶段②选数与字段核对）。

- [ ] **Step 1: 创建文件**

Create `skills/stock-analysis/references/clickhouse-schema.md`：
````markdown
# ClickHouse 宽表与视图字段说明

> 通过 `stockdata` 包的 `query_wide()` / `query_qfq()` 查询。库名默认 `stock_analysis`（可由 `CLICKHOUSE_DATABASE` 覆盖）。

## stock_wide（宽表）—— 首选指标源

`query_wide(stock_code, start_date, end_date)` 一次返回：

| 字段 | 含义 |
|---|---|
| stock_code | 股票代码（6 位，如 600519） |
| trade_date | 交易日期（Date） |
| open_qfq / close_qfq / high_qfq / low_qfq | 前复权 OHLC |
| volume / amount | 成交量（手）/ 成交额（千元） |
| ma_5 / ma_10 / ma_20 / ma_60 | 均线 |
| bbi | BBI = (MA3+MA6+MA12+MA24)/4 |
| **yellow** | 黄线 = (MA14+MA28+MA57+MA114)/4 |
| **white** | 白线 = EMA(EMA(CLOSE,10),10) |
| kdj_k / kdj_d / kdj_j | KDJ |

黄白线由 indicator pipeline 的 `yellow_white` 插件预算后写入。批量查询用 `query_wide_batch(stock_codes, start, end)`。

## v_stock_daily_qfq（视图）—— 纯前复权价

`query_qfq(stock_code, start_date, end_date)` 返回：`stock_code, trade_date, close_qfq, open_qfq, high_qfq, low_qfq, volume, amount, adj_factor`。

**代码自动路由**：股票 → `v_stock_daily_qfq`；板块（后缀 `TDX`）→ `block_daily`；指数（前缀 `000`/`399` + `SH`/`SZ`）→ `index_daily`。

## 常见问题

- **某股票返回空**：新股/停牌/未入库；核对交易日历（tushare `trade_cal`）。
- **黄白线近期为空**：长周期 MA（MA114）需足够历史，已设 `min_periods=1` 降低空值。
- **字段名漂移**：以目标实例 `DESCRIBE TABLE stock_wide` 为准，同步更新 `stockdata/wide.py` 的 `_WIDE_COLUMNS` 与本文件。
````

- [ ] **Step 2: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/references/clickhouse-schema.md
git commit -m "docs(stock-analysis): 新增 clickhouse-schema.md 宽表/视图字段说明"
```

---

### Task 8: 更新 references/tushare-api-cheatsheet.md（取数路由）

**Files:**
- Modify: `skills/stock-analysis/references/tushare-api-cheatsheet.md`（顶部插入路由小节）

**Interfaces:** 无。

- [ ] **Step 1: 在文件第 3 行（首段 `> 通用调用` 行之后）插入路由小节**

用 Edit，将原：
```
> 通用调用：`pro.<api_name>(**params)` 返回 pandas.DataFrame。日期格式 `YYYYMMDD`。
```
替换为：
```
> 通用调用：`pro.<api_name>(**params)` 返回 pandas.DataFrame。日期格式 `YYYYMMDD`。

## 取数路由：tushare vs ClickHouse

| 数据 | 来源 | 调用 |
|---|---|---|
| 前复权价、MA、**黄白线（yellow/white）**、BBI、KDJ | **ClickHouse 宽表** | `from stockdata import query_wide`（一次查齐，见 `clickhouse-schema.md`） |
| 纯前复权价（股票/板块/指数） | ClickHouse 视图 | `from stockdata import query_qfq` |
| 原始日线/周月线、daily_basic、财务三表、fina_indicator、moneyflow、dividend、指数行情、stock_basic、trade_cal、ths/limit/top_list | **tushare** | `from stockdata import get_pro_api` |

> 优先用 ClickHouse 宽表（预算指标、一次取齐、不耗 tushare 积分）；宽表未覆盖的自定义指标可 tushare 拉数 + MyTT 现算。
```

- [ ] **Step 2: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/references/tushare-api-cheatsheet.md
git commit -m "docs(stock-analysis): cheatsheet 增加取数路由（tushare vs ClickHouse）"
```

---

### Task 9: 重写 references/analysis-examples.md（去 app.common，用 stockdata）

**Files:**
- Modify: `skills/stock-analysis/references/analysis-examples.md`（全文替换）

**Interfaces:** 无。

- [ ] **Step 1: 全文替换**

用 Write 覆盖 `skills/stock-analysis/references/analysis-examples.md`：
````markdown
# 分析示例

两个端到端示例，演示五阶段工作流。脚本用 `uv run --project <skill-dir> python tmp_xxx.py` 执行（`<skill-dir>` 即 `skills/stock-analysis` 的实际路径）。

## 示例 1：个股黄白线技术分析（贵州茅台 600519，近一年）

**阶段③ 拉数**（`tmp_fetch.py`）：

```python
from stockdata import query_wide
from datetime import date

df = query_wide('600519', date(2025, 1, 1), date(2025, 12, 31))  # 含 yellow/white/ma_*/close_qfq
df.to_parquet('tmp_maotai.parquet')
print(f'fetched {len(df)} rows')
```

**阶段④ 分析 + 出图**（`tmp_analyze.py`）：

```python
import sys, os
sys.path.insert(0, '<skill-dir>/scripts')
import pandas as pd
from plot import plot_price_volume, plot_indicator_overlay

df = pd.read_parquet('tmp_maotai.parquet').sort_values('trade_date')
close = df['close_qfq'].values
vol = df['volume'].values * 100  # 手→股

os.makedirs('docs/reports/assets', exist_ok=True)
plot_price_volume(df['trade_date'], close, vol, 'docs/reports/assets/maotai-1-pv.png', '茅台 价格与成交量')
plot_indicator_overlay(
    df['trade_date'], close,
    {'黄线': df['yellow'], '白线': df['white'], 'MA20': df['ma_20']},
    'docs/reports/assets/maotai-2-yw.png', '茅台 黄白线 + MA20',
)

ret = (close[-1] / close[0] - 1) * 100
print(f'区间涨跌幅: {ret:.2f}%  最新黄线={df["yellow"].iloc[-1]:.2f} 白线={df["white"].iloc[-1]:.2f}')
```

**阶段⑤ 报告**：套 `report-template.md`，输出 `docs/reports/2026-06-25-maotai-yellow-white.md`。

---

## 示例 2：板块横向对比（tushare 选股接口，近一季涨跌幅）

**阶段③ 拉数**（`tmp_fetch_sector.py`，原始数据走 tushare）：

```python
import time
from stockdata import get_pro_api
import pandas as pd

pro = get_pro_api()
members = pro.ths_member(ts_code='885538.SI')   # 同花顺成分股（需 2000 积分）
codes = members['code'].tolist()[:10]
rows = []
for c in codes:
    ts_code = c if '.' in c else c + '.SZ'
    d = pro.daily(ts_code=ts_code, start_date='20250301', end_date='20250601', adj='qfq')
    if len(d) >= 2:
        d = d.sort_values('trade_date')
        pct = (d['close'].iloc[-1] / d['close'].iloc[0] - 1) * 100
        rows.append({'code': ts_code, 'pct_chg': round(pct, 2)})
    time.sleep(1.5)  # 限流
pd.DataFrame(rows).to_parquet('tmp_sector.parquet')
```

**阶段④ 分析 + 出图**：

```python
import sys
sys.path.insert(0, '<skill-dir>/scripts')
import pandas as pd
from plot import plot_bar_compare

df = pd.read_parquet('tmp_sector.parquet')
plot_bar_compare(
    df['code'].tolist(), df['pct_chg'].tolist(),
    'docs/reports/assets/sector-1-bar.png', '成分股近一季涨跌幅(%)',
    xlabel='涨跌幅(%)', sort_desc=True,
)
print(df.sort_values('pct_chg', ascending=False).to_string(index=False))
```

**阶段⑤ 报告**：输出 `docs/reports/2026-06-25-sector-compare.md`，含对比柱状图与排名表。
````

- [ ] **Step 2: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/references/analysis-examples.md
git commit -m "docs(stock-analysis): 重写 analysis-examples 用 stockdata（去 app.common/sys.path）"
```

---

### Task 10: 重写 SKILL.md（双源策略 + 新执行命令）

**Files:**
- Modify: `skills/stock-analysis/SKILL.md`（全文替换）

**Interfaces:** 无（skill 入口文档）。

- [ ] **Step 1: 全文替换 SKILL.md**

用 Write 覆盖 `skills/stock-analysis/SKILL.md`：
````markdown
---
name: stock-analysis
description: A股市场数据分析助手。通过 tushare API 与 ClickHouse 宽表拉取数据，完成数据分析、数据挖掘，输出 markdown（默认）或 html 报告。触发场景：A股/股票/指数/板块/概念分析、个股技术分析、财务分析、资金流向分析、板块横向对比、行业排名、选股筛选、行情数据挖掘、tushare 数据查询与可视化报告。
license: MIT
---

# A股市场数据分析 skill

通过 tushare API（原始行情/财务）与 ClickHouse 宽表（前复权价、黄白线、MA、BBI、KDJ 等预算指标）拉取 A 股市场数据，完成数据分析与数据挖掘，最终以 markdown（默认）或 html 报告输出。

本 skill **自包含**：自带 `stockdata` 包封装 tushare 客户端与 ClickHouse 只读查询层，不依赖任何外部项目模块。

## 前置依赖（必须遵守）

1. **安装**（首次）：在 skill 目录执行一次 `uv sync`，安装依赖与 `stockdata` 本包。
   ```bash
   cd <skill-dir>   # skills/stock-analysis 实际路径
   uv sync
   ```
2. **配置**（env 优先、`.env` 回退）：
   - `TUSHARE_TOKEN` — tushare API token（注册获取）
   - `CLICKHOUSE_HOST/PORT/USER/PASSWORD/DATABASE` — 一个已装载数据的 ClickHouse 实例（含 `stock_wide` / `v_stock_daily_qfq` 等表）

   缺 token 时 `get_pro_api()` 抛 `ValueError`；CH 不可达时查询抛连接错误，按提示在 env / `skills/stock-analysis/.env` 配置。
3. **运行**：所有脚本用 `uv run --project <skill-dir> python <脚本>` 执行（任意目录均可）。直接 import：
   ```python
   from stockdata import get_pro_api, convert_code_to_ts_code, query_wide, query_qfq
   ```
   无需 sys.path hack。
4. **数据源路由**：
   - **ClickHouse 宽表**（`query_wide()`）：前复权价、MA、**黄白线（yellow/white）**、BBI、KDJ —— 一次查齐，优先用（见 `references/clickhouse-schema.md`）。
   - **tushare**（`get_pro_api()`）：原始日线/周月线、daily_basic、财务三表、fina_indicator、moneyflow、dividend、指数、stock_basic、trade_cal、ths/limit/top_list 等（见 `references/tushare-api-cheatsheet.md`）。
   - **MyTT**：宽表未覆盖的自定义指标可现算（fallback）。
5. **限流**（tushare）：循环调用每次 `time.sleep(1.5)`（≤50 次/分钟）；遇 `too many requests` / `每分钟最多访问该接口50次` / timeout / connection，按指数退避重试（base 10s，最多 3 次，限流时至少等 60s）。
6. **代码格式**：6 位代码用 `convert_code_to_ts_code('600519')` 转 `600519.SH`，不要手动拼后缀。
7. **单位**：tushare `vol` 单位为"手"（×100=股），`amount` 单位为"千元"（×1000=元）；ClickHouse 宽表 `volume`/`amount` 同口径，分析时注意换算。

## 五阶段工作流

### 阶段 ① 需求澄清

若用户需求已明确则跳过；否则用 **AskUserQuestion** 一次性澄清：

- **分析对象**：单只个股 / 多只个股 / 板块或行业 / 概念 / 全市场
- **时间范围**：起止日期或相对区间（如"近一年"）
- **市场/板块/行业**：沪深主板、创业板、科创板、北交所；申万行业；概念板块
- **分析目的**：趋势判断 / 估值评估 / 横向对比 / 资金流向 / 财务画像 / 选股筛选
- **输出格式**：markdown（默认）/ html

### 阶段 ② 确定数据范围 + 选接口

1. 指标类（前复权 / 黄白线 / MA / BBI / KDJ）→ `query_wide()`（见 `references/clickhouse-schema.md`）。
2. 原始行情 / 财务 / 资金流 / 指数 → 打开 `references/tushare-api-cheatsheet.md` 选接口。
3. 速查表未覆盖的冷门接口：用 **WebSearch / WebFetch** 查官方文档 `https://tushare.pro/document/2`，记录参数、字段、积分要求；核对积分，不足时给替代接口建议。

### 阶段 ③ 拉取数据

写临时 Python 脚本（放系统临时目录或 `<skill-dir>/tmp/`，分析完即弃），把原始数据存临时 parquet 供阶段④：

```python
from stockdata import query_wide
from datetime import date

df = query_wide('600519', date(2025, 1, 1), date(2025, 12, 31))  # 含 close_qfq/yellow/white/ma_*/kdj_*
df.to_parquet('tmp_maotai.parquet')
```

运行：`uv run --project <skill-dir> python tmp_fetch.py`。

### 阶段 ④ 数据分析

用 pandas 读临时数据，按分析目的执行：描述统计 / 技术分析（黄白线、MA、MACD、RSI、KDJ）/ 横向对比 / 相关性 / 财务分析 / 资金流向。调用 `scripts/plot.py` 生成 PNG 到 `${SA_REPORTS_DIR:-docs/reports}/assets/`。参考 `references/analysis-examples.md`。

### 阶段 ⑤ 生成报告

套用 `references/report-template.md` 骨架。文件命名 `${SA_REPORTS_DIR:-docs/reports}/YYYY-MM-DD-<topic>.md`（`<topic>` 用 kebab-case）；图表存 `${SA_REPORTS_DIR:-docs/reports}/assets/<同名>-<seq>.png`，md 中相对路径引用。用户选 html 时，运行：

```
uv run --project <skill-dir> python <skill-dir>/scripts/render_report.py <file>.md
```

（首次使用 html 前若缺库：`uv pip install markdown`——已含于本包依赖。）

## 边界（不做）

策略回测、量化交易信号、数据入库、实时行情推送、机器学习选股/预测模型、plotly 交互图、ClickHouse 写入。
````

- [ ] **Step 2: Commit**

```bash
cd D:/git/copilot-skills
git add skills/stock-analysis/SKILL.md
git commit -m "docs(stock-analysis): 重写 SKILL.md 双源策略 + 自包含执行命令"
```

---

### Task 11: 全量回归与独立化验证

**Files:** 无新增/修改（验证 + 清理）。

**Interfaces:** 无。

- [ ] **Step 1: 跑全部单元测试**

Run：
```bash
cd skills/stock-analysis && uv run pytest scripts/test_stockdata.py scripts/test_plot.py scripts/test_render_report.py -v
```
Expected: plot/render 原有测试全过；stockdata 12 passed, 1 skipped（集成用例）。

- [ ] **Step 2: 确认零 `import app.common` 残留**

Run（仓库根）：
```bash
cd D:/git/copilot-skills && grep -rn "app\.common\|app\.domain\|sys\.path\.insert(0, '\.')" skills/stock-analysis/ --include="*.py" --include="*.md" || echo "无残留"
```
Expected: `无残留`。

- [ ] **Step 3: 确认零绝对路径残留**

Run：
```bash
cd D:/git/copilot-skills && grep -rn "PyCharmProjects" skills/stock-analysis/ || echo "无绝对路径"
```
Expected: `无绝对路径`。

- [ ] **Step 4: 干净环境冒烟（模拟"任意目录"）**

Run（在仓库根，不进 skill 目录）：
```bash
cd D:/git/copilot-skills && uv run --project skills/stock-analysis python -c "from stockdata import query_wide, get_pro_api, convert_code_to_ts_code; print(convert_code_to_ts_code('600519')); print('imports ok')"
```
Expected: 打印 `600519.SH` 与 `imports ok`（证明从仓库根也能 import stockdata，即自包含）。

- [ ] **Step 5: 实连冒烟（可选，需配置）**

若本机有可达 ClickHouse + `.env`，在 `skills/stock-analysis/` 放 `.env`（含 `TUSHARE_TOKEN` 与 `CLICKHOUSE_*`），运行：
```bash
cd D:/git/copilot-skills && uv run --project skills/stock-analysis python -c "from stockdata import query_wide; from datetime import date; print(query_wide('600519', date(2025,6,1), date(2025,6,20)).head())"
```
Expected: 打印含 `yellow`/`white`/`close_qfq` 列的前几行。若不可达，记录到验证清单，不阻塞合入。

- [ ] **Step 6: 终态提交（如有清理）**

若 Step 2/3 发现残留并修复，提交修复；否则无新提交。
```bash
cd D:/git/copilot-skills
git status --short skills/stock-analysis/
# 若有改动：
git add skills/stock-analysis && git commit -m "chore(stock-analysis): 独立化回归清理"
```

---

## 实现期需核实项（对照 spec）

1. `get_pro_api()` / `convert_code_to_ts_code()` 行为与 `tushare_config.py` 一致（Task 3 已逐行移植 + 测试覆盖）。
2. `execute_query` 的查询 settings（`allow_experimental_analyzer=0` 等）原样移植（Task 4）。
3. 宽表实际字段以目标 CH `DESCRIBE TABLE stock_wide` 为准；若漂移改 `wide.py` 的 `_WIDE_COLUMNS`（Task 6 + schema 文档已注明）。
4. `MyTT` 包名在 Task 1 Step 4 验证；不符则改 pyproject。
5. uv 自引用在 Task 1 Step 3 + Task 11 Step 4 双重验证（`uv run --project` 能 `import stockdata`）。
