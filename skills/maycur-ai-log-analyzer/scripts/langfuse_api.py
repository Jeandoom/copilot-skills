#!/usr/bin/env python3
"""log-analyzer Langfuse 直连客户端 — v2 observations 取数与兜底扫描。

取数口径权威：../references/langfuse-access.md（实例矩阵 / fields / cursor 分页 /
traceId 三体系 / 降级路径）。本脚本与其同构实现 fetch_trace.py（audit-agent）必须同步维护，
改分页逻辑后按 references 第 6 节跑对拍（--limit 1000 vs --limit 5 总数一致）。

子命令:
  observations --trace-id ID [--project P] [--days N | --from ISO --to ISO]
               [--limit N] [--out F]      按 traceId 全量拉取（cursor 续页 + 完整性断言）
  scan        [--name NAME] [--contains SUB...] [--ent CODE] [--project P]
              [--days N | --from ISO --to ISO] [--limit N] [--max-hits N] [--out F]
                                          无 traceId 时的兜底扫描（name 过滤 + input 子串匹配）
  pair        --contains SUB [--name NAME] [--project P] [--days N | --from ISO --to ISO]
              [--out F]                   运行耗时配对：按子串命中观测，按 traceId 聚合出每轮
                                          运行根单元的 start/end/耗时/level（与调用方超时阈值
                                          比大小定性；口径见 references 第 3 节「运行耗时配对」）

项目凭据读 ~/.langfuse/credentials.json（aix-py=PROD 共享链默认；ai-audit=TS 审核链）。
"""
import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_CREDENTIALS = os.path.join(os.path.expanduser("~"), ".langfuse", "credentials.json")
SCAN_FIELDS = "core,basic,io"
MAX_PAGES = 200


def load_credentials(project: str) -> dict:
    with open(DEFAULT_CREDENTIALS, encoding="utf-8") as f:
        data = json.load(f)
    projects = data.get("projects") or data
    if project not in projects:
        raise SystemExit(f"[langfuse_api] credentials 中无项目 {project}，可用：{sorted(projects)}"
                         f"（注意 credentials_cli env langfuse 默认是 aix-py，见 references 第 1 节）")
    entry = projects[project]
    for key in ("host", "public_key", "secret_key"):
        if not entry.get(key):
            raise SystemExit(f"[langfuse_api] 项目 {project} 缺少 {key}")
    return entry


def _get(host: str, auth: str, params: dict) -> dict:
    url = f"{host}/api/public/v2/observations?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": "Basic " + auth})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        raise SystemExit(f"[langfuse_api] HTTP {e.code} {body or e.reason}"
                         f"（口径见 references/langfuse-access.md）") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"[langfuse_api] 网络错误: {e.reason}") from None


def _iter_pages(host: str, auth: str, base_params: dict, page_size: int):
    """cursor 续页迭代（page 参数无效，见 references 第 3 节）。"""
    cursor, pages, prev_first_id = None, 0, None
    while True:
        params = dict(base_params, limit=str(page_size))
        if cursor:
            params["cursor"] = cursor
        data = _get(host, auth, params)
        if isinstance(data, dict) and data.get("message"):
            raise SystemExit(f"[langfuse_api] API 返回错误：{data['message']}")
        batch = data.get("data", [])
        if pages > 0 and batch and batch[0].get("id") == prev_first_id:
            raise SystemExit("[langfuse_api] cursor 未生效（翻页重复返回首页）——"
                             "分页口径可能已变化，核对 references/langfuse-access.md")
        yield batch, pages + 1
        pages += 1
        prev_first_id = batch[0].get("id") if batch else None
        cursor = (data.get("meta") or {}).get("cursor")
        if not batch or len(batch) < page_size or not cursor:
            return
        if pages >= MAX_PAGES:
            raise SystemExit(f"[langfuse_api] 已取 {pages} 页仍未结束，中止防死循环")


def _time_window(args) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    if args.from_ts or args.to_ts:
        return (args.from_ts or (now - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00.000Z"),
                args.to_ts or (now + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59.999Z"))
    days = args.days
    return ((now - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00.000Z"),
            (now + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59.999Z"))


def _try_parse_io(obs: dict) -> None:
    for side in ("input", "output"):
        value = obs.get(side)
        if isinstance(value, str) and value.strip():
            try:
                obs[side] = json.loads(value)
            except (ValueError, TypeError):
                pass


def cmd_observations(args) -> int:
    cred = load_credentials(args.project)
    auth = base64.b64encode(f"{cred['public_key']}:{cred['secret_key']}".encode()).decode()
    from_ts, to_ts = _time_window(args)
    items: list = []
    pages_total = 0
    for batch, pages in _iter_pages(cred["host"], auth, {
        "traceId": args.trace_id,
        "fields": "core,basic,io,usage,metadata",
        "fromStartTime": from_ts,
        "toStartTime": to_ts,
    }, args.limit):
        items.extend(batch)
        pages_total = pages
    if not items:
        print(f"❌ 0 个 observation：核对 traceId、时间窗（{from_ts} ~ {to_ts}）、项目（{args.project}，"
              f"pk {cred['public_key'][:16]}）与 references 第 5 节降级顺序", file=sys.stderr)
        return 1
    for obs in items:
        _try_parse_io(obs)
    doc = {
        "traceId": args.trace_id,
        "host": cred["host"],
        "project": args.project,
        "time_window": {"fromStartTime": from_ts, "toStartTime": to_ts},
        "pagination": {"mode": "cursor(meta.cursor)", "page_size": args.limit, "pages": pages_total},
        "observation_count": len(items),
        "observations": items,
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print(f"saved -> {args.out} ({len(items)} observations, {pages_total} pages @ limit={args.limit})")
    else:
        for o in sorted(items, key=lambda x: x.get("startTime") or ""):
            print(f"{(o.get('startTime') or '')[:23]:<24} {str(o.get('type')):<11} "
                  f"{str(o.get('id'))[:8]:<9} {o.get('name')}")
    return 0


def cmd_scan(args) -> int:
    cred = load_credentials(args.project)
    auth = base64.b64encode(f"{cred['public_key']}:{cred['secret_key']}".encode()).decode()
    from_ts, to_ts = _time_window(args)
    params = {"fields": SCAN_FIELDS, "fromStartTime": from_ts, "toStartTime": to_ts}
    if args.name:
        params["name"] = args.name

    hits, scanned, matched_by = [], 0, 0
    for batch, _ in _iter_pages(cred["host"], auth, params, args.limit):
        scanned += len(batch)
        for obs in batch:
            blob = json.dumps(obs.get("input"), ensure_ascii=False, default=str) \
                if not isinstance(obs.get("input"), str) else obs["input"]
            terms = list(args.contains or []) + ([args.ent] if args.ent else [])
            if terms and not any(t and t in blob for t in terms):
                continue
            matched_by += 1
            if len(hits) < args.max_hits:
                _try_parse_io(obs)
                hits.append({"id": obs.get("id"), "traceId": obs.get("traceId"),
                             "name": obs.get("name"), "startTime": obs.get("startTime"),
                             "type": obs.get("type"),
                             "input_brief": blob[:300] if isinstance(blob, str) else blob})
        if matched_by >= args.max_hits:
            break

    doc = {"query": {"name": args.name, "contains": args.contains, "ent": args.ent,
                     "project": args.project, "time_window": {"from": from_ts, "to": to_ts}},
           "scanned_count": scanned, "matched_count": matched_by,
           "hits": hits}
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"扫描 {scanned} 条（name={args.name or '-'}），命中 {matched_by} 条"
          f"{'，明细已截断保存前 ' + str(len(hits)) + ' 条' if len(hits) < matched_by else ''}")
    for h in hits[:20]:
        print(f"  {(h['startTime'] or '')[:19]} trace={str(h['traceId'])[:12]} {h['name']}")
    if matched_by == 0:
        print("⚠️ 0 命中：按 references 第 5 节降级顺序检查（pk 项目 → 时间窗 → name 过滤 → all-node 兜底 → 回 SLS）")
        return 1
    return 0


def cmd_pair(args) -> int:
    """运行耗时配对：命中子串的观测按 traceId 聚合，输出每轮运行的 start/end/耗时。"""
    cred = load_credentials(args.project)
    auth = base64.b64encode(f"{cred['public_key']}:{cred['secret_key']}".encode()).decode()
    from_ts, to_ts = _time_window(args)
    # metadata 必带：部分节点（如 LangGraph 子节点）的关联标识只落在 metadata，
    # 少请求 metadata 会漏配早期节点导致耗时偏短（FB-144285 验证期踩坑）
    params = {"fields": "core,basic,io,metadata", "fromStartTime": from_ts, "toStartTime": to_ts}
    if args.name:
        params["name"] = args.name

    def _ts(s):
        return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None

    runs: dict[str, dict] = {}
    scanned = 0
    for batch, _ in _iter_pages(cred["host"], auth, params, args.limit):
        scanned += len(batch)
        for obs in batch:
            blob = json.dumps({"i": obs.get("input"), "m": obs.get("metadata")},
                              ensure_ascii=False, default=str) \
                if not isinstance(obs.get("input"), str) else str(obs.get("input"))
            if args.contains and not any(t and t in blob for t in args.contains):
                continue
            tid = obs.get("traceId") or "?"
            start, end = _ts(obs.get("startTime")), _ts(obs.get("endTime"))
            if not start:
                continue
            run = runs.setdefault(tid, {"traceId": tid, "start": start, "end": start,
                                        "level": obs.get("level") or "DEFAULT",
                                        "statusMessage": obs.get("statusMessage") or "",
                                        "nodes": 0})
            run["nodes"] += 1
            # API 按 startTime 降序返回，必须显式取 min/max（setdefault 首条是最晚节点）
            if start < run["start"]:
                run["start"] = start
            if end and end > run["end"]:
                run["end"] = end
                run["level"] = obs.get("level") or run["level"]
                run["statusMessage"] = obs.get("statusMessage") or run["statusMessage"]

    rows = sorted(runs.values(), key=lambda r: r["start"])
    doc = {"query": {"contains": args.contains, "name": args.name, "project": args.project,
                     "time_window": {"from": from_ts, "to": to_ts}},
           "scanned_count": scanned, "run_count": len(rows),
           "runs": [{"traceId": r["traceId"], "start": r["start"].isoformat(),
                     "end": r["end"].isoformat(),
                     "duration_seconds": int((r["end"] - r["start"]).total_seconds()),
                     "level": r["level"], "statusMessage": r["statusMessage"][:200],
                     "nodes": r["nodes"]} for r in rows]}
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"扫描 {scanned} 条观测，配出 {len(rows)} 轮运行：")
    for r in rows:
        dur = int((r["end"] - r["start"]).total_seconds())
        print(f"  {r['start'].astimezone().isoformat(timespec='seconds')}  "
              f"{dur:>6}s  [{r['level']}]  {r['statusMessage'][:60]}  "
              f"trace={r['traceId'][:12]} nodes={r['nodes']}")
    print("比对口径：成功轮耗时全部 ≥ 调用方超时阈值 ⇒ 结构性错配（调阈值/切异步）；"
          "横跨阈值两侧 ⇒ 偶发慢。0 轮 = 换 --contains 关键字或扩时间窗。")
    return 0 if rows else 1


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    p = argparse.ArgumentParser(description="Langfuse v2 直连（口径见 references/langfuse-access.md）")
    sub = p.add_subparsers(dest="cmd", required=True)

    po = sub.add_parser("observations", help="按 traceId 全量拉取")
    po.add_argument("--trace-id", required=True)
    po.add_argument("--project", default="aix-py")
    po.add_argument("--days", type=int, default=7)
    po.add_argument("--from", dest="from_ts")
    po.add_argument("--to", dest="to_ts")
    po.add_argument("--limit", type=int, default=1000)
    po.add_argument("--out")
    po.set_defaults(func=cmd_observations)

    ps = sub.add_parser("scan", help="无 traceId 兜底扫描")
    ps.add_argument("--name", help="节点名过滤（如 fetch_reimburse / audit-task-agent）")
    ps.add_argument("--contains", nargs="*", help="input 需包含的子串（单据号等）")
    ps.add_argument("--ent", help="租户 entCode")
    ps.add_argument("--project", default="aix-py")
    ps.add_argument("--days", type=int, default=7)
    ps.add_argument("--from", dest="from_ts")
    ps.add_argument("--to", dest="to_ts")
    ps.add_argument("--limit", type=int, default=1000, help="单页条数")
    ps.add_argument("--max-hits", type=int, default=50)
    ps.add_argument("--out")
    ps.set_defaults(func=cmd_scan)

    pp = sub.add_parser("pair", help="运行耗时配对（每轮 start/end/耗时，与超时阈值比大小）")
    pp.add_argument("--contains", nargs="*", required=True,
                    help="input/metadata 需包含的子串（系统内部标识，非对外编号）")
    pp.add_argument("--name", help="可选：只统计指定运行根单元名（不传则按 traceId 聚合全部命中观测）")
    pp.add_argument("--project", default="aix-py")
    pp.add_argument("--days", type=int, default=7)
    pp.add_argument("--from", dest="from_ts")
    pp.add_argument("--to", dest="to_ts")
    pp.add_argument("--limit", type=int, default=1000)
    pp.add_argument("--out")
    pp.set_defaults(func=cmd_pair)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
