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
