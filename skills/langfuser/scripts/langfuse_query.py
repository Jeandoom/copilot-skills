#!/usr/bin/env python3
"""langfuser 查询辅助 — 封装 Langfuse SDK 调用样板，避免重复踩坑。

子命令:
  trace   --id <trace_id>                          单 trace 详情（含 observations）
  traces  --from <ISO> --to <ISO> [过滤选项]        列 trace（自动翻页）
  errors  --from <ISO> --to <ISO> [--env E]        错误定位（list + 逐条 get + ERROR 检测）
  session --id <session_id>                        session 查询

踩坑见 SKILL.md「SDK 踩坑记录」。输出 JSON。
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

# 共享凭证包路径
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from credentials.store import get_credential


def _load_credentials() -> dict:
    """从共享 .env 读 Langfuse 凭据（LANGFUSE_PUBLIC_KEY/SECRET_KEY/HOST）。"""
    return {
        "public_key": get_credential("LANGFUSE", "PUBLIC_KEY"),
        "secret_key": get_credential("LANGFUSE", "SECRET_KEY"),
        "host": get_credential("LANGFUSE", "HOST"),
    }


def init_client():
    """构造 Langfuse 客户端。lazy import SDK（避免测试时强依赖）。"""
    from langfuse import Langfuse
    return Langfuse(**_load_credentials())


def parse_iso_range(frm: str, to: str) -> tuple[datetime, datetime]:
    """ISO 字符串 → (start, end) datetime。naive 输入自动加 UTC。"""
    def _parse(s: str) -> datetime:
        dt = datetime.fromisoformat(s.replace("Z", ""))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    return _parse(frm), _parse(to)


def extract_env(trace) -> str:
    """从 trace.metadata 嵌套路径取 langfuse.environment。缺失返回空串。"""
    md = getattr(trace, "metadata", None)
    if not isinstance(md, dict):
        return ""
    ra = md.get("resourceAttributes", {})
    if not isinstance(ra, dict):
        return ""
    return ra.get("langfuse.environment", "") or ""


def _iso(dt) -> str:
    """datetime/str → ISO 字符串。None → 空串。"""
    if dt is None:
        return ""
    if isinstance(dt, datetime):
        return dt.isoformat()
    return str(dt)


def _summarize_obs(o) -> dict:
    """observation 对象 → 可序列化 dict。usage 是 Pydantic Model，用 getattr。"""
    usage = getattr(o, "usage", None)
    return {
        "id": getattr(o, "id", "") or "",
        "name": getattr(o, "name", "") or "",
        "type": getattr(o, "type", "") or "",
        "status": getattr(o, "status", "") or "",
        "start_time": _iso(getattr(o, "start_time", None)),
        "end_time": _iso(getattr(o, "end_time", None)),
        "level": getattr(o, "level", "") or "",
        "status_message": getattr(o, "status_message", "") or "",
        "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
        "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
    }


def summarize_trace(trace, with_observations: bool = True) -> dict:
    """trace 对象 → 可序列化 dict。"""
    result = {
        "id": getattr(trace, "id", "") or "",
        "name": getattr(trace, "name", "") or "",
        "session_id": getattr(trace, "session_id", None) or "",
        "user_id": getattr(trace, "user_id", None) or "",
        "timestamp": _iso(getattr(trace, "timestamp", None)),
        "env": extract_env(trace),
    }
    if with_observations:
        obs_list = getattr(trace, "observations", None) or []
        result["observations"] = [_summarize_obs(o) for o in obs_list]
    return result


def cmd_trace(args) -> None:
    """场景 1：单 trace 详情（含 observations）。"""
    lf = init_client()
    trace = lf.api.trace.get(trace_id=args.id)
    print(json.dumps(summarize_trace(trace), ensure_ascii=False, indent=2))


def cmd_traces(args) -> None:
    """列 trace，自动翻页（page=N）+ 环境过滤 + limit 截断。

    踩坑：next_page_token 始终 None，必须用 page=N 整数翻页。
    list 返回的 trace 不含完整 observations——这里只输出摘要。
    """
    lf = init_client()
    frm, to = parse_iso_range(args.frm, args.to)
    env_filter = (args.env or "").strip().upper()
    limit = args.limit if args.limit and args.limit > 0 else 100

    kw = {"limit": 100, "from_timestamp": frm, "to_timestamp": to}
    if getattr(args, "name", None):
        kw["name"] = args.name
    if getattr(args, "tag", None):
        kw["tags"] = [args.tag]
    if getattr(args, "session", None):
        kw["session_id"] = args.session
    if getattr(args, "user", None):
        kw["user_id"] = args.user

    collected = []
    page = 0
    total_pages = 1
    while page < total_pages and len(collected) < limit:
        page += 1
        result = lf.api.trace.list(page=page, **kw)
        traces = getattr(result, "data", None) or []
        meta = getattr(result, "meta", None)
        if meta is not None:
            total_pages = getattr(meta, "total_pages", 1) or 1
        for t in traces:
            if env_filter and extract_env(t).upper() != env_filter:
                continue
            collected.append(summarize_trace(t, with_observations=False))
            if len(collected) >= limit:
                break

    print(json.dumps({"total": len(collected), "traces": collected},
                     ensure_ascii=False, indent=2))


def cmd_errors(args) -> None:
    """场景 3：错误定位。list + 逐条 trace.get + ERROR 检测。

    踩坑：list 返回的 observations 是字符串 ID，必须 trace.get 拿对象才能查 status。
    环境过滤在 trace.get 前做（基于 list 返回的 metadata），避免无谓的 get 调用。
    """
    lf = init_client()
    frm, to = parse_iso_range(args.frm, args.to)
    env_filter = (args.env or "").strip().upper()
    limit = args.limit if args.limit and args.limit > 0 else 50

    kw = {"limit": 100, "from_timestamp": frm, "to_timestamp": to}

    errors = []
    page = 0
    total_pages = 1
    while page < total_pages and len(errors) < limit:
        page += 1
        result = lf.api.trace.list(page=page, **kw)
        list_traces = getattr(result, "data", None) or []
        meta = getattr(result, "meta", None)
        if meta is not None:
            total_pages = getattr(meta, "total_pages", 1) or 1

        for t in list_traces:
            if len(errors) >= limit:
                break
            t_env = extract_env(t)
            if env_filter and t_env.upper() != env_filter:
                continue
            # list 返回的 observations 是字符串 ID，必须 get 拿对象
            detail = lf.api.trace.get(trace_id=getattr(t, "id", ""))
            for obs in (getattr(detail, "observations", None) or []):
                if getattr(obs, "status", "") == "ERROR":
                    errors.append({
                        "trace_id": getattr(detail, "id", "") or "",
                        "trace_name": getattr(detail, "name", "") or "",
                        "obs_id": getattr(obs, "id", "") or "",
                        "obs_name": getattr(obs, "name", "") or "",
                        "status_message": getattr(obs, "status_message", "") or "",
                        "env": t_env,
                        "timestamp": _iso(getattr(obs, "start_time", None)),
                    })
                    if len(errors) >= limit:
                        break

    print(json.dumps({"total_errors": len(errors), "errors": errors},
                     ensure_ascii=False, indent=2))
