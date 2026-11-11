#!/usr/bin/env python3
"""bug-clue-analyzer 收集脚本：必填校验 + 时间窗 + 产出 clue.md / {tb_id}.md。"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path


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
        log_note = "有 traceId，优先按 traceId 查 langfuse + slser"
        missing = "无"
    else:
        log_note = "无 traceId，按主关键字查 sls + langfuse"
        missing = "traceId 待 log-analyzer 从 trace 提取（可选）"

    # 工单历史线索（通用类别：历史结论/ID映射/配置参数/关联标识）
    history = data.get("history_clues") or []
    if history:
        hist_lines = "\n".join(f"- {h}" for h in history)
        hist_section = f"""## 工单历史线索（下游必读，禁止重复排查已定事实）
{hist_lines}

- 原始动态/评论: {"tb_activities.json（同目录）" if data.get("_activities_saved") else "未保存原文"}
"""
    elif src == "tb":
        hist_section = """## 工单历史线索
- （未提取：补跑 ListTaskActivitiesV3 后由调用方追加 history_clues）
"""
    else:
        hist_section = ""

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
- 路径: 查日志（sls + langfuse）
- 主关键字: {kw_line}
- 备注: {log_note}
{hist_section}
## 缺失信息
{missing}
"""


def render_tb_md(tb_raw: dict, tb_id: str) -> str:
    """渲染 {tb_id}.md —— TB 完整信息文档。防御性提取，字段缺失则省略。"""
    def g(*keys, default=""):
        cur = tb_raw
        for k in keys:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(k)
        return cur if cur is not None else default

    title = g("content") or g("title") or "(无标题)"
    note = g("note") or ""
    status = g("status", "name") or g("status") or ""
    created = g("created_at") or g("createdAt") or ""
    updated = g("updated_at") or g("updatedAt") or ""

    lines = [f"# TB {tb_id}", "", f"**标题**: {title}", ""]
    if status:
        lines += [f"**状态**: {status}", ""]
    if created:
        lines += [f"**创建时间**: {created}", ""]
    if updated:
        lines += [f"**更新时间**: {updated}", ""]
    cfs = tb_raw.get("customfields") if isinstance(tb_raw, dict) else None
    if isinstance(cfs, list) and cfs:
        lines += ["## 自定义字段", ""]
        for cf in cfs:
            if isinstance(cf, dict):
                lines.append(f"- {cf.get('name', '?')}: {cf.get('value', '')}")
        lines.append("")
    if note:
        lines += ["## 备注", "", note, ""]
    extra = {k: v for k, v in (tb_raw or {}).items()
             if k not in ("id", "content", "title", "note", "status", "created_at",
                          "createdAt", "updated_at", "updatedAt", "customfields")}
    if extra:
        lines += ["## 其他字段", ""]
        for k, v in extra.items():
            lines.append(f"- {k}: {v}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    p = argparse.ArgumentParser(description="bug-clue 收集：校验+时间窗+产出")
    p.add_argument("--input", required=True, help="payload JSON 文件路径（或 - 读 stdin）")
    p.add_argument("--activities-file", default=None,
                   help="（可选）工单动态/评论原始 JSON；提供则复制为 <output_dir>/tb_activities.json")
    args = p.parse_args(argv)

    if args.input == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(args.input).read_text(encoding="utf-8")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"❌ payload 不是合法 JSON（{e}）：检查 --input 文件是否被截断/编码异常", file=sys.stderr)
        return 1
    if not isinstance(payload, dict):
        print("❌ payload 顶层必须是对象（{\"fields\": {...}, ...}）", file=sys.stderr)
        return 1
    if not payload.get("output_dir"):
        print("❌ payload 缺少 output_dir", file=sys.stderr)
        return 1

    fields = payload.get("fields", {})
    ok, missing = validate_fields(fields)
    if not ok:
        print("❌ 必填校验失败，缺失: " + ", ".join(missing), file=sys.stderr)
        print("   请向用户索取上述字段（除非已获取 traceId）", file=sys.stderr)
        return 1

    source = payload.get("source", "dialogue")
    occurred = fields.get("发生时间") or None
    tw = compute_time_window(source, occurred)

    out_dir = Path(payload["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.activities_file:
        try:
            activities = json.loads(Path(args.activities_file).read_text(encoding="utf-8"))
            (out_dir / "tb_activities.json").write_text(
                json.dumps(activities, ensure_ascii=False, indent=1), encoding="utf-8")
            payload["_activities_saved"] = True
        except (OSError, json.JSONDecodeError) as e:
            print(f"⚠️ activities-file 读取失败（忽略，不阻断）: {e}", file=sys.stderr)

    (out_dir / "clue.md").write_text(render_clue_md(payload, tw), encoding="utf-8")

    if source == "tb" and payload.get("tb_id") and payload.get("tb_raw"):
        (out_dir / f"{payload['tb_id']}.md").write_text(
            render_tb_md(payload["tb_raw"], payload["tb_id"]), encoding="utf-8")

    print(f"✅ clue.md 已生成（时间窗 {tw[0]} ~ {tw[1]}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
