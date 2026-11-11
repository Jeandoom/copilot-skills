#!/usr/bin/env python3
"""audit-agent Langfuse 直连客户端 — v2 observations 取数与运行耗时配对。

Maycur 自托管 v4.33 events_only 环境：v1 端点（/api/public/traces、/api/public/observations、
langfuse-cli 任意 api-version）均已 404，唯一可用路径：
GET /api/public/v2/observations?...（必须带 fields=io 才返回 input/output）。
取数口径权威：../../maycur-ai-log-analyzer/references/langfuse-access.md（实例矩阵 /
cursor 分页 / traceId 三体系）。本脚本与 langfuse_api.py（log-analyzer）同构，分页/字段
逻辑必须两处同步改，改后按 references 第 6 节跑对拍（--limit 1000 vs --limit 5 总数一致）。

用法:
  # 按 traceId 全量拉取（兼容旧直调用法；cursor 续页 + 完整性断言）
  fetch_trace.py --trace-id ID [--project P] [--days N] [--limit N] [--out F]

  # 无 traceId 时的运行耗时配对：按子串命中观测，按 traceId 聚合出每轮运行根单元的
  # start/end/耗时/level，与调用方超时阈值比大小定性（口径见 references 第 3 节）
  fetch_trace.py pair --contains SUB [--name NAME] [--project P]
                    [--days N | --from ISO --to ISO] [--limit N] [--out F]

项目凭据读 ~/.langfuse/credentials.json（默认项目 ai-audit = TS 审核链；
aix-py = PROD 共享 Python 链，credentials_cli env langfuse 默认导出的是它）。

输出 JSON：{traceId, host, project, time_window, observation_count, observations:[...]}。
input/output 为原始字符串时尽力 json.loads，成功则替换为对象（顶层 io_policy 说明口径）。
observations 模式 stdout 打印节点树摘要，供直接阅读定位。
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
FIELDS = "core,basic,io,usage,metadata"
MAX_PAGES = 200


def load_credentials(project: str) -> dict:
    with open(DEFAULT_CREDENTIALS, encoding="utf-8") as f:
        data = json.load(f)
    projects = data.get("projects") or data
    if project not in projects:
        raise SystemExit(f"[fetch_trace] credentials 中无项目 {project}，可用：{sorted(projects)}"
                         f"（注意 credentials_cli env langfuse 默认导出 aix-py，见 references 第 1 节）")
    entry = projects[project]
    for key in ("host", "public_key", "secret_key"):
        if not entry.get(key):
            raise SystemExit(f"[fetch_trace] 项目 {project} 缺少 {key}")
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
        raise SystemExit(f"[fetch_trace] HTTP {e.code} {body or e.reason}"
                         f"（检查凭据/时间窗/fields，口径见 langfuse-access.md）") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"[fetch_trace] 网络错误: {e.reason}") from None


def _iter_pages(host: str, auth: str, base_params: dict, page_size: int):
    """cursor 续页迭代（page 参数无效，见 references 第 3 节）。

    停止条件：本页不足 limit（末页）/ 无 cursor / 首条与上页重复（cursor 未生效）。
    与 langfuse_api.py 的 _iter_pages 同构，改动必须两处同步。
    """
    cursor, pages, prev_first_id = None, 0, None
    while True:
        params = dict(base_params, limit=str(page_size))
        if cursor:
            params["cursor"] = cursor
        data = _get(host, auth, params)
        if isinstance(data, dict) and data.get("message"):
            raise SystemExit(f"[fetch_trace] API 返回错误：{data['message']}")
        batch = data.get("data", [])
        if pages > 0 and batch and batch[0].get("id") == prev_first_id:
            raise SystemExit("[fetch_trace] cursor 未生效（翻页重复返回首页）——"
                             "分页口径可能已变化，核对 langfuse-access.md")
        yield batch, pages + 1
        pages += 1
        prev_first_id = batch[0].get("id") if batch else None
        cursor = (data.get("meta") or {}).get("cursor")
        if not batch or len(batch) < page_size or not cursor:
            return
        if pages >= MAX_PAGES:
            raise SystemExit(f"[fetch_trace] 已取 {pages} 页仍未结束，中止防死循环")


def fetch_all(host: str, auth: str, trace_id: str, from_ts: str, to_ts: str,
              limit: int = 1000) -> tuple[list, dict]:
    """cursor 续页拉全量，返回 (observations, 分页统计)。"""
    items: list = []
    pages_total = 0
    for batch, pages in _iter_pages(host, auth, {
        "traceId": trace_id,
        "fields": FIELDS,
        "fromStartTime": from_ts,
        "toStartTime": to_ts,
    }, limit):
        items.extend(batch)
        pages_total = pages
    return items, {"pages": pages_total, "cursor_used": pages_total > 1}


def try_parse_io(observations: list) -> None:
    for obs in observations:
        for side in ("input", "output"):
            value = obs.get(side)
            if isinstance(value, str) and value.strip():
                try:
                    obs[side] = json.loads(value)
                except (ValueError, TypeError):
                    pass


def print_tree(observations: list) -> None:
    def sort_key(o):
        return o.get("startTime") or ""

    print(f"{'startTime':<24} {'type':<11} {'id':<9} {'parent':<9} name")
    for o in sorted(observations, key=sort_key):
        start = (o.get("startTime") or "")[:23]
        print(f"{start:<24} {str(o.get('type')):<11} {str(o.get('id'))[:8]:<9} "
              f"{str(o.get('parentObservationId') or '-')[:8]:<9} {o.get('name')}")


def cmd_observations(args) -> int:
    cred = load_credentials(args.project)
    auth = base64.b64encode(f"{cred['public_key']}:{cred['secret_key']}".encode()).decode()
    now = datetime.now(timezone.utc)
    from_ts = (now - timedelta(days=args.days)).strftime("%Y-%m-%dT00:00:00.000Z")
    to_ts = (now + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59.999Z")

    observations, page_info = fetch_all(cred["host"], auth, args.trace_id, from_ts, to_ts,
                                        limit=args.limit)
    if not observations:
        raise SystemExit(f"[fetch_trace] 0 个 observation：确认 traceId 与时间窗（--days），"
                         f"及项目是否为 {args.project}（当前 pk 前缀 {cred['public_key'][:16]}）")
    try_parse_io(observations)

    doc = {
        "traceId": args.trace_id,
        "host": cred["host"],
        "project": args.project,
        "time_window": {"fromStartTime": from_ts, "toStartTime": to_ts},
        "io_policy": "input/output 已尽力 json.loads，解析失败处保留原始字符串",
        "pagination": {"mode": "cursor(meta.cursor)", "page_size": args.limit, **page_info},
        "observation_count": len(observations),
        "observations": observations,
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print(f"saved -> {args.out} ({len(observations)} observations, "
              f"{page_info['pages']} pages @ limit={args.limit})")

    print(f"trace {args.trace_id} @ {cred['host']} ({args.project})")
    print_tree(observations)
    return 0


def cmd_pair(args) -> int:
    """运行耗时配对：命中子串的观测按 traceId 聚合，输出每轮运行的 start/end/耗时。

    与 langfuse_api.py 的 cmd_pair 同构，改动必须两处同步。
    """
    cred = load_credentials(args.project)
    auth = base64.b64encode(f"{cred['public_key']}:{cred['secret_key']}".encode()).decode()
    now = datetime.now(timezone.utc)
    if args.from_ts or args.to_ts:
        from_ts = args.from_ts or (now - timedelta(days=7)).strftime("%Y-%m-%dT00:00:00.000Z")
        to_ts = args.to_ts or (now + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59.999Z")
    else:
        from_ts = (now - timedelta(days=args.days)).strftime("%Y-%m-%dT00:00:00.000Z")
        to_ts = (now + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59.999Z")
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
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # 兼容旧直调用法：无子命令时按 observations 模式解析
    parser.add_argument("--trace-id", help="traceId（observations 模式必填）")
    parser.add_argument("--out", help="输出 JSON 路径（缺省仅打印摘要）")
    parser.add_argument("--project", default="ai-audit")
    parser.add_argument("--days", type=int, default=7,
                        help="时间窗：today-days ~ today+1（UTC），默认 7 天")
    parser.add_argument("--limit", type=int, default=1000,
                        help="单页条数（默认 1000；调小可强制验证多页翻页）")

    sub = parser.add_subparsers(dest="cmd")
    pp = sub.add_parser("pair", help="运行耗时配对（每轮 start/end/耗时，与超时阈值比大小）")
    pp.add_argument("--contains", nargs="*", required=True,
                    help="input/metadata 需包含的子串（系统内部标识，非对外编号）")
    pp.add_argument("--name", help="可选：只统计指定运行根单元名（不传则按 traceId 聚合全部命中观测）")
    pp.add_argument("--project", default="ai-audit")
    pp.add_argument("--days", type=int, default=7)
    pp.add_argument("--from", dest="from_ts")
    pp.add_argument("--to", dest="to_ts")
    pp.add_argument("--limit", type=int, default=1000)
    pp.add_argument("--out")
    pp.set_defaults(func=cmd_pair)

    args = parser.parse_args(argv)
    if args.cmd == "pair":
        return args.func(args)
    if not args.trace_id:
        parser.error("--trace-id 必填（或使用 pair 子命令，-h 看用法）")
    return cmd_observations(args)


if __name__ == "__main__":
    sys.exit(main())
