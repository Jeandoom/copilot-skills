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
