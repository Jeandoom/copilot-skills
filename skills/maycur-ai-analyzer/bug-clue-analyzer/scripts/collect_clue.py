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


def render_clue_md(data: dict, time_window: tuple[str, str]) -> str:
    """渲染 clue.md。"""
    fields = data.get("fields", {})
    trace_id = (fields.get("traceId") or "").strip()
    ent = fields.get("entCode") or "无"
    bill = fields.get("单据号") or "无"
    env = fields.get("环境") or "未知"
    env_src = fields.get("env_source") or "未标注"
    code = fields.get("异常代码") or "无"
    hint = fields.get("异常提示") or "无"
    src = data.get("source", "dialogue")
    src_label = f"TB:{data['tb_id']}" if src == "tb" and data.get("tb_id") else "对话"

    kws = [k for k in [fields.get("entCode"), fields.get("单据号"),
                       fields.get("异常代码"), fields.get("异常提示")] if (k or "").strip()]
    kw_line = " / ".join(kws) if kws else "（无）"

    if trace_id:
        log_note = "有 traceId，优先按 traceId 查 langfuser + slser"
        missing = "无"
    else:
        log_note = "无 traceId，按主关键字查 sls + langfuser"
        missing = "traceId 待 log-analyzer 从 trace 提取（可选）"

    return f"""# Bug 线索：{data.get('summary') or data.get('bug_id', '')}

## 元信息
- bug_id: {data.get('bug_id', '')}
- created_at: {datetime.now().isoformat(timespec='seconds')}
- 来源: {src_label}

## 现象
{data.get('summary') or '（未提供）'}

## 关键字段
- entCode: {ent}
- 单据号: {bill}
- 环境: {env}  推断来源: {env_src}
- 异常代码: {code}
- 异常提示: {hint}
- traceId: {trace_id or '无'}

## 时间窗
- from: {time_window[0]}  to: {time_window[1]}
- 计算依据: {'TB发生时间-1天' if src == 'tb' else '默认48h'}

## 日志查询建议
- 路径: 查日志（sls + langfuser）
- 主关键字: {kw_line}
- 备注: {log_note}

## 缺失信息
{missing}
"""
