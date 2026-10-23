#!/usr/bin/env python3
"""拉取 Langfuse trace 全部 observations（Maycur 自托管 v4.33 events_only 环境）。

v1 端点（/api/public/traces、/api/public/observations、langfuse-cli 任意 api-version）均已 404，
唯一可用路径：GET /api/public/v2/observations?traceId=...&fields=core,basic,io,usage,metadata
（必须带 fields=io 才返回 input/output）。
分页（2026-10-16 实测，口径权威见 maycur-ai-log-analyzer/references/langfuse-access.md）：
meta.cursor 传回 cursor 参数续页；page 参数无效——用 page 只会反复拿第一页。

输出 JSON：{traceId, host, project, time_window, observation_count, observations:[...]}。
input/output 为原始字符串时尽力 json.loads，成功则替换为对象（顶层 io_policy 说明口径）。
stdout 打印节点树摘要，供直接阅读定位。
"""
import argparse
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_CREDENTIALS = os.path.join(os.path.expanduser("~"), ".langfuse", "credentials.json")
FIELDS = "core,basic,io,usage,metadata"


def load_credentials(project: str) -> dict:
    with open(DEFAULT_CREDENTIALS, encoding="utf-8") as f:
        data = json.load(f)
    projects = data.get("projects") or data
    if project not in projects:
        raise SystemExit(f"[fetch_trace] credentials 中无项目 {project}，可用：{sorted(projects)}")
    entry = projects[project]
    for key in ("host", "public_key", "secret_key"):
        if not entry.get(key):
            raise SystemExit(f"[fetch_trace] 项目 {project} 缺少 {key}")
    return entry


def fetch_all(host: str, auth: str, trace_id: str, from_ts: str, to_ts: str,
              limit: int = 1000) -> tuple[list, dict]:
    """cursor 续页拉全量，返回 (observations, 分页统计)。

    停止条件：本页不足 limit（末页）/ 无 cursor / 首条与上页重复（cursor 未生效）。
    """
    items: list = []
    cursor, pages, prev_first_id = None, 0, None
    while True:
        params = {
            "traceId": trace_id,
            "fields": FIELDS,
            "fromStartTime": from_ts,
            "toStartTime": to_ts,
            "limit": str(limit),
        }
        if cursor:
            params["cursor"] = cursor
        url = f"{host}/api/public/v2/observations?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"Authorization": "Basic " + auth})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.load(resp)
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
        if isinstance(data, dict) and data.get("message"):
            raise SystemExit(f"[fetch_trace] API 返回错误：{data['message']}")
        batch = data.get("data", [])
        if pages > 0 and batch and batch[0].get("id") == prev_first_id:
            raise SystemExit("[fetch_trace] cursor 未生效（翻页重复返回首页）——"
                             "分页口径可能已变化，核对 langfuse-access.md")
        items.extend(batch)
        pages += 1
        prev_first_id = batch[0].get("id") if batch else None
        cursor = (data.get("meta") or {}).get("cursor")
        if not batch or len(batch) < limit or not cursor:
            break
        if pages >= 200:
            raise SystemExit(f"[fetch_trace] 已取 {pages} 页 {len(items)} 条仍未结束，中止防死循环")
    return items, {"pages": pages, "cursor_used": cursor is not None or pages > 1}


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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--out", help="输出 JSON 路径（缺省仅打印摘要）")
    parser.add_argument("--project", default="ai-audit")
    parser.add_argument("--days", type=int, default=7,
                        help="时间窗：today-days ~ today+1（UTC），默认 7 天")
    parser.add_argument("--limit", type=int, default=1000,
                        help="单页条数（默认 1000；调小可强制验证多页翻页）")
    args = parser.parse_args()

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


if __name__ == "__main__":
    main()
