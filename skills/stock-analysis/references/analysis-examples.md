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
