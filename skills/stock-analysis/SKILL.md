---
name: stock-analysis
description: A股市场数据分析助手。根据用户要求通过 tushare API 拉取数据并完成数据分析、数据挖掘，输出 markdown（默认）或 html 报告。触发场景：A股/股票/指数/板块/概念分析、个股技术分析、财务分析、资金流向分析、板块横向对比、行业排名、选股筛选、行情数据挖掘、tushare 数据查询与可视化报告。
license: MIT
---

# A股市场数据分析 skill

通过 tushare API 拉取 A 股市场数据，完成数据分析与数据挖掘，最终以 markdown（默认）或 html 报告输出。

## 前置依赖（必须遵守）

1. **运行环境**：所有 Python 脚本一律用 `uv run python <脚本>` 在 stock-analysis 项目根目录执行（即包含 `app/common/config/tushare_config.py` 的项目；项目用 uv 管理依赖，系统 python 缺 tushare/matplotlib）。
2. **复用 tushare 客户端**：拉数脚本开头必须：
   ```python
   import sys; sys.path.insert(0, '.')
   from app.common.config.tushare_config import get_pro_api, convert_code_to_ts_code
   pro = get_pro_api()
   ```
   **禁止**自行 `ts.set_token()` 或新建客户端；**禁止**用 `StockDailyFetcher` 等入库类（它们面向 ClickHouse，不适合分析）。
3. **token**：复用 `.env` 的 `TUSHARE_TOKEN`（已配置）。若 `get_pro_api()` 抛 `ValueError` 提示 token 缺失，引导用户在 `.env` 配置。
4. **限流**：循环调用每次 `time.sleep(1.5)`（≤50 次/分钟）；遇 `too many requests` / `每分钟最多访问该接口50次` / timeout / connection，按指数退避重试（base 10s，最多 3 次，限流时至少等 60s）。
5. **代码格式**：6 位代码用 `convert_code_to_ts_code('600519')` 转 `600519.SH`，不要手动拼后缀。
6. **单位**：tushare `vol` 单位为"手"（×100=股），`amount` 单位为"千元"（×1000=元），分析时注意换算。

## 五阶段工作流

### 阶段 ① 需求澄清

若用户需求已明确则跳过；否则用 **AskUserQuestion** 一次性澄清：

- **分析对象**：单只个股 / 多只个股 / 板块或行业 / 概念 / 全市场
- **时间范围**：起止日期或相对区间（如"近一年"）
- **市场/板块/行业**：沪深主板、创业板、科创板、北交所；申万行业；概念板块
- **分析目的**：趋势判断 / 估值评估 / 横向对比 / 资金流向 / 财务画像 / 选股筛选（决定接口与分析方法）
- **输出格式**：markdown（默认）/ html

### 阶段 ② 确定数据范围 + 选接口

1. 打开 `references/tushare-api-cheatsheet.md`，对照分析目的列出所需接口。
2. 速查表未覆盖的冷门接口：用 **WebSearch / WebFetch** 查官方文档 `https://tushare.pro/document/2`，记录参数、字段、积分要求。
3. 核对每个接口积分要求（速查表已标注）；若当前 token 积分可能不足，提前告知用户并给出替代接口建议。

### 阶段 ③ 拉取数据

写临时 Python 脚本（建议放系统临时目录或 `.claude/skills/stock-analysis/tmp/`，分析完即弃），复用 `get_pro_api()`，把原始数据存临时 parquet 供阶段④：

```python
import sys; sys.path.insert(0, '.')
from app.common.config.tushare_config import get_pro_api, convert_code_to_ts_code
pro = get_pro_api()
df = pro.daily(ts_code=convert_code_to_ts_code('600519'),
               start_date='20250101', end_date='20251231', adj='qfq')
df.to_parquet('tmp_maotai_daily.parquet')
```

运行：`uv run python tmp_fetch.py`。

### 阶段 ④ 数据分析

用 pandas 读临时数据，按分析目的执行：描述统计 / 技术分析（`mytt` 算 MA/MACD/RSI/KDJ/BOLL）/ 横向对比 / 相关性 / 财务分析 / 资金流向。调用 `scripts/plot.py` 生成 PNG 到 `docs/reports/assets/`。参考 `references/analysis-examples.md`。

### 阶段 ⑤ 生成报告

套用 `references/report-template.md` 骨架。文件命名 `docs/reports/YYYY-MM-DD-<topic>.md`（`<topic>` 用 kebab-case，如 `2026-06-21-maotai-trend.md`）；图表存 `docs/reports/assets/<同名>-<seq>.png`，md 中相对路径引用。用户选 html 时，运行：

```
uv run python .claude/skills/stock-analysis/scripts/render_report.py docs/reports/<file>.md
```

（首次使用 html 前若缺库：`uv pip install markdown`）

## 边界（不做）

策略回测、量化交易信号、数据入库、实时行情推送、机器学习选股/预测模型、plotly 交互图。
