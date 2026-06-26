# Tushare 常用接口速查表

> 默认查本表；未覆盖的冷门接口用 WebSearch/WebFetch 查官方文档 https://tushare.pro/document/2 。
> **积分要求以官方为准**——本表数值供参考，实现阶段拉数前如遇权限错误以官方最新说明核对。
> 通用调用：`pro.<api_name>(**params)` 返回 pandas.DataFrame。日期格式 `YYYYMMDD`。

## 取数路由：tushare vs ClickHouse

| 数据 | 来源 | 调用 |
|---|---|---|
| 前复权价、MA、**黄白线（yellow/white）**、BBI、KDJ | **ClickHouse 宽表** | `from stockdata import query_wide`（一次查齐，见 `clickhouse-schema.md`） |
| 纯前复权价（股票/板块/指数） | ClickHouse 视图 | `from stockdata import query_qfq` |
| 原始日线/周月线、daily_basic、财务三表、fina_indicator、moneyflow、dividend、指数行情、stock_basic、trade_cal、ths/limit/top_list | **tushare** | `from stockdata import get_pro_api` |

> 优先用 ClickHouse 宽表（预算指标、一次取齐、不耗 tushare 积分）；宽表未覆盖的自定义指标可 tushare 拉数 + MyTT 现算。

## 积分等级说明（核对自官方 doc_id=108 / 290）

| 积分等级 | 每分钟频次 | 说明 |
|---|---|---|
| 120 分以上（注册+完善信息即得） | 有限（低频） | 基础行情/财务/基础信息接口 |
| 2000 分以上 | 200 次/分钟 | 含同花顺、涨跌停、龙虎榜等特色数据 |
| 5000 分以上 | 500 次/分钟 | 常规数据基本无上限 |

免费获取积分：注册 100 + 完善信息 20 = 120；高校师生可申请 2000/5000。

## 行情类

### daily —— A股日线行情
- 参数：`ts_code`(可选) / `trade_date`(可选) / `start_date` / `end_date` / `adj`(qfq前复权/hfq后复权/None)
- 字段：`ts_code` `trade_date` `open` `high` `low` `close` `pre_close` `change` `pct_chg` `vol`(手) `amount`(千元)
- 积分：120
- 示例：`pro.daily(ts_code='600519.SH', start_date='20250101', end_date='20251231', adj='qfq')`

### weekly / monthly —— 周线 / 月线
- 参数与字段同 daily，按周/月聚合
- 积分：120

### daily_basic —— 每日指标（PE/PB/换手率/量比）
- 参数：`ts_code` / `trade_date` / `start_date` / `end_date`
- 字段：`ts_code` `trade_date` `turnover_rate`(换手率%) `turnover_rate_f` `volume_ratio`(量比) `pe` `pe_ttm` `pb` `ps` `ps_ttm` `dv_ratio`(股息率) `total_mv`(总市值) `circ_mv`(流通市值)
- 积分：120

### adj_factor —— 复权因子
- 参数：`ts_code` / `trade_date` / `start_date` / `end_date`
- 字段：`ts_code` `trade_date` `adj_factor`
- 积分：120

### moneyflow —— 个股资金流向
- 参数：`ts_code` / `trade_date` / `start_date` / `end_date`
- 字段：`ts_code` `trade_date` `buy_sm_amount`(小单买入) `sell_sm_amount` `buy_md_amount`(中单) `sell_md_amount` `buy_lg_amount`(大单) `sell_lg_amount` `buy_elg_amount`(特大单) `sell_elg_amount` `net_mf_amount`(净流入)
- 积分：120

### top_list —— 龙虎榜每日明细（特色数据）
- 参数：`trade_date` / `ts_code`
- 字段：`trade_date` `ts_code` `name` `close` `pct_chg` `amount` `net_amount` `buy_amount` `sell_amount` `reason`
- 积分：2000

## 基础信息类

### stock_basic —— 股票列表
- 参数：`list_status`(L上市/D退市/P暂停) / `exchange`(SSE/SZSE/BSE)
- 字段：`ts_code` `symbol` `name` `area` `industry` `market`(主板/创业板/科创板) `list_date`
- 积分：120

### trade_cal —— 交易日历
- 参数：`exchange`(SSE/SZSE) / `start_date` / `end_date` / `is_open`(1交易日)
- 字段：`exchange` `cal_date` `is_open` `pretrade_date`
- 积分：120

### namechange —— 股票曾用名
- 参数：`ts_code` / `start_date` / `end_date`
- 字段：`ts_code` `name` `start_date` `end_date` `change_reason`
- 积分：120

## 财务类

### income —— 利润表
- 参数：`ts_code` / `period`(报告期 YYYYMMDD，如 20251231) / `start_date` / `end_date`
- 字段：`ts_code` `ann_date` `f_ann_date` `end_date`(报告期) `revenue`(营业收入) `operate_profit`(营业利润) `n_income`(净利润) `n_income_attr_p`(归母净利润) `total_share`
- 积分：120

### balancesheet —— 资产负债表
- 参数：同 income
- 字段：`ts_code` `end_date` `total_assets`(总资产) `total_liab`(总负债) `total_hldr_eqy_exc_min_int`(归母股东权益) `total_cur_assets` `total_cur_liab`
- 积分：120

### cashflow —— 现金流量表
- 参数：同 income
- 字段：`ts_code` `end_date` `n_cashflow_act`(经营活动现金流) `n_cash_flows_fnc_act`(筹资) `n_cash_flows_inv_act`(投资) `free_cashflow`
- 积分：120

### fina_indicator —— 财务指标
- 参数：`ts_code` / `period` / `start_date` / `end_date`
- 字段：`ts_code` `end_date` `eps` `dt_eps` `roe`(%) `roe_waa` `grossprofit_margin`(毛利率%) `netprofit_margin`(净利率%) `debt_to_assets`(资产负债率%) `current_ratio` `quick_ratio`
- 积分：120（基础字段）/ 部分扩展字段需 2000

### dividend —— 分红送股
- 参数：`ts_code` / `ann_date` / `end_date`(报告期) / `start_date` / `end_date`
- 字段：`ts_code` `end_date` `ann_date` `div_proc` `stk_div`(送股) `cash_div`(现金分红税前) `cash_div_tax` `record_date` `ex_date` `pay_date`
- 积分：120

## 指数与板块类

### index_daily —— 指数日线
- 参数：`ts_code`(如 000001.SH 上证指数/399001.SZ 深证成指/000300.SH 沪深300) / `trade_date` / `start_date` / `end_date`
- 字段：`ts_code` `trade_date` `close` `open` `high` `low` `pre_close` `change` `pct_chg` `vol` `amount`
- 积分：120

### index_basic —— 指数基本信息
- 参数：`market`(SSE/SZSE/CSCI/CSI等) / `ts_code`
- 字段：`ts_code` `name` `fullname` `market` `category` `list_date`
- 积分：120

### ths_index —— 同花顺概念/行业板块（特色数据）
- 参数：`ts_code`(如 885538.SI)
- 字段：`ts_code` `name` `count` `type`(N概念/I行业) `exchange`
- 积分：2000
- 相关：`ths_daily`(板块行情)、`ths_member`(板块成分股) 同样 2000 分

### limit_list —— 涨跌停统计（特色数据）
- 参数：`trade_date` / `ts_code` / `limit_status`(U涨停/D跌停/Z炸板) / `start_date` / `end_date`
- 字段：`trade_date` `ts_code` `name` `close` `pct_chg` `amp` `fc_ratio`(封成比) `fl_ratio` `fd_amount` `first_time` `last_time` `open_times` `limit_status`
- 积分：2000

## 常见错误对照

| 报错关键词 | 原因 | 处理 |
|---|---|---|
| `每分钟最多访问该接口50次` / `too many requests` | 限流 | sleep 60s 后重试，降低调用频率 |
| `抱歉，您每天最多访问该接口 0 次` / `权限` / `积分` | 积分不足 | 核对本表积分，换等价低积分接口或提示用户提升积分（ths_index/limit_list/top_list 需 2000） |
| `token` 相关 | token 无效 | 检查 `.env` 的 TUSHARE_TOKEN |
| 空数据 | 非交易日/停牌/新股 | 核对交易日历，标注数据缺失 |
