#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Langfuse 高性能数据分析客户端(v1 metrics API 服务端聚合 + 自适应时间切片).

为什么不用 observations 列表分页: 公开 API 列表每页上限 100 条且无 token 字段,
两个月数据要爬数千页; 本工具走 GET /api/public/metrics 服务端 GROUP BY,
一次请求 = 一个时间片内全部 trace 的聚合, 快约 3 个数量级.

子命令:
  creds-set --project P --host URL --public-key PK --secret-key SK   写入凭据
  creds-list                                                         列出已配置项目
  envs      --project P [--days N|--from A --to B]                   列出窗口内可用环境
  analyze   --project P [--env E] [--days N|--from A --to B]
             [--outdir D] [--workers N] [--slice-hours H]
             [--with-traces-list]                                    全维度拉取

输出(写入 --outdir, 默认 ./langfuse_<project>_data):
  per_trace.jsonl      逐 trace token (traceId, traceName, gens, input/output/total, cost)
  per_session.jsonl    逐会话 token (sessionId, traceName, ...)  [仅含携带 sessionId 的 trace]
  by_name.json         按 traceName 全窗口一次聚合(含均值/p95/latency) —— 占比分析以此为准
  name_model.json      traceName × 模型 total tokens 矩阵
  daily_name.json      按天 × traceName total tokens
  daily_model.json     按天 × 模型 total tokens
  traces_meta.jsonl    [--with-traces-list] trace 元数据(timestamp/latency/sessionId)
  summary.json         KPI 与口径元信息
"""
from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import requests

CRED_FILE = Path.home() / ".langfuse" / "credentials.json"
ROW_LIMIT = 1000
MEASURES = ["count", "inputTokens", "outputTokens", "totalTokens", "totalCost"]


# ---------------- 凭据 ----------------
def load_cred(project: str) -> dict:
    if not CRED_FILE.exists():
        sys.exit(f"ERROR: 凭据文件不存在: {CRED_FILE}。先用 creds-set 配置项目。")
    projects = json.loads(CRED_FILE.read_text(encoding="utf-8")).get("projects", {})
    if project not in projects:
        sys.exit(f"ERROR: 项目 '{project}' 未配置。已有: {', '.join(projects)}。"
                 f" 用 creds-set 添加。")
    return projects[project]


def cmd_creds_set(a):
    CRED_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(CRED_FILE.read_text(encoding="utf-8")) if CRED_FILE.exists() else {}
    data.setdefault("projects", {})[a.project] = {
        "host": a.host.rstrip("/"), "public_key": a.public_key, "secret_key": a.secret_key}
    CRED_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"OK: 项目 '{a.project}' 凭据已写入 {CRED_FILE}")


def cmd_creds_list(a):
    if not CRED_FILE.exists():
        print("(空) 尚无凭据, 用 creds-set 添加"); return
    for name, c in json.loads(CRED_FILE.read_text(encoding="utf-8")).get("projects", {}).items():
        print(f"{name:20s} {c['host']}  pk={c['public_key'][:12]}...")


# ---------------- 底层查询 ----------------
class Client:
    def __init__(self, cred: dict, workers: int = 3):
        self.auth = (cred["public_key"], cred["secret_key"])
        self.base = cred["host"].rstrip("/") + "/api/public"
        self.workers = workers
        self._pool = queue.Queue()
        for _ in range(workers):
            s = requests.Session(); s.auth = self.auth
            self._pool.put(s)
        self.lock = threading.Lock()
        self.stats = {"requests": 0, "splits": 0}

    def _get(self, path, params=None, timeout=180):
        s = self._pool.get()
        try:
            for attempt in range(6):
                try:
                    r = s.get(self.base + path, params=params, timeout=timeout)
                    if r.status_code in (429,) or r.status_code >= 500:
                        time.sleep(min(2 ** attempt, 15)); continue
                    r.raise_for_status()
                    return r.json()
                except Exception:
                    if attempt == 5: raise
                    time.sleep(min(2 ** attempt, 15))
        finally:
            self._pool.put(s)

    def metrics(self, query: dict) -> list:
        """GET /metrics?query=<json> → data rows"""
        with self.lock:
            self.stats["requests"] += 1
        return self._get("/metrics", {"query": json.dumps(query)}).get("data", [])

    def sliced_groupby(self, start, end, dimensions, extra_measures=None,
                       slice_hours=12, env=None, extra_filters=None, label=""):
        """自适应时间切片 + 服务端 GROUP BY。返回跨切片按首维 key 合并后的 dict。
        - 触顶 row_limit 自动对半分裂; 切片边界 = 下一片 start - 1ms 防重;
        - 亚毫秒时间戳可能落入 1ms 间隙, 全窗口合计约有 0.0x% 边界差(见 SKILL.md 口径)。
        """
        measures = [{"measure": m, "aggregation": "sum"} for m in MEASURES[1:]]
        measures += [{"measure": "count", "aggregation": "count"}]
        filters = [{"column": "type", "operator": "=", "value": "GENERATION", "type": "string"}]
        if env:
            filters.append({"column": "environment", "operator": "=", "value": env, "type": "string"})
        filters += (extra_filters or [])

        def iso(dt): return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

        def query_slice(ses, a, b):
            q = {"view": "observations", "dimensions": [{"field": d} for d in dimensions],
                 "metrics": measures, "filters": filters,
                 "fromTimestamp": iso(a), "toTimestamp": iso(b),
                 "config": {"row_limit": ROW_LIMIT}}
            for attempt in range(6):
                try:
                    rows = self._get("/metrics", {"query": json.dumps(q)}).get("data", [])
                    with self.lock:
                        self.stats["requests"] += 1
                    if len(rows) >= ROW_LIMIT:
                        with self.lock:
                            self.stats["splits"] += 1
                        mid = a + (b - a) / 2
                        return (query_slice(ses, a, mid) +
                                query_slice(ses, mid + timedelta(milliseconds=1), b))
                    return rows
                except Exception as e:
                    if attempt == 5:
                        print(f"WARN 切片失败 {a}..{b}: {e}", flush=True)
                        return []
                    time.sleep(min(2 ** attempt, 15))

        slices, s = [], start
        while s <= end:
            e = min(s + timedelta(hours=slice_hours) - timedelta(milliseconds=1), end)
            slices.append((s, e)); s = e + timedelta(milliseconds=1)
        print(f"[{label}] {len(slices)} 个时间片 x {self.workers} 并发, 维度={dimensions}", flush=True)

        merged = {}

        def merge(rows):
            for r in rows:
                key = tuple(r.get(d, "") for d in dimensions)
                d = merged.setdefault(key, defaultdict(int))
                for m in MEASURES[1:]:
                    d["sum_" + m] += int(r.get("sum_" + m) or 0)
                d["count_count"] += int(r.get("count_count") or 0)

        def task(a, b):
            ses = self._pool.get()
            try: return query_slice(ses, a, b)
            finally: self._pool.put(ses)

        with ThreadPoolExecutor(max_workers=self.workers) as ex:
            futs = [ex.submit(task, a, b) for a, b in slices]
            done = 0
            for fut in futures_as_completed(futs):
                merge(fut.result())
                done += 1
                if done % 20 == 0 or done == len(slices):
                    print(f"[{label}] {done}/{len(slices)} 切片, rows={len(merged)}", flush=True)
        return merged


def futures_as_completed(futs):
    from concurrent.futures import as_completed
    return as_completed(futs)


def parse_window(a):
    to = datetime.strptime(a.to, "%Y-%m-%d") + timedelta(days=1) - timedelta(milliseconds=1) if a.to \
        else datetime.now() + timedelta(days=1) - timedelta(milliseconds=1)
    frm = datetime.strptime(a.from_, "%Y-%m-%d") if a.from_ else to - timedelta(days=a.days) + timedelta(milliseconds=1)
    return frm.replace(hour=0, minute=0, second=0, microsecond=0), to


def base_filters_and_q(start, end, env):
    return {"view": "observations",
            "filters": ([{"column": "environment", "operator": "=", "value": env, "type": "string"}]
                        if env else []) +
                       [{"column": "type", "operator": "=", "value": "GENERATION", "type": "string"}],
            "fromTimestamp": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "toTimestamp": end.strftime("%Y-%m-%dT%H:%M:%S.") + f"{end.microsecond//1000:03d}Z",
            "config": {"row_limit": ROW_LIMIT}}


# ---------------- 子命令: envs ----------------
def cmd_envs(a):
    cred = load_cred(a.project)
    cli = Client(cred, 1)
    start, end = parse_window(a)
    q = base_filters_and_q(start, end, None)
    q["dimensions"] = [{"field": "environment"}]
    q["metrics"] = [{"measure": "count", "aggregation": "count"},
                    {"measure": "totalTokens", "aggregation": "sum"}]
    rows = cli.metrics(q)
    print(f"窗口 {start:%Y-%m-%d} ~ {end:%Y-%m-%d} 各环境 GENERATION 数量:")
    for r in sorted(rows, key=lambda r: -int(r["count_count"])):
        print(f"  {r.get('environment') or '(未设置)':12s} obs={int(r['count_count']):>10,}  "
              f"totalTokens={int(r['sum_totalTokens']):>15,}")


# ---------------- 子命令: analyze ----------------
def cmd_analyze(a):
    cred = load_cred(a.project)
    start, end = parse_window(a)
    outdir = Path(a.outdir); outdir.mkdir(parents=True, exist_ok=True)
    cli = Client(cred, a.workers)
    print(f"项目={a.project} env={a.env or '(全部)'} 窗口 {start:%Y-%m-%d} ~ {end:%Y-%m-%d} -> {outdir}")

    # 1) 逐 trace
    m = cli.sliced_groupby(start, end, ["traceId", "traceName"], slice_hours=a.slice_hours,
                           env=a.env, label="trace")
    with open(outdir / "per_trace.jsonl", "w", encoding="utf-8") as f:
        for (tid, name), d in m.items():
            f.write(json.dumps({"traceId": tid, "traceName": name or "(unnamed)", **d},
                               ensure_ascii=False) + "\n")
    print(f"  per_trace: {len(m):,} 条")

    # 2) 逐 session (仅携带 sessionId 的 trace)
    m = cli.sliced_groupby(start, end, ["sessionId", "traceName"], slice_hours=a.slice_hours,
                           env=a.env, label="session")
    n_null = sum(d["count_count"] for k, d in m.items() if not k[0])
    with open(outdir / "per_session.jsonl", "w", encoding="utf-8") as f:
        for (sid, name), d in m.items():
            if not sid: continue
            f.write(json.dumps({"sessionId": sid, "traceName": name or "(unnamed)", **d},
                               ensure_ascii=False) + "\n")
    print(f"  per_session: {len(m):,} 条 (剔除空 sessionId GENERATION {n_null:,} 条)")

    # 3) 按 traceName 全窗口一次聚合(权威口径, 含分布与时延)
    q = base_filters_and_q(start, end, a.env)
    q["dimensions"] = [{"field": "traceName"}]
    q["metrics"] = ([{"measure": "count", "aggregation": "count"}] +
                    [{"measure": x, "aggregation": "sum"} for x in MEASURES[1:]] +
                    [{"measure": "totalTokens", "aggregation": "avg"},
                     {"measure": "totalTokens", "aggregation": "p95"},
                     {"measure": "totalTokens", "aggregation": "max"},
                     {"measure": "latency", "aggregation": "avg"}])
    by_name = cli.metrics(q)
    json.dump(by_name, open(outdir / "by_name.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  by_name: {len(by_name)} 个 trace name")

    # 4) 模型维度 + name × 模型
    q = base_filters_and_q(start, end, a.env)
    q["dimensions"] = [{"field": "providedModelName"}]
    q["metrics"] = ([{"measure": "count", "aggregation": "count"}] +
                    [{"measure": x, "aggregation": "sum"} for x in MEASURES[1:]])
    json.dump(cli.metrics(q), open(outdir / "by_model.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    q = base_filters_and_q(start, end, a.env)
    q["dimensions"] = [{"field": "traceName"}, {"field": "providedModelName"}]
    q["metrics"] = [{"measure": "count", "aggregation": "count"},
                    {"measure": "totalTokens", "aggregation": "sum"}]
    json.dump(cli.metrics(q), open(outdir / "name_model.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # 5) 按天 × name / 模型
    q = base_filters_and_q(start, end, a.env)
    q["dimensions"] = [{"field": "traceName"}]
    q["timeDimension"] = {"field": "startTime", "granularity": "day"}
    q["metrics"] = [{"measure": "totalTokens", "aggregation": "sum"}]
    json.dump(cli.metrics(q), open(outdir / "daily_name.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    q["dimensions"] = [{"field": "providedModelName"}]
    json.dump(cli.metrics(q), open(outdir / "daily_model.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("  daily_name / daily_model / name_model 完成")

    # 6) 可选: traces 列表元数据(慢, 数百页)
    if a.with_traces_list:
        pages, page, n = [], 1, 0
        while True:
            params = {"limit": 100, "page": page,
                      "fromTimestamp": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                      "toTimestamp": end.strftime("%Y-%m-%dT%H:%M:%S.") + f"{end.microsecond//1000:03d}Z"}
            if a.env: params["environment"] = a.env
            d = cli._get("/traces", params)
            rows = d.get("data", [])
            with open(outdir / "traces_meta.jsonl", "a", encoding="utf-8") as f:
                for t in rows:
                    f.write(json.dumps({k: t.get(k) for k in
                                        ("id", "name", "sessionId", "timestamp", "latency", "totalCost")},
                                       ensure_ascii=False) + "\n")
            n += len(rows)
            total_pages = d.get("meta", {}).get("totalPages", 1)
            print(f"  traces_meta: page {page}/{total_pages}", flush=True)
            if page >= total_pages: break
            page += 1
        print(f"  traces_meta: {n:,} 条")

    json.dump({"project": a.project, "env": a.env, "from": start.isoformat(), "to": end.isoformat(),
               "fetched_at": datetime.now().isoformat() + "Z", "fetch_stats": cli.stats,
               "traces": len(m)},
              open(outdir / "summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"完成: {json.dumps(cli.stats)}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("creds-set")
    sp.add_argument("--project", required=True); sp.add_argument("--host", required=True)
    sp.add_argument("--public-key", required=True); sp.add_argument("--secret-key", required=True)
    sp.set_defaults(fn=cmd_creds_set)

    sp = sub.add_parser("creds-list"); sp.set_defaults(fn=cmd_creds_list)

    for name in ("envs", "analyze"):
        sp = sub.add_parser(name)
        sp.add_argument("--project", required=True)
        sp.add_argument("--env", default=None, help="环境过滤(如 prod), 缺省=全部环境")
        sp.add_argument("--days", type=int, default=60, help="回看天数(默认60), 与 --from/--to 二选一")
        sp.add_argument("--from", dest="from_", default=None, help="起始日 YYYY-MM-DD (UTC)")
        sp.add_argument("--to", default=None, help="结束日 YYYY-MM-DD (UTC, 含当天)")
        if name == "envs":
            sp.set_defaults(fn=cmd_envs)
        else:
            sp.add_argument("--outdir", default=None)
            sp.add_argument("--workers", type=int, default=3)
            sp.add_argument("--slice-hours", type=int, default=12)
            sp.add_argument("--with-traces-list", action="store_true",
                            help="额外抓取 traces 列表元数据(逐页, 慢)")
            sp.set_defaults(fn=cmd_analyze)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
