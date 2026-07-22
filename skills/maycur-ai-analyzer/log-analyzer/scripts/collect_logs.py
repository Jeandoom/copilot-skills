#!/usr/bin/env python3
"""log-analyzer 物料组装脚本 — 读 clue.md + 查询结果 → 组装 logs/*.json。

不调任何外部 API（查询归 Claude + langfuser/slser skill）。只做：
  ① 解析 clue.md → query_conditions
  ② 从 SLS raw_data 正则提取 traceId
  ③ 组装统一 schema 的物料 JSON

调用方式见 SKILL.md。输出：langfuse-trace.json + sls-logs.json。
"""
import json
import re
import sys
from pathlib import Path

# Langfuse traceId 是 16 位 hex；分布式 traceId 可能 32 位。宽松匹配，下游验证。
TRACE_ID_RE = re.compile(r"\b[a-f0-9]{16,32}\b")

# clue.md 字段名 → 内部 key
_FIELD_MAP = {
    "entCode": "ent_code",
    "单据号": "bill_no",
    "环境": "env",
    "异常代码": "_code",
    "异常提示": "_hint",
    "traceId": "trace_id",
}


def _clean(v: str) -> str:
    """bug-clue 输出 '无' 表示空值 → 统一转空串。"""
    return "" if v == "无" else v


def parse_clue_md(path: str) -> dict:
    """解析 clue.md → query_conditions。

    依赖 bug-clue-analyzer 的固定 schema：
      ## 关键字段 节内：`- <key>: <value>` 行
      ## 时间窗 节内：`- from: <ISO>  to: <ISO>` 行
    """
    text = Path(path).read_text(encoding="utf-8")
    raw = {}
    for src_key in _FIELD_MAP:
        m = re.search(rf"^-\s*{re.escape(src_key)}:\s*(.+)$", text, re.MULTILINE)
        raw[src_key] = m.group(1).strip() if m else ""

    # 环境字段：剥离 "  推断来源: ..." 后缀
    env = raw.get("环境", "").split("  推断来源")[0].strip()

    # 时间窗：`- from: X  to: Y` 同行
    tw_from, tw_to = "", ""
    m = re.search(r"^-\s*from:\s*(\S+)\s+to:\s*(\S+)", text, re.MULTILINE)
    if m:
        tw_from, tw_to = m.group(1), m.group(2)

    keywords = [_clean(raw.get("异常代码", "")), _clean(raw.get("异常提示", ""))]
    keywords = [k for k in keywords if k]

    return {
        "trace_id": _clean(raw.get("traceId", "")),
        "ent_code": _clean(raw.get("entCode", "")),
        "bill_no": _clean(raw.get("单据号", "")),
        "env": _clean(env),
        "keywords": keywords,
        "time_window": {"from": tw_from, "to": tw_to},
    }


def extract_trace_ids(logs: list) -> list:
    """从 SLS raw_data 提取去重 traceId（保序）。

    遍历每个 dict 的所有字符串值，跑 TRACE_ID_RE。
    """
    seen: list[str] = []
    for log in logs:
        if not isinstance(log, dict):
            continue
        for value in log.values():
            if not isinstance(value, str):
                continue
            for m in TRACE_ID_RE.finditer(value):
                tid = m.group(0)
                if tid not in seen:
                    seen.append(tid)
    return seen


def assemble_artifact(conditions: dict, raw_data: list, extract_ids: bool = False) -> dict:
    """组装单个物料 JSON。

    extract_ids=True → 从 raw_data 提取 discovered_trace_ids（sls 物料）
    extract_ids=False → discovered_trace_ids=[]（langfuse 物料，本身按 traceId 查）
    """
    discovered = extract_trace_ids(raw_data) if extract_ids else []
    return {
        "query_conditions": conditions,
        "discovered_trace_ids": discovered,
        "row_count": len(raw_data),
        "raw_data": raw_data,
    }


def _read_result(path: str) -> list:
    """读查询结果 JSON 文件 → list。不存在/空/非JSON → []。

    支持的格式：
      - list（sls query / langfuse traces 直接输出）
      - dict（langfuse trace 单条）→ 包成 [dict]
      - {"data": list} / {"traces": list} / {"errors": list} → 解包
    """
    if not path:
        return []
    p = Path(path)
    if not p.is_file():
        return []
    text = p.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("data", "traces", "errors"):
            v = data.get(key)
            if isinstance(v, list):
                return v
        return [data]
    return []


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    import argparse
    p = argparse.ArgumentParser(description="log-analyzer 物料组装")
    p.add_argument("--clue", help="clue.md 路径（编排模式）")
    p.add_argument("--conditions", help="query_conditions JSON 字符串（独立模式）")
    p.add_argument("--langfuse-result", help="langfuse 查询结果 JSON 文件路径")
    p.add_argument("--sls-result", help="SLS 查询结果 JSON 文件路径")
    p.add_argument("--output-dir", required=True, help="物料输出目录")
    args = p.parse_args(argv)

    # 互斥校验：--clue 和 --conditions 必须二选一
    if args.clue and args.conditions:
        print("❌ --clue 和 --conditions 互斥，不能同时传", file=sys.stderr)
        return 1
    if not args.clue and not args.conditions:
        print("❌ 必须传 --clue（编排模式）或 --conditions（独立模式）之一", file=sys.stderr)
        return 1

    # 获取 query_conditions
    if args.clue:
        conditions = parse_clue_md(args.clue)
    else:
        conditions = json.loads(args.conditions)

    # 读查询结果（缺失 → 空列表）
    lf_raw = _read_result(args.langfuse_result)
    sls_raw = _read_result(args.sls_result)

    # 组装（langfuse 不提 traceId；sls 提取）
    lf_artifact = assemble_artifact(conditions, lf_raw, extract_ids=False)
    sls_artifact = assemble_artifact(conditions, sls_raw, extract_ids=True)

    # 写文件
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "langfuse-trace.json").write_text(
        json.dumps(lf_artifact, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "sls-logs.json").write_text(
        json.dumps(sls_artifact, ensure_ascii=False, indent=2), encoding="utf-8")

    sls_tid_count = len(sls_artifact["discovered_trace_ids"])
    print(f"✅ logs/langfuse-trace.json ({lf_artifact['row_count']} rows)")
    print(f"✅ logs/sls-logs.json ({sls_artifact['row_count']} rows, {sls_tid_count} traceIds)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
