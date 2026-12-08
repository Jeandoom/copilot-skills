#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取 langfuse_client.py analyze 的输出目录, 生成多维度分析 Excel.

用法:
  python build_excel.py --outdir ./langfuse_ai-audit_data --project ai-audit \
      [--findings findings.json]

findings.json (可选, 由分析者撰写): [{"title": "...", "body": "..."}, ...]
自动生成的结论之外, 追加到「分析」sheet。
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.utils import get_column_letter

HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=16, color="1F4E79")
SUB_FONT = Font(size=10, color="595959")
SEC_FONT = Font(bold=True, size=12, color="1F4E79")
THIN = Side(style="thin", color="BFBFBF")
MED = Side(style="medium", color="1F4E79")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
NUM_FMT = "#,##0"
PCT_FMT = "0.0%"
NAME_FMT = "1F4E79"


def style_header(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HDR_FILL; cell.font = HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER


def set_widths(ws, widths):
    for i, w in enumerate(widths):
        ws.column_dimensions[get_column_letter(1 + i)].width = w


def pctl(vals, p):
    vals = sorted(vals); k = (len(vals) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def load(outdir: Path):
    def jsonl(p):
        return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if p.exists() else []
    j = lambda p: json.load(open(p, encoding="utf-8")) if p.exists() else []
    d = {
        "summary": j(outdir / "summary.json"),
        "per_trace": jsonl(outdir / "per_trace.jsonl"),
        "per_session": jsonl(outdir / "per_session.jsonl"),
        "by_name": j(outdir / "by_name.json"),
        "by_model": j(outdir / "by_model.json"),
        "name_model": j(outdir / "name_model.json"),
        "daily_name": j(outdir / "daily_name.json"),
        "daily_model": j(outdir / "daily_model.json"),
        "traces_meta": jsonl(outdir / "traces_meta.jsonl"),
    }
    if not d["by_name"]:
        raise SystemExit(f"ERROR: {outdir} 缺少 analyze 输出, 先运行 langfuse_client.py analyze")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--findings", default=None, help="分析者补充结论 JSON: [{title, body}]")
    a = ap.parse_args()
    outdir = Path(a.outdir)
    D = load(outdir)
    meta = D["summary"]
    win = f"{meta['from'][:10]} ~ {meta['to'][:10]} (UTC)"
    env_label = meta.get("env") or "全部环境"

    # ---- 聚合 ----
    by_name = sorted(D["by_name"], key=lambda r: -int(r.get("sum_totalTokens") or 0))
    GT = sum(int(r.get("sum_totalTokens") or 0) for r in by_name)
    GI = sum(int(r.get("sum_inputTokens") or 0) for r in by_name)
    GO = sum(int(r.get("sum_outputTokens") or 0) for r in by_name)
    GC = sum(float(r.get("sum_totalCost") or 0) for r in by_name)
    GN = sum(int(r.get("count_count") or 0) for r in by_name)

    # 逐 trace(切片口径) + 派生分布
    traces = D["per_trace"]
    byname_dist = defaultdict(list)
    for t in traces:
        byname_dist[t.get("traceName") or "(unnamed)"].append(int(t["sum_totalTokens"]))
    trace_tot = sum(int(t["sum_totalTokens"]) for t in traces)
    trace_gens = sum(int(t["count_count"]) for t in traces)

    # 会话合并(跨切片)
    sess = defaultdict(lambda: {"names": set(), "gens": 0, "tot": 0, "in": 0, "out": 0})
    n_null_sid = 0
    for s in D["per_session"]:
        d = sess[s["sessionId"]]
        d["names"].add(s["traceName"]); d["gens"] += int(s["count_count"])
        d["tot"] += int(s["sum_totalTokens"]); d["in"] += int(s["sum_inputTokens"])
        d["out"] += int(s["sum_outputTokens"])
    n_null_sid = sum(int(s["count_count"]) for s in D["per_session"]) - sum(d["gens"] for d in sess.values())

    # 模型
    models = defaultdict(lambda: {"calls": 0, "tot": 0})
    nm_matrix = defaultdict(dict)
    for r in D["name_model"]:
        m = r.get("providedModelName") or "(unknown)"
        models[m]["calls"] += int(r["count_count"])
        models[m]["tot"] += int(r["sum_totalTokens"])
        nm_matrix[r["traceName"] or "(unnamed)"][m] = int(r["sum_totalTokens"])
    model_rows = sorted(models.items(), key=lambda kv: -kv[1]["tot"])

    # 日趋势
    daily_tot = defaultdict(int); daily_name = defaultdict(lambda: defaultdict(int))
    for r in D["daily_name"]:
        day = r["time_dimension"]
        daily_tot[day] += int(r["sum_totalTokens"])
        daily_name[day][r["traceName"] or "(unnamed)"] += int(r["sum_totalTokens"])
    daily_model = defaultdict(lambda: defaultdict(int))
    for r in D["daily_model"]:
        daily_model[r["time_dimension"]][r.get("providedModelName") or "(unknown)"] += int(r["sum_totalTokens"])
    days = sorted(daily_tot)
    peak_day = max(daily_tot, key=daily_tot.get) if daily_tot else ""
    half = len(days) // 2
    h1 = sum(v for i, d_ in enumerate(days) for v in [daily_tot[d_]] if i < half) / max(half, 1)
    h2 = sum(v for i, d_ in enumerate(days) for v in [daily_tot[d_]] if i >= half) / max(len(days) - half, 1)
    trend_pct = (h2 / h1 - 1) if h1 else 0

    # trace 元数据(可选)
    meta_by_id = {t["id"]: t for t in D["traces_meta"]}

    wb = Workbook()

    # ===== 分析 =====
    ws = wb.active; ws.title = "分析"
    ws["A1"] = f"{a.project} 项目 Langfuse Trace Token 多维度分析"; ws["A1"].font = TITLE_FONT
    ws["A2"] = f"{env_label} · {win} · 数据源 Langfuse ({json.load(open(Path.home()/'.langfuse'/'credentials.json'))['projects'][a.project]['host']})"
    ws["A2"].font = SUB_FONT
    top1 = by_name[0] if by_name else None
    kpis = [
        ("Trace 总数(有LLM调用)", len(traces), "切片口径, GENERATION>0"),
        ("LLM 调用(generation)数", trace_gens, ""),
        ("Input Tokens", GI, ""), ("Output Tokens", GO, ""), ("Total Tokens", GT, "全窗口一次聚合口径"),
        ("总成本 (USD)", round(GC, 2), "Langfuse 按模型单价测算"),
        ("Input : Output", f"{GI/GO:.1f} : 1" if GO else "-", ""),
        ("日均 Tokens", round(GT / max(len(days), 1)), f"峰值 {peak_day} = {daily_tot[peak_day]:,}" if peak_day else ""),
        ("后半窗 vs 前半窗 日均", f"{trend_pct:+.0%}", ""),
        ("混合单价 (USD/M tokens)", round(GC * 1e6 / GT, 3) if GT else 0, ""),
    ]
    if top1:
        kpis.append(("Top1 trace name", top1["traceName"],
                     f"占 total {int(top1['sum_totalTokens'])/GT:.1%}"))
    ws["A4"] = "核心指标"; ws["A4"].font = SEC_FONT
    for c, h in enumerate(("指标", "数值", "说明"), 1):
        ws.cell(row=5, column=c, value=h)
    style_header(ws, 5, 3)
    for i, (k, v, note) in enumerate(kpis):
        ws.cell(row=6 + i, column=1, value=k).border = BORDER
        c = ws.cell(row=6 + i, column=2, value=v); c.border = BORDER
        if isinstance(v, int) and abs(v) >= 1000: c.number_format = NUM_FMT
        ws.cell(row=6 + i, column=3, value=note).border = BORDER
    row0 = 6 + len(kpis) + 2
    ws.cell(row=row0, column=1, value="分析结论").font = SEC_FONT
    auto_findings = [
        {"title": "1. 流量结构", "body": (
            f"共 {len(by_name)} 个 trace name。Top1 `{top1['traceName']}` 占 total tokens "
            f"{int(top1['sum_totalTokens'])/GT:.1%}({int(top1['count_count']):,} traces / "
            f"均值 {int(top1['sum_totalTokens'])/max(int(top1['count_count']),1):,.0f} tokens/trace)。" if top1 else "无数据。")},
        {"title": "2. 输入输出特征", "body": (
            f"全项目 input:output = {GI/GO:.1f}:1" if GO else "无输出数据") +
            (";比值越高越说明 token 花在上下文注入而非生成, 降本优先做输入侧治理(上下文压缩/历史裁剪/prompt 缓存)。")},
        {"title": "3. 趋势", "body": (
            f"日均 {GT/max(len(days),1):,.0f} tokens, 峰值 {peak_day}({daily_tot[peak_day]:,}); "
            f"后半窗日均较前半窗 {trend_pct:+.0%}。")},
        {"title": "4. 模型构成", "body": "; ".join(
            f"{m} {d['tot']/GT:.1%}" for m, d in model_rows[:3]) + " 为 token 主要去向。"},
        {"title": "5. Session 口径", "body": (
            f"仅 {sum(int(s['count_count']) for s in D['per_session']):,} GENERATION 携带 sessionId"
            f"(覆盖 tokens {sum(d['tot'] for d in sess.values())/GT:.1%}); Session 维度结论不能外推到未携带 sessionId 的接口。")},
        {"title": "6. 口径与数据质量", "body": (
            "token 仅统计 GENERATION 类型; 逐 trace 数据为时间切片聚合, 与全窗口一次聚合存在毫秒级边界差(<0.05%); "
            "成本为 Langfuse 单价测算非账单; 全部时间 UTC。详见「来源」。")},
    ]
    all_findings = auto_findings
    if a.findings:
        all_findings += json.load(open(a.findings, encoding="utf-8"))
    for i, f in enumerate(all_findings):
        ws.cell(row=row0 + 1 + i, column=1, value=f["title"]).font = Font(bold=True, size=10)
        c = ws.cell(row=row0 + 1 + i, column=2, value=f["body"])
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row0 + 1 + i].height = 42
    set_widths(ws, [26, 105, 50])

    # ===== 趋势 =====
    ws = wb.create_sheet("趋势")
    top_names = [r["traceName"] for r in by_name[:4]]
    top_models = [m for m, _ in model_rows[:5]]
    hdr = ["日期", "total"] + [n.replace("POST /api/v1/agents/", "") for n in top_names] + top_models
    ws["A1"] = f"日趋势 ({win})"; ws["A1"].font = SEC_FONT
    for c, h in enumerate(hdr, 1): ws.cell(row=2, column=c, value=h)
    style_header(ws, 2, len(hdr))
    for i, day in enumerate(days):
        row = 3 + i
        ws.cell(row=row, column=1, value=day).border = BORDER
        ws.cell(row=row, column=2, value=daily_tot[day]).number_format = NUM_FMT
        for j, nm in enumerate(top_names):
            ws.cell(row=row, column=3 + j, value=daily_name[day].get(nm, 0)).number_format = NUM_FMT
        for j, m in enumerate(top_models):
            ws.cell(row=row, column=3 + len(top_names) + j, value=daily_model[day].get(m, 0)).number_format = NUM_FMT
    last = 2 + len(days); tr_ = last + 1
    ws.cell(row=tr_, column=1, value="合计").font = Font(bold=True)
    for c in range(2, len(hdr) + 1):
        L = get_column_letter(c)
        cell = ws.cell(row=tr_, column=c, value=f"=SUM({L}3:{L}{last})")
        cell.number_format = NUM_FMT; cell.font = Font(bold=True); cell.border = Border(top=MED)
    set_widths(ws, [12] + [14] * (len(hdr) - 1))
    c1 = LineChart(); c1.title = "每日 total tokens"; c1.height = 8; c1.width = 26
    c1.add_data(Reference(ws, min_col=2, min_row=2, max_row=last), titles_from_data=True)
    c1.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last))
    c1.y_axis.numFmt = "#,##0"; ws.add_chart(c1, f"A{tr_+2}")
    c2 = LineChart(); c2.title = "每日 tokens - 按 Trace Name Top4"; c2.height = 8; c2.width = 26
    c2.add_data(Reference(ws, min_col=3, max_col=2 + len(top_names), min_row=2, max_row=last), titles_from_data=True)
    c2.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last)); ws.add_chart(c2, f"A{tr_+19}")
    c3 = LineChart(); c3.title = "每日 tokens - 按模型 Top5"; c3.height = 8; c3.width = 26
    c3.add_data(Reference(ws, min_col=3 + len(top_names), max_col=2 + len(top_names) + len(top_models),
                          min_row=2, max_row=last), titles_from_data=True)
    c3.set_categories(Reference(ws, min_col=1, min_row=3, max_row=last)); ws.add_chart(c3, f"A{tr_+36}")

    # ===== Trace维度 =====
    ws = wb.create_sheet("Trace维度")
    has_meta = bool(meta_by_id)
    hdr = (["来源编号", "trace_id", "trace_name"] +
           (["session_id", "时间(UTC)", "时延(秒)"] if has_meta else []) +
           ["LLM调用数", "input", "output", "total", "成本(USD)"])
    for c, h in enumerate(hdr, 1): ws.cell(row=1, column=c, value=h)
    style_header(ws, 1, len(hdr))
    traces.sort(key=lambda t: (t.get("traceName") or "", int(t["sum_totalTokens"])), reverse=False)
    for i, t in enumerate(traces):
        row = 2 + i
        m_ = meta_by_id.get(t["traceId"], {})
        vals = ([1, t["traceId"], t["traceName"]] +
                ([m_.get("sessionId") or "", m_.get("timestamp") or "",
                  round(m_["latency"], 3) if m_.get("latency") else ""] if has_meta else []) +
                [int(t["count_count"]), int(t["sum_inputTokens"]), int(t["sum_outputTokens"]),
                 int(t["sum_totalTokens"]), round(float(t["sum_totalCost"] or 0), 6)])
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=c, value=v)
            if isinstance(v, int): cell.number_format = NUM_FMT
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(hdr))}{len(traces)+1}"
    set_widths(ws, [9, 36, 30] + ([36, 22, 10] if has_meta else []) + [11, 14, 14, 14, 11])

    # ===== Session维度 =====
    ws = wb.create_sheet("Session维度")
    sess_tot = sum(d["tot"] for d in sess.values())
    ws["A1"] = (f"口径: 仅携带 sessionId 的 trace(覆盖 tokens {sess_tot/GT:.1%}); "
                f"{n_null_sid:,} GENERATION 无 sessionId 被剔除")
    ws["A1"].font = Font(size=10, color="C00000", italic=True)
    hdr = ["来源编号", "session_id", "涉及接口", "LLM调用数", "input", "output", "total", "成本(USD)"]
    for c, h in enumerate(hdr, 1): ws.cell(row=2, column=c, value=h)
    style_header(ws, 2, len(hdr))
    sess_rows = sorted(sess.items(), key=lambda kv: -kv[1]["tot"])
    cost_per_trace = (GC / trace_tot) if trace_tot else 0
    for i, (sid, d) in enumerate(sess_rows):
        row = 3 + i
        vals = [1, sid, ", ".join(sorted(d["names"])), d["gens"], d["in"], d["out"], d["tot"],
                round(d["tot"] * cost_per_trace, 6)]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=c, value=v)
            if isinstance(v, int): cell.number_format = NUM_FMT
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(len(hdr))}{len(sess_rows)+2}"
    set_widths(ws, [9, 36, 28, 11, 14, 14, 14, 11])

    # ===== LLM维度 =====
    ws = wb.create_sheet("LLM维度")
    ws["A1"] = "模型维度汇总(GENERATION 口径, by_model 全窗口一次聚合)"; ws["A1"].font = SEC_FONT
    hdr = ["模型", "调用数", "input", "output", "total", "token占比", "均值/调用"]
    for c, h in enumerate(hdr, 1): ws.cell(row=2, column=c, value=h)
    style_header(ws, 2, len(hdr))
    model_rows_full = sorted(D["by_model"], key=lambda r: -int(r.get("sum_totalTokens") or 0))
    tr2 = 3 + len(model_rows_full)
    for i, r in enumerate(model_rows_full):
        m = r.get("providedModelName") or "(unknown)"
        tot = int(r["sum_totalTokens"])
        row = 3 + i
        ws.cell(row=row, column=1, value=m).border = BORDER
        ws.cell(row=row, column=2, value=int(r["count_count"])).number_format = NUM_FMT
        ws.cell(row=row, column=3, value=int(r["sum_inputTokens"])).number_format = NUM_FMT
        ws.cell(row=row, column=4, value=int(r["sum_outputTokens"])).number_format = NUM_FMT
        ws.cell(row=row, column=5, value=tot).number_format = NUM_FMT
        pc = ws.cell(row=row, column=6, value=f"=E{row}/E${tr2}")
        pc.number_format = PCT_FMT
        ws.cell(row=row, column=7, value=round(tot / max(int(r["count_count"]), 1))).number_format = NUM_FMT
        for c in range(2, 8): ws.cell(row=row, column=c).border = BORDER
    ws.cell(row=tr2, column=1, value="合计").font = Font(bold=True)
    for c, col in ((2, "B"), (3, "C"), (4, "D"), (5, "E")):
        cell = ws.cell(row=tr2, column=c, value=f"=SUM({col}3:{col}{tr2-1})")
        cell.number_format = NUM_FMT; cell.font = Font(bold=True); cell.border = Border(top=MED)
    r3 = tr2 + 2
    ws.cell(row=r3, column=1, value="TraceName × 模型 total_tokens 矩阵").font = SEC_FONT
    all_models = [m for m, _ in model_rows]
    hdr2 = ["trace_name"] + all_models
    for c, h in enumerate(hdr2, 1): ws.cell(row=r3 + 1, column=c, value=h)
    style_header(ws, r3 + 1, len(hdr2))
    mat_names = [r["traceName"] for r in by_name if nm_matrix.get(r["traceName"])]
    for i, nm in enumerate(mat_names):
        row = r3 + 2 + i
        ws.cell(row=row, column=1, value=nm).border = BORDER
        for j, m in enumerate(all_models):
            cell = ws.cell(row=row, column=2 + j, value=nm_matrix[nm].get(m, 0))
            cell.number_format = NUM_FMT; cell.border = BORDER
    pie = PieChart(); pie.title = "模型 token 占比"; pie.height = 8; pie.width = 14
    pie.add_data(Reference(ws, min_col=5, min_row=2, max_row=tr2 - 1), titles_from_data=True)
    pie.set_categories(Reference(ws, min_col=1, min_row=3, max_row=tr2 - 1))
    ws.add_chart(pie, "I2")
    set_widths(ws, [30] + [14] * len(all_models))

    # ===== TraceName汇总 =====
    ws = wb.create_sheet("TraceName汇总")
    hdr = ["来源编号", "trace_name", "LLM调用数(generation)", "input", "output", "total", "成本(USD)",
           "占比", "均值/trace", "中位数", "p95", "max", "input:output", "avg latency(秒)"]
    for c, h in enumerate(hdr, 1): ws.cell(row=1, column=c, value=h)
    style_header(ws, 1, len(hdr))
    for i, r in enumerate(by_name):
        name = r["traceName"] or "(unnamed)"
        dist = byname_dist.get(name, [])
        row = 2 + i
        in_, out_, tot = int(r["sum_inputTokens"]), int(r["sum_outputTokens"]), int(r["sum_totalTokens"])
        vals = [1, name, int(r["count_count"]), in_, out_, tot, round(float(r.get("sum_totalCost") or 0), 2),
                tot / GT if GT else 0,
                round(tot / max(int(r["count_count"]), 1)),
                round(st.median(dist)) if dist else "", round(pctl(dist, 95)) if dist else "",
                max(dist) if dist else "",
                round(in_ / out_, 1) if out_ else "",
                round(float(r["avg_latency"]), 2) if r.get("avg_latency") not in (None, "") else ""]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=row, column=c, value=v)
            if c in (3, 4, 5, 6): cell.number_format = NUM_FMT
            if c == 8: cell.number_format = PCT_FMT
    tr3 = 2 + len(by_name)
    ws.cell(row=tr3, column=2, value="合计").font = Font(bold=True)
    for c in (3, 4, 5, 6, 7):
        L = get_column_letter(c)
        cell = ws.cell(row=tr3, column=c, value=f"=SUM({L}2:{L}{tr3-1})")
        cell.number_format = NUM_FMT; cell.font = Font(bold=True); cell.border = Border(top=MED)
    bar = BarChart(); bar.title = "各 Trace Name total tokens"; bar.type = "bar"
    bar.height = 8; bar.width = 20
    bar.add_data(Reference(ws, min_col=6, min_row=1, max_row=tr3 - 1), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=2, min_row=2, max_row=tr3 - 1))
    ws.add_chart(bar, f"B{tr3+2}")
    set_widths(ws, [9, 32, 16, 15, 14, 15, 11, 8, 12, 12, 12, 12, 12, 13])

    # ===== 来源 =====
    ws = wb.create_sheet("来源")
    ws["A1"] = "数据来源"; ws["A1"].font = SEC_FONT
    for c, h in enumerate(["编号", "一手/二手", "发布主体 · 系统名", "指标/字段", "报告期/时间窗", "检索于", "URL"], 1):
        ws.cell(row=2, column=c, value=h)
    style_header(ws, 2, 7)
    src = [[1, "一手", f"Maycur 自托管 Langfuse · Public API /api/public/metrics{', /api/public/traces' if has_meta else ''}",
            "trace/generation 的 token 用量(input/output/total)、成本、时延、sessionId、模型名",
            win, meta.get("fetched_at", "")[:10], "—"]]
    for i, s in enumerate(src):
        for c, v in enumerate(s, 1): ws.cell(row=3 + i, column=c, value=v).border = BORDER
    r4 = 6
    ws.cell(row=r4, column=1, value="口径与局限").font = SEC_FONT
    notes = [
        f"1. 项目={a.project}, 环境={env_label}, 窗口 {win}(UTC, 按 observation startTime 过滤)。",
        "2. token 仅统计 type=GENERATION 的 observation; 无 GENERATION 的 trace 不出现在逐 trace 表中(0 token)。",
        "3. 逐 trace/Session/趋势为时间切片服务端聚合; 与全窗口一次聚合(LLM维度、占比)存在毫秒级切片边界差(通常 <0.05%); 占比以全窗口口径为准。",
        "4. 成本为 Langfuse 按内置模型单价测算的 totalCost, 非真实账单。",
        f"5. Session 口径: {sum(int(s['count_count']) for s in D['per_session']):,} GENERATION 携带 sessionId, 其余未携带被剔除; 未携带 sessionId 的接口不能从 Session 维度推断。",
        "6. avg latency 为 observation 级时长均值(非 trace 端到端时延)。",
    ]
    for i, n in enumerate(notes):
        c = ws.cell(row=r4 + 1 + i, column=1, value=n)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r4 + 1 + i, start_column=1, end_row=r4 + 1 + i, end_column=7)
        ws.row_dimensions[r4 + 1 + i].height = 28
    set_widths(ws, [8, 10, 46, 52, 26, 12, 44])

    out = outdir / f"{a.project}_Langfuse_Token分析_{meta['from'][:10].replace('-', '')}-{meta['to'][:10].replace('-', '')}.xlsx"
    wb.save(out)
    print("saved:", out)
    print("sheets:", wb.sheetnames)


if __name__ == "__main__":
    main()
