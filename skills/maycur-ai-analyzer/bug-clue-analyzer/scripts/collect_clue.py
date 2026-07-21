#!/usr/bin/env python3
"""bug-clue-analyzer 收集脚本：必填校验 + 时间窗 + 产出 clue.md / {tb_id}.md。"""


def validate_fields(fields: dict) -> tuple[bool, list[str]]:
    """必填校验。traceId 非空→通过；否则需 entCode+环境+(单据号|异常信息)。"""
    if (fields.get("traceId") or "").strip():
        return True, []
    missing = []
    if not (fields.get("entCode") or "").strip():
        missing.append("entCode")
    if not (fields.get("环境") or "").strip():
        missing.append("环境")
    has_bill = (fields.get("单据号") or "").strip()
    has_anomaly = (fields.get("异常代码") or "").strip() or (fields.get("异常提示") or "").strip()
    if not has_bill and not has_anomaly:
        missing.append("单据号或异常信息")
    return (len(missing) == 0), missing


from datetime import datetime, timedelta


def compute_time_window(source: str, occurred_at, now=None) -> tuple[str, str]:
    """时间窗。有 TB 发生时间→from=occurred-1天, to=occurred；否则 now-48h~now。"""
    if now is None:
        now = datetime.now()
    if source == "tb" and occurred_at:
        occ = datetime.fromisoformat(str(occurred_at).replace("Z", ""))
        return (occ - timedelta(days=1)).isoformat(timespec="seconds"), occ.isoformat(timespec="seconds")
    return (now - timedelta(hours=48)).isoformat(timespec="seconds"), now.isoformat(timespec="seconds")
