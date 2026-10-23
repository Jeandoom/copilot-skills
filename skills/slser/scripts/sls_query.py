#!/usr/bin/env python3
"""slser SLS 查询辅助 — 封装 aliyun CLI 调用样板，避免每次查询重复手敲。

子命令:
  projects                                  列可访问项目
  logstores --project P                     列项目下 logstore
  errors   --project P --logstore L [--range R] [--level]  错误聚合分析
            （默认全文关键字摸底；--level 用 logLevel:ERROR+className 前缀巡检口径，噪音小）
  query    --project P --logstore L --query "..." [--range R]  通用查询

--range 支持: today（今天0点起）、48h（最近N小时）、9-11（本地小时区间）。
常用错误分析用 errors；复杂/非常规 SQL 用 query 或委托 alibabacloud-sls-query skill。
"""
import argparse
import datetime
import json
import re
import secrets
import subprocess
import sys
from collections import Counter

UA_PREFIX = "AlibabaCloud-Agent-Skills/alibabacloud-sls-query"
# 全文搜索异常关键字（content 无索引，用不带字段名的全文检索）
ERR_KW = '("Exception" or "Error" or "Failed" or "Fail:" or "Traceback")'
# 巡检口径（2026-08-27 沉淀）：全库关键字扫描噪音极大（Exception/Error 48h 约 710 万条），
# 巡检主口径应为 logLevel: ERROR（健康基线≈0）；服务切分用 className 前缀
# （java: com.maycur.*，aix-py python: app.*）。tag 列 __tag__:__path__ 未建索引，不可搜索/聚合。
LEVEL_KW = "logLevel: ERROR"


def _ua() -> str:
    return f"{UA_PREFIX}/{secrets.token_hex(16)}"


def parse_range(r: str) -> tuple[int, int]:
    """range → (from_epoch, to_epoch)。today / NNh / H-H。"""
    now = datetime.datetime.now()
    to = int(now.timestamp())
    if r == "today":
        frm = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    elif r.endswith("h"):
        frm = int((now - datetime.timedelta(hours=int(r[:-1]))).timestamp())
    elif re.match(r"^\d+-\d+$", r):
        a, b = r.split("-")
        frm = int(now.replace(hour=int(a), minute=0, second=0, microsecond=0).timestamp())
        to = int(now.replace(hour=int(b), minute=59, second=59).timestamp())
    else:
        raise SystemExit(f"未知 range: {r}（支持 today / 48h / 9-11）")
    return frm, to


def run(project: str, logstore: str, query: str, frm: int, to: int, line: int = 100) -> list[dict]:
    """执行 get-logs-v2，返回 data 列表。"""
    cmd = ["aliyun", "sls", "get-logs-v2", "--project", project, "--logstore", logstore,
           "--from", str(frm), "--to", str(to), "--query", query,
           "--line", str(line), "--user-agent", _ua()]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode != 0:
        raise SystemExit(f"aliyun 调用失败:\n{r.stderr[:500]}")
    return json.loads(r.stdout).get("data", [])


def cmd_projects(a):
    r = subprocess.run(["aliyun", "sls", "list-project", "--user-agent", _ua()],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode != 0:
        raise SystemExit(r.stderr[:500])
    for p in json.loads(r.stdout).get("projects", []):
        print(p["projectName"])


def cmd_logstores(a):
    r = subprocess.run(["aliyun", "sls", "list-log-stores", "--project", a.project,
                        "--user-agent", _ua()], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode != 0:
        raise SystemExit(r.stderr[:500])
    for s in json.loads(r.stdout).get("logstores", []):
        print(s)


def cmd_errors(a):
    frm, to = parse_range(a.range)
    mode = "logLevel:ERROR" if a.level else "全文关键字"
    print(f"=== {a.project}/{a.logstore} 异常分析 range={a.range} mode={mode} ===\n")
    if a.level:
        err = run(a.project, a.logstore, f"{LEVEL_KW} | SELECT count(*) as e", frm, to, 1)
        print(f"logLevel:ERROR 共 {err[0]['e'] if err else 0} 条（健康基线≈0）\n")

        print("--- 按 className 顶级包前缀 Top 10（服务切分）---")
        for r in run(a.project, a.logstore,
                     f"{LEVEL_KW} | SELECT regexp_extract(className, '[^\\\\.]+') as pkg, count(*) as c "
                     "GROUP BY pkg ORDER BY c DESC LIMIT 10",
                     frm, to, 1):
            print(f"  {r['pkg']:<24} {r['c']}")

        print("\n--- 按小时 ---")
        for r in run(a.project, a.logstore,
                     f"{LEVEL_KW} | SELECT date_trunc('hour', from_unixtime(__time__)) as h, count(*) as c "
                     "GROUP BY h ORDER BY h", frm, to, 1):
            print(f"  {r['h']:<24} {r['c']}")

        print("\n--- 典型错误样本 ---")
        for r in run(a.project, a.logstore, LEVEL_KW, frm, to, 8):
            c = (r.get("content") or r.get("message") or "").strip()
            print(f"  [{r.get('className', '?')}] {c[:160]}")
        print("\n（切分到具体服务：把 pkg 换成完整前缀，如 className: com.maycur.* 或 className: app.* 再细分）")
        return

    total = run(a.project, a.logstore, "* | SELECT count(*) as total", frm, to, 1)
    err = run(a.project, a.logstore, f"{ERR_KW} | SELECT count(*) as e", frm, to, 1)
    print(f"总量 {total[0]['total'] if total else 0}  含异常关键字 {err[0]['e'] if err else 0}\n")

    print("--- 按来源机器 Top 10 ---")
    for r in run(a.project, a.logstore,
                 f"{ERR_KW} | SELECT __source__ as ip, count(*) as c GROUP BY ip ORDER BY c DESC LIMIT 10",
                 frm, to, 1):
        print(f"  {r['ip']:<20} {r['c']}")

    print("\n--- 按小时 ---")
    for r in run(a.project, a.logstore,
                 f"{ERR_KW} | SELECT date_trunc('hour', from_unixtime(__time__)) as h, count(*) as c "
                 "GROUP BY h ORDER BY h", frm, to, 1):
        print(f"  {r['h']:<24} {r['c']}")

    print("\n--- 典型错误样本（按内容前缀归类）---")
    samples = run(a.project, a.logstore, ERR_KW, frm, to, 50)
    cats: Counter = Counter()
    rep: dict[str, str] = {}
    for log in samples:
        c = (log.get("content") or "").strip()
        key = c[:80] if c else "(空)"
        cats[key] += 1
        rep.setdefault(key, c)
    for k, n in cats.most_common(8):
        print(f"  [{n}x] {rep[k][:160]}")


def cmd_query(a):
    frm, to = parse_range(a.range)
    rows = run(a.project, a.logstore, a.query, frm, to, a.line)
    print(json.dumps(rows, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    p = argparse.ArgumentParser(description="slser SLS 查询辅助")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("projects").set_defaults(func=cmd_projects)

    pl = sub.add_parser("logstores")
    pl.add_argument("--project", required=True)
    pl.set_defaults(func=cmd_logstores)

    pe = sub.add_parser("errors")
    pe.add_argument("--project", required=True)
    pe.add_argument("--logstore", required=True)
    pe.add_argument("--range", default="today")
    pe.add_argument("--level", action="store_true",
                    help="巡检口径：logLevel: ERROR + className 前缀切分（噪音小；"
                         "默认全文关键字模式噪音大，仅用于全量摸底）")
    pe.set_defaults(func=cmd_errors)

    pq = sub.add_parser("query")
    pq.add_argument("--project", required=True)
    pq.add_argument("--logstore", required=True)
    pq.add_argument("--query", required=True)
    pq.add_argument("--range", default="48h")
    pq.add_argument("--line", type=int, default=100)
    pq.set_defaults(func=cmd_query)

    a = p.parse_args(argv)
    a.func(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
