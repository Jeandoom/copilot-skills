# 分析示例

两个端到端示例，演示五阶段工作流的落地。代码片段在项目根目录用 `uv run python` 执行。

## 示例 1：个股技术分析（贵州茅台 600519，近一年）

**阶段③ 拉数**（`tmp_fetch.py`，`uv run python tmp_fetch.py`）：

```python
import sys; sys.path.insert(0, '.')
from app.common.config.tushare_config import get_pro_api, convert_code_to_ts_code
pro = get_pro_api()
ts_code = convert_code_to_ts_code('600519')
df = pro.daily(ts_code=ts_code, start_date='20250101', end_date='20251231', adj='qfq')
df['trade_date'] = df['trade_date'].astype(str)
df = df.sort_values('trade_date').reset_index(drop=True)
df.to_parquet('tmp_maotai.parquet')
print(f'fetched {len(df)} rows')
```

**阶段④ 分析 + 出图**（`tmp_analyze.py`，`uv run python tmp_analyze.py`）：

```python
import sys; sys.path.insert(0, '.claude/skills/stock-analysis/scripts')
import pandas as pd
from MyTT import MA, MACD, RSI       # mytt 技术指标库
from plot import plot_price_volume, plot_indicator_overlay, plot_macd

df = pd.read_parquet('tmp_maotai.parquet')
close = df['close'].values; vol = df['vol'].values * 100  # 手→股
df['MA5'] = MA(close, 5); df['MA20'] = MA(close, 20); df['MA60'] = MA(close, 60)
dif, dea, macd = MACD(close)
df['RSI14'] = RSI(close, 14)

import os; os.makedirs('docs/reports/assets', exist_ok=True)
plot_price_volume(df['trade_date'], close, vol, 'docs/reports/assets/maotai-1-pv.png', '茅台 价格与成交量')
plot_indicator_overlay(df['trade_date'], close, {'MA5': df['MA5'], 'MA20': df['MA20'], 'MA60': df['MA60']},
                       'docs/reports/assets/maotai-2-ma.png', '茅台 均线系统')
plot_macd(df['trade_date'], dif, dea, macd, 'docs/reports/assets/maotai-3-macd.png')

# 关键统计
ret = (close[-1] / close[0] - 1) * 100
print(f'区间涨跌幅: {ret:.2f}%  最高: {df["high"].max()}  最低: {df["low"].min()}')
print(f'当前MA20={df["MA20"].iloc[-1]:.2f}  RSI14={df["RSI14"].iloc[-1]:.2f}')
```

**阶段⑤ 报告**：套用 `report-template.md`，把上述结论与三张图填入"分项分析"，输出 `docs/reports/2026-06-21-maotai-trend.md`。

---

## 示例 2：板块横向对比（锂电池成分股近一季涨跌幅）

**阶段③ 拉数**（`uv run python tmp_fetch_sector.py`）：

```python
import sys, time; sys.path.insert(0, '.')
from app.common.config.tushare_config import get_pro_api
import pandas as pd
pro = get_pro_api()
# 取同花顺"锂电池"概念成分股（示例 ts_code，按实际查 ths_index 获取）
members = pro.ths_member(ts_code='885538.SI')   # 成分股（ths_member 需 2000 积分）
codes = members['code'].tolist()[:10]            # 取前 10 只演示
rows = []
for i, c in enumerate(codes):
    ts_code = c if '.' in c else c + '.SZ'
    d = pro.daily(ts_code=ts_code, start_date='20250301', end_date='20250601', adj='qfq')
    if len(d) >= 2:
        d = d.sort_values('trade_date')
        pct = (d['close'].iloc[-1] / d['close'].iloc[0] - 1) * 100
        rows.append({'code': ts_code, 'pct_chg': round(pct, 2),
                     'turnover': d['vol'].mean()})
    time.sleep(1.5)  # 限流
pd.DataFrame(rows).to_parquet('tmp_sector.parquet')
```

**阶段④ 分析 + 出图**：

```python
import sys; sys.path.insert(0, '.claude/skills/stock-analysis/scripts')
import pandas as pd
from plot import plot_bar_compare, plot_heatmap
df = pd.read_parquet('tmp_sector.parquet')
plot_bar_compare(df['code'].tolist(), df['pct_chg'].tolist(),
                 'docs/reports/assets/sector-1-bar.png', '锂电池成分股 近一季涨跌幅(%)',
                 xlabel='涨跌幅(%)', sort_desc=True)
print(df.sort_values('pct_chg', ascending=False).to_string(index=False))
```

**阶段⑤ 报告**：输出 `docs/reports/2026-06-21-lithium-sector-compare.md`，含对比柱状图与排名表。
