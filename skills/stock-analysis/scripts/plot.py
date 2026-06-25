#!/usr/bin/env python3
"""matplotlib 绘图助手：根据输入数据生成 PNG。独立工具，不依赖项目 app 模块。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, Optional, Sequence

import matplotlib

matplotlib.use("Agg")  # 无头模式，须在 import pyplot 之前
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# 中文字体（Windows 优先 Microsoft YaHei / SimHei）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei",
                                   "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _ensure_parent(out_path: str | Path) -> Path:
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def plot_price_volume(dates: Sequence, close: Sequence[float], volume: Sequence[float],
                      out_path: str | Path, title: str = "价格与成交量") -> Path:
    p = _ensure_parent(out_path)
    fig, ax1 = plt.subplots(figsize=(12, 5))
    ax1.plot(dates, close, color="#d62728", linewidth=1.2, label="收盘价")
    ax1.set_ylabel("收盘价", color="#d62728")
    ax1.set_title(title)
    ax2 = ax1.twinx()
    ax2.bar(dates, volume, alpha=0.3, color="#1f77b4", label="成交量")
    ax2.set_ylabel("成交量", color="#1f77b4")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def plot_indicator_overlay(dates: Sequence, close: Sequence[float],
                           ma_dict: Dict[str, Sequence[float]],
                           out_path: str | Path, title: str = "价格与均线") -> Path:
    p = _ensure_parent(out_path)
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(dates, close, linewidth=1.2, label="收盘价")
    for name, ma in ma_dict.items():
        ax.plot(dates, ma, linewidth=1.0, label=name)
    ax.set_title(title)
    ax.legend(loc="best")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def plot_macd(dates: Sequence, macd: Sequence[float], signal: Sequence[float],
              hist: Sequence[float], out_path: str | Path, title: str = "MACD") -> Path:
    p = _ensure_parent(out_path)
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(dates, macd, label="DIF", linewidth=1.0)
    ax.plot(dates, signal, label="DEA", linewidth=1.0)
    colors = ["#d62728" if h >= 0 else "#2ca02c" for h in hist]
    ax.bar(dates, hist, color=colors, alpha=0.5, label="MACD柱")
    ax.axhline(0, color="gray", linewidth=0.5)
    ax.set_title(title)
    ax.legend(loc="best")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def plot_bar_compare(labels: Sequence[str], values: Sequence[float],
                     out_path: str | Path, title: str = "对比",
                     xlabel: str = "", ylabel: str = "",
                     sort_desc: bool = True) -> Path:
    p = _ensure_parent(out_path)
    arr = list(zip(labels, values))
    if sort_desc:
        arr.sort(key=lambda x: x[1], reverse=True)
    labels_s = [a[0] for a in arr]
    values_s = [a[1] for a in arr]
    fig, ax = plt.subplots(figsize=(10, max(4, len(labels_s) * 0.4)))
    ax.barh(range(len(labels_s)), values_s, color="#1f77b4")
    ax.set_yticks(range(len(labels_s)))
    ax.set_yticklabels(labels_s)
    ax.invert_yaxis()
    ax.set_title(title)
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def plot_heatmap(data, out_path: str | Path, title: str = "相关性热力图",
                 labels: Optional[Sequence[str]] = None) -> Path:
    p = _ensure_parent(out_path)
    arr = np.asarray(data, dtype=float)
    if labels is None and isinstance(data, pd.DataFrame):
        labels = list(data.columns)
    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.imshow(arr, cmap="RdYlGn_r", vmin=-1, vmax=1)
    ax.set_title(title)
    if labels:
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_yticks(range(len(labels)))
        ax.set_yticklabels(labels)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def plot_line_trend(dates: Sequence, series_dict: Dict[str, Sequence[float]],
                    out_path: str | Path, title: str = "趋势") -> Path:
    p = _ensure_parent(out_path)
    fig, ax = plt.subplots(figsize=(10, 5))
    for name, series in series_dict.items():
        ax.plot(dates, series, marker="o", linewidth=1.2, label=name)
    ax.set_title(title)
    ax.legend(loc="best")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(p, dpi=120)
    plt.close(fig)
    return p


def _main() -> int:
    parser = argparse.ArgumentParser(description="matplotlib 绘图助手")
    parser.add_argument("--data", required=True, help="输入数据 (parquet/csv)")
    parser.add_argument("--out", required=True, help="输出 PNG 路径")
    parser.add_argument("--type", required=True,
                        choices=["price_volume", "bar_compare", "line_trend", "heatmap"])
    parser.add_argument("--title", default="")
    args = parser.parse_args()

    df = pd.read_parquet(args.data) if args.data.endswith(".parquet") \
        else pd.read_csv(args.data)
    dates = df["trade_date"] if "trade_date" in df else df.index
    if args.type == "price_volume":
        plot_price_volume(dates, df["close"], df["volume"], args.out,
                          args.title or "价格与成交量")
    elif args.type == "bar_compare":
        plot_bar_compare(df.iloc[:, 0].tolist(), df.iloc[:, 1].tolist(),
                         args.out, args.title or "对比")
    elif args.type == "line_trend":
        cols = [c for c in df.columns if c != "date"]
        plot_line_trend(df.get("date", df.index), {c: df[c].tolist() for c in cols},
                        args.out, args.title or "趋势")
    elif args.type == "heatmap":
        plot_heatmap(df.select_dtypes("number").corr(), args.out, args.title or "相关性")
    print(f"saved: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
