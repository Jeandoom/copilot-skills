# stock-analysis skill 独立化设计规格

## 概述

`stock-analysis` skill 当前与宿主项目 `E:\PyCharmProjects\stock-analysis` 深度耦合：强依赖其 `app.common.config.tushare_config` 模块获取 tushare 客户端、依赖宿主 `.env`、假设在宿主根目录执行、输出到宿主 `docs/reports/`。这导致 skill 无法分发到其他环境。

本设计将 skill 改造为**完全自包含**：自带 `stockdata` 包封装 tushare 客户端 + ClickHouse 只读查询层，配置全部走 env/.env，去除一切 `import app.common.*`。改造后 skill 可在任意目录 `uv run` 运行，仅需外部配置 `TUSHARE_TOKEN` 与一个已装载数据的 ClickHouse 实例。

同时调整**数据源策略**：前复权价格、黄白线（yellow/white）、MA、BBI、KDJ 等预算指标改从 ClickHouse `stock_wide` 宽表查询（而非 tushare 拉原始价 + MyTT 现算）；tushare 仍负责原始行情、财务、资金流、指数等基础数据。

## 背景与依赖审计

### 既有耦合点

| 类别 | 耦合点 | 来源 |
|---|---|---|
| 模块（致命） | `from app.common.config.tushare_config import get_pro_api, convert_code_to_ts_code` | SKILL.md、analysis-examples.md |
| token | `settings.TUSHARE_TOKEN`（宿主 pydantic-settings） | tushare_config.py |
| CWD 假设 | `sys.path.insert(0, '.')` + 宿主根目录执行 | SKILL.md、examples |
| 输出目录 | `docs/reports/`、`docs/reports/assets/`（宿主布局） | SKILL.md、examples、template |
| 依赖管理 | tushare/matplotlib/MyTT 由宿主 `pyproject.toml` + uv 管理 | SKILL.md |

### 宿主项目数据层结构（移植来源）

- `app/common/setting.py` — pydantic-settings `BaseSettings`，从 `.env`/env 加载 `TUSHARE_TOKEN` 与 `CLICKHOUSE_HOST/PORT/USER/PASSWORD/DATABASE/...`。**关键**：配置层已全部 env 驱动。
- `app/common/config/tushare_config.py` — `get_pro_api()`（懒加载 ts.pro_api 单例）+ `convert_code_to_ts_code()`（6 位 → .SH/.SZ）。
- `app/common/dao/base/clickhouse_dao.py` — `ClickHouseDaoBase`：clickhouse-connect 客户端工厂 + `execute_query()` 返回 pandas。
- `app/domain/daily_qfq/stock_daily_qfq_view_dao.py` — 查 `v_stock_daily_qfq` 视图，兼容股票/板块/指数，返回 polars。
- `app/domain/indicator/stock_wide_table_dao.py` — 查 `stock_wide` 宽表：`query_by_stock()` 一次返回 qfq 价格 + ma_5/10/20/60 + **yellow/white（黄白线）** + bbi + kdj_k/d/j + volume/amount，返回 pandas。

### 已自包含的部分（无需改动）

`scripts/plot.py`、`scripts/render_report.py`、`scripts/test_plot.py`、`scripts/test_render_report.py` 仅依赖 matplotlib/markdown/numpy/pandas，无 `app.common` 引用。

## 目标与非目标

### 目标

- 去除所有 `import app.common.*`，skill 代码完全自包含。
- 自带 `stockdata` 包：tushare 客户端 + ClickHouse 只读查询层（qfq + 宽表）。
- 配置全部走 env/.env（pydantic-settings），原项目 `.env` 已含所需 key → **零回归**。
- 指标数据（qfq/黄白线/MA/BBI/KDJ）改从 ClickHouse 宽表查。
- 任意目录可 `uv run --project <skill-dir> python <脚本>` 执行。

### 非目标

- 不做适配器降级（不检测/不回退到宿主 `app.common.config.tushare_config`）。
- 不打包 ClickHouse 写入/建表/删数据路径（skill 只读分析）。
- 不自带 ClickHouse 服务或数据——仍需外部可达的、已装载数据的 CH 实例（这是配置依赖，非代码耦合）。
- 不改五阶段工作流的整体结构（需求澄清→选接口→拉数→分析→报告）。

## 架构

### 双数据源模型

```
                ┌─────────────────────────────────────────┐
                │           stockdata 包（自带）            │
   env/.env ──▶ │  config.Settings (pydantic-settings)     │
   TUSHARE_TOKEN│     │                │                    │
   CLICKHOUSE_* │     ▼                ▼                    │
                │  tushare_client   clickhouse_client       │
                │  get_pro_api()    run_sql()/client        │
                │  convert_code_       │                    │
                │  to_ts_code()        ├─▶ qfq.query_qfq()  │
                │                      └─▶ wide.query_wide()│
                └──────────┬──────────────┬─────────────────┘
                           │              │
                  ┌────────▼───┐   ┌──────▼────────┐
                  │  tushare   │   │   ClickHouse   │
                  │  API       │   │ stock_wide /   │
                  │ (原始行情/  │   │ v_stock_       │
                  │  财务/资金) │   │ daily_qfq      │
                  └────────────┘   └────────────────┘
```

- **tushare 源**：日线/周月线、daily_basic、财务三表、fina_indicator、moneyflow、dividend、index_daily、stock_basic、trade_cal、ths/limit/top_list 等（见 cheatsheet）。
- **ClickHouse 源**：`stock_wide`（qfq + MA + 黄白线 + BBI + KDJ，一次查齐）、`v_stock_daily_qfq`（纯前复权价，兼容板块/指数）。
- **MyTT**：保留为 fallback——宽表未覆盖的自定义指标可现算。

### 文件布局

```
skills/stock-analysis/
├── SKILL.md                          # 重写：双源策略 + 新执行命令 + 去掉 app.common
├── pyproject.toml                    # 声明依赖 + 本包 stockdata
├── stockdata/
│   ├── __init__.py                   # 导出公共 API
│   ├── config.py                     # pydantic-settings Settings
│   ├── tushare_client.py             # 移植自 tushare_config.py
│   ├── clickhouse_client.py          # 移植 ClickHouseDaoBase 只读子集
│   ├── qfq.py                        # 移植 StockDailyQfqViewDao 读方法
│   └── wide.py                       # 移植 StockWideTableDao 读方法
├── references/
│   ├── tushare-api-cheatsheet.md     # 更新：标注 tushare vs ClickHouse 取数
│   ├── clickhouse-schema.md          # 新增：宽表/视图字段说明
│   ├── analysis-examples.md          # 重写示例
│   └── report-template.md            # 不变
└── scripts/
    ├── plot.py                       # 不动
    ├── render_report.py              # 不动
    ├── test_plot.py                  # 不动
    ├── test_render_report.py         # 不动
    └── test_stockdata.py             # 新增：冒烟测试
```

## 组件设计

### `stockdata/config.py`

pydantic-settings `Settings`，从 env / `.env`（CWD）加载。仅保留 skill 所需 key：

| 字段 | 默认值 | 说明 |
|---|---|---|
| `TUSHARE_TOKEN` | `""` | tushare API token |
| `CLICKHOUSE_HOST` | `localhost` | CH 主机 |
| `CLICKHOUSE_PORT` | `8123` | CH HTTP 端口 |
| `CLICKHOUSE_USER` | `default` | CH 用户 |
| `CLICKHOUSE_PASSWORD` | `""` | CH 密码 |
| `CLICKHOUSE_DATABASE` | `stock_analysis` | CH 库名 |
| `CLICKHOUSE_CONNECT_TIMEOUT` | `10` | 连接超时（秒） |
| `CLICKHOUSE_SEND_RECEIVE_TIMEOUT` | `300` | 查询超时（秒） |
| `CLICKHOUSE_SECURE` | `False` | 是否 HTTPS |

提供模块级单例 `settings`。env 变量名与宿主一致 → 原 `.env` 直接复用。

### `stockdata/tushare_client.py`

移植 `tushare_config.py`：

- `get_pro_api() -> ts.pro_api`：懒加载单例；从 `settings.TUSHARE_TOKEN` 读 token，`ts.set_token()` + `ts.pro_api()`；token 缺失抛 `ValueError`（附配置指引）。
- `convert_code_to_ts_code(code) -> str`：6 位 → `.SH`（6 开头）/ `.SZ`（0/3 开头）；已是 ts_code 则原样返回。
- `convert_ts_code_to_code(ts_code) -> str`：反向转换。

### `stockdata/clickhouse_client.py`

移植 `ClickHouseDaoBase` 的**只读子集**，env 驱动：

- 构造从 `settings` 读连接参数（可被显式入参覆盖）。
- `client` 属性：clickhouse-connect `get_client()` 懒加载。
- `execute_query(query, parameters=None) -> pd.DataFrame`：含既有查询 settings（max_memory_usage / join_algorithm / max_threads / allow_experimental_analyzer=0 等）。
- `close()`。
- **不移植**：`execute`（写）、`execute_delete`、`insert_dataframe`、`__del__`。

提供模块级 `run_sql(sql) -> pd.DataFrame` 便捷函数（用默认连接）。

### `stockdata/qfq.py`

移植 `StockDailyQfqViewDao` 读方法，**返回 pandas**（丢弃 polars 转换层）：

- `query_qfq(stock_code, start_date=None, end_date=None, limit=None, order_desc=False) -> pd.DataFrame`
- `query_latest_n_days(stock_code, n_days=500) -> pd.DataFrame`
- `query_before_date(stock_code, before_date, limit=500) -> pd.DataFrame`
- 保留 `_detect_code_type` / `_normalize_code` / `_resolve_source`（股票/板块/指数自动路由）。
- 查询列：`stock_code, trade_date, close_qfq, open_qfq, high_qfq, low_qfq, volume, amount, adj_factor`。

### `stockdata/wide.py`

移植 `StockWideTableDao` 读方法：

- `query_wide(stock_code, start_date, end_date) -> pd.DataFrame`：返回 qfq 价格 + ma_5/10/20/60 + yellow/white + bbi + kdj_k/d/j + volume/amount。
- `query_wide_batch(stock_codes, start_date, end_date) -> pd.DataFrame`：批量。
- **不移植**：`create_table_if_not_exists` / `upsert` / `_sync_schema_with_dataframe` / `delete_*` / `has_data_for_date`。

### `stockdata/__init__.py`

导出：`get_pro_api`、`convert_code_to_ts_code`、`convert_ts_code_to_code`、`query_qfq`、`query_wide`、`query_wide_batch`、`run_sql`、`settings`。

### `pyproject.toml`

- `[project] name = "stockdata"`，使本包可被 `uv sync` 安装为可导入包。
- 依赖：`tushare`、`pandas`、`numpy`、`matplotlib`、`python-dotenv`、`pydantic-settings`、`clickhouse-connect`、`markdown`、`pyarrow`、`MyTT`、`loguru`。
- Python 版本：`>=3.10`（源码用 `str | None` 联合类型）。
- `[build-system]`：hatchling 或 uv 默认；源码平铺布局（`stockdata/` 在项目根）。

## SKILL.md 改写要点

1. **前置依赖**：删除 `app.common.config.tushare_config` 引用与 `sys.path.insert(0, '.')`；改为 `from stockdata import get_pro_api, convert_code_to_ts_code, query_wide, query_qfq`。
2. **运行环境**：`uv run --project <skill-dir> python <脚本>`；首次 `cd <skill-dir> && uv sync`。
3. **新增双源说明**：指标（qfq/黄白线/MA/BBI/KDJ）走 `query_wide()`；原始行情/财务/资金流走 tushare。
4. **token/CH 配置**：env 优先、`.env` 回退；列出所需 key；缺 token/CH 不可达时给配置指引。
5. **输出目录**：默认 `./docs/reports/`（相对 CWD），可 `SA_REPORTS_DIR` 覆盖。
6. **限流/重试**：保留既有规则文档（tushare 调用每次 sleep 1.5s，指数退避）。

## references 改写要点

- **tushare-api-cheatsheet.md**：顶部加"取数路由"小节——哪些数据走 tushare、哪些走 ClickHouse 宽表；其余接口表不变。
- **clickhouse-schema.md（新增）**：`stock_wide` 字段表（含 yellow/white/bbi/kdj 来源说明）、`v_stock_daily_qfq` 字段、板块/指数代码路由规则、黄白线公式（白=EMA(EMA(C,10),10)，黄=(MA14+28+57+114)/4）。
- **analysis-examples.md**：示例改为 `from stockdata import query_wide`；去掉 `sys.path.insert` 与 `app.common` import；黄白线示例用宽表数据而非 MyTT 现算。

## 数据流（以黄白线分析为例）

1. 阶段③：`df = query_wide('600519', '2025-01-01', '2025-12-31')` → 含 close_qfq/yellow/white/ma_*/kdj_*。`df.to_parquet('tmp.parquet')`。
2. 阶段④：pandas 读 parquet；`plot_indicator_overlay(trade_date, close_qfq, {'黄线':yellow,'白线':white}, out, ...)` 生成 PNG。
3. 阶段⑤：套 report-template，输出 `docs/reports/2026-06-25-maotai-yellow-white.md`；可选 `uv run --project <skill-dir> python scripts/render_report.py <md>` 转 html。

## 关键设计决策

| 决策 | 取值 | 理由 |
|---|---|---|
| 独立形态 | 完全自包含（方案 A） | 用户选定；彻底脱离宿主 |
| 依赖执行模型 | pyproject.toml + `uv sync` | 单一依赖来源、可锁版本、标准 |
| ClickHouse 层 | 全量打包只读子集 | `query_wide()` 一次给齐 qfq+黄白线；开箱即用 |
| 数据源 | 双源：tushare + ClickHouse；MyTT 作 fallback | 预算指标走 CH，原始数据走 tushare |
| 配置 | pydantic-settings，env 优先 / `.env` 回退 | 12-factor；env 名与宿主一致 → 零回归 |
| 返回类型 | 统一 pandas | analysis 脚本与 plot.py 均用 pandas；丢弃 polars 层 |
| 向后兼容 | 完全移除 `import app.common.*` | 契合"彻底脱离"；原项目仍可用（.env 已配） |
| 输出目录 | 默认 `./docs/reports/`，`SA_REPORTS_DIR` 可覆盖 | 不绑定宿主目录 |

## 运行前提（配置依赖）

skill 自包含后仍需外部配置（均走 env/.env）：

- `TUSHARE_TOKEN` — tushare API 凭证。
- `CLICKHOUSE_HOST/PORT/USER/PASSWORD/DATABASE` — 指向已装载数据的 ClickHouse 实例（含 `stock_wide` / `v_stock_daily_qfq` / `block_daily` / `index_daily` 等表）。

> 这是配置依赖（类似数据库连接串），非代码耦合。skill 不再 `import` 任何宿主模块。

## 测试策略

- **`scripts/test_stockdata.py`**：
  - `convert_code_to_ts_code` 纯函数：6→.SH/.SZ、已是 ts_code、非常规代码。
  - `config.Settings`：env 覆盖默认值。
  - CH/tushare 查询：用 `pytest.mark.integration` + `importorskip`，无连接时跳过；有连接时冒烟（`query_wide('600519', 近 5 日)` 非空、列含 yellow/white）。
- **既有 plot/render 测试**不动。
- **手验清单**（实现后）：在空目录配 `.env` → `uv sync` → 跑示例脚本 → 生成报告。

## 边界情况

| 场景 | 处理 |
|---|---|
| 缺 `TUSHARE_TOKEN` | `get_pro_api()` 抛 ValueError，附配置指引 |
| ClickHouse 不可达 | `query_wide/qfq` 抛连接错误；SKILL.md 引导检查 `CLICKHOUSE_*` |
| 宽表无某股票/日期数据 | 返回空 DataFrame；cheatsheet 标注可能原因（新股/停牌/未入库） |
| 板块/指数代码 | `query_qfq` 保留自动路由（block_daily / index_daily 表） |
| 宽表未覆盖的自定义指标 | fallback 到 tushare 拉数 + MyTT 现算 |
| 原 stock-analysis 项目复用 | `.env` 已含 token + CH 配置 → 直接可用，无回归 |

## 实现期需核实项

1. **`get_pro_api()` / `convert_code_to_ts_code()` 行为对照**：逐行比对 `tushare_config.py`，确认 token 读取、异常文案、ts_code 后缀规则一致。
2. **`ClickHouseDaoBase.execute_query` 的查询 settings**：原样移植 `max_memory_usage` / `join_algorithm` / `allow_experimental_analyzer=0` 等（影响大查询稳定性）。
3. **宽表实际字段**：以目标 CH 实例 `DESCRIBE TABLE stock_wide` 为准，确认 yellow/white/bbi/kdj 列存在；若字段名漂移，更新 `wide.py` SELECT 与 `clickhouse-schema.md`。
4. **`MyTT` 包名**：确认 PyPI 包名（`MyTT` / `mytt`）与 import 路径（`from MyTT import MA, MACD, RSI`）。
5. **uv 项目自引用**：验证 `uv run --project <skill-dir> python <外部脚本>` 能 `import stockdata`（pyproject 声明本包 + `uv sync` 安装到 .venv）；若不行，改用 src-layout 或 `tool.uv.package` 配置。

## 不在本设计范围

- tushare/ClickHouse 写入、数据入库、定时任务（skill 边界明确为只读分析）。
- 策略回测、量化信号、实时行情、ML 选股（既有边界）。
- ClickHouse schema 迁移/建表脚本（归 stock-analysis 宿主项目）。
