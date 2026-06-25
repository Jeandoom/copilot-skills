"""plot.py 冒烟测试：验证各绘图函数生成非空 PNG。"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import pandas as pd

from plot import (
    plot_price_volume,
    plot_indicator_overlay,
    plot_macd,
    plot_bar_compare,
    plot_heatmap,
    plot_line_trend,
)


def test_price_volume(tmp_path):
    dates = pd.date_range("2025-01-01", periods=30, freq="D")
    out = plot_price_volume(dates, np.random.rand(30), np.random.rand(30) * 1e6,
                            tmp_path / "pv.png", "测试")
    assert out.exists() and out.stat().st_size > 0


def test_indicator_overlay(tmp_path):
    dates = pd.date_range("2025-01-01", periods=30, freq="D")
    close = np.random.rand(30)
    out = plot_indicator_overlay(dates, close, {"MA5": close, "MA20": close},
                                 tmp_path / "ma.png")
    assert out.exists() and out.stat().st_size > 0


def test_macd(tmp_path):
    dates = pd.date_range("2025-01-01", periods=20, freq="D")
    out = plot_macd(dates, np.random.rand(20), np.random.rand(20),
                    np.random.rand(20) - 0.5, tmp_path / "macd.png")
    assert out.exists() and out.stat().st_size > 0


def test_bar_compare(tmp_path):
    out = plot_bar_compare(["A", "B", "C"], [1.0, 3.0, 2.0], tmp_path / "bar.png", "对比")
    assert out.exists() and out.stat().st_size > 0


def test_heatmap(tmp_path):
    df = pd.DataFrame({"a": [1, 2, 3], "b": [2, 3, 1], "c": [3, 1, 2]})
    out = plot_heatmap(df.corr(), tmp_path / "heat.png")
    assert out.exists() and out.stat().st_size > 0


def test_line_trend(tmp_path):
    out = plot_line_trend(["2022", "2023", "2024"],
                          {"营收": [10, 12, 15], "净利": [1, 2, 3]}, tmp_path / "trend.png")
    assert out.exists() and out.stat().st_size > 0
