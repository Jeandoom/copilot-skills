"""langfuser 查询脚本测试（非平凡逻辑：凭据加载 + ISO 解析 + 环境提取 + 翻页 + ERROR 检测）。"""

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest


def _load(name="langfuse_q"):
    """从源文件加载模块（不依赖 sys.path 配置）。每次重新加载避免状态泄漏。"""
    spec = importlib.util.spec_from_file_location(
        name,
        Path("skills/langfuser/scripts/langfuse_query.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _make_trace(metadata=None, **kw):
    """造一个最小 trace（SimpleNamespace 避免 MagicMock 属性污染）。"""
    defaults = {
        "id": "t1", "name": "", "session_id": "", "user_id": "",
        "timestamp": None, "metadata": metadata, "observations": [],
    }
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def _make_obs(**kw):
    """造一个最小 observation。"""
    defaults = {
        "id": "obs-1", "name": "gen", "type": "GENERATION",
        "status": "OK", "start_time": None, "end_time": None,
        "level": "DEFAULT", "status_message": "", "usage": None,
    }
    defaults.update(kw)
    return SimpleNamespace(**defaults)


# ---------- Task 1: _load_credentials ----------

def test_load_credentials_maps_fields():
    m = _load()
    fake = {"PUBLIC_KEY": "pk-1", "SECRET_KEY": "sk-2", "HOST": "https://x"}
    with mock.patch.object(m, "get_credential",
                           side_effect=lambda name, field: fake[field]):
        c = m._load_credentials()
    assert c == {"public_key": "pk-1", "secret_key": "sk-2", "host": "https://x"}


# ---------- Task 1: parse_iso_range ----------

def test_parse_iso_range_basic():
    m = _load()
    frm, to = m.parse_iso_range("2026-07-20T00:00:00", "2026-07-21T00:00:00")
    assert isinstance(frm, datetime) and isinstance(to, datetime)
    assert frm.tzinfo is not None and to.tzinfo is not None
    assert to > frm


def test_parse_iso_range_naive_adds_utc():
    m = _load()
    frm, _ = m.parse_iso_range("2026-07-20T00:00:00", "2026-07-21T00:00:00")
    assert frm.tzinfo == timezone.utc


def test_parse_iso_range_keeps_explicit_tz():
    m = _load()
    frm, _ = m.parse_iso_range("2026-07-20T00:00:00+08:00", "2026-07-21T00:00:00+08:00")
    assert frm.utcoffset().total_seconds() == 8 * 3600


def test_parse_iso_range_z_suffix():
    m = _load()
    frm, _ = m.parse_iso_range("2026-07-20T00:00:00Z", "2026-07-21T00:00:00Z")
    assert frm.tzinfo == timezone.utc


# ---------- Task 1: extract_env ----------

def test_extract_env_from_nested():
    m = _load()
    t = _make_trace({"resourceAttributes": {"langfuse.environment": "SIT"}})
    assert m.extract_env(t) == "SIT"


def test_extract_env_missing_key_returns_empty():
    m = _load()
    t = _make_trace({"resourceAttributes": {}})
    assert m.extract_env(t) == ""


def test_extract_env_no_metadata_returns_empty():
    m = _load()
    t = _make_trace(None)
    assert m.extract_env(t) == ""


def test_extract_env_metadata_not_dict():
    m = _load()
    t = _make_trace("not a dict")
    assert m.extract_env(t) == ""


# ---------- Task 2: cmd_trace ----------

def _make_usage(**kw):
    defaults = {"prompt_tokens": 100, "completion_tokens": 50}
    defaults.update(kw)
    return SimpleNamespace(**defaults)


def test_cmd_trace_outputs_full_json(capsys):
    m = _load()
    obs = _make_obs(
        id="o1", name="gen1", type="GENERATION", status="OK",
        start_time=datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 7, 20, 10, 1, tzinfo=timezone.utc),
        level="DEFAULT", status_message="",
        usage=_make_usage(prompt_tokens=200, completion_tokens=80),
    )
    trace = _make_trace(
        id="t1", name="my-trace",
        session_id="s1", user_id="u1",
        timestamp=datetime(2026, 7, 20, 9, 55, tzinfo=timezone.utc),
        metadata={"resourceAttributes": {"langfuse.environment": "SIT"}},
        observations=[obs],
    )
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.get.return_value = trace
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_trace(mock.MagicMock(id="t1"))
    out = capsys.readouterr().out
    import json
    data = json.loads(out)
    assert data["id"] == "t1"
    assert data["name"] == "my-trace"
    assert data["session_id"] == "s1"
    assert data["env"] == "SIT"
    assert data["timestamp"].startswith("2026-07-20")
    assert len(data["observations"]) == 1
    o = data["observations"][0]
    assert o["id"] == "o1" and o["status"] == "OK"
    assert o["prompt_tokens"] == 200 and o["completion_tokens"] == 80


def test_cmd_trace_empty_observations(capsys):
    m = _load()
    trace = _make_trace(id="t2", name="x", observations=[])
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.get.return_value = trace
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_trace(mock.MagicMock(id="t2"))
    import json
    data = json.loads(capsys.readouterr().out)
    assert data["observations"] == []


# ---------- Task 3: cmd_traces ----------

def _make_list_result(traces, total_pages=1):
    """造 api.trace.list 返回：data + meta.total_pages。"""
    return SimpleNamespace(data=traces, meta=SimpleNamespace(total_pages=total_pages))


def _traces_args(**overrides):
    """造 cmd_traces 的 args 默认值（避免 MagicMock 污染）。"""
    defaults = {
        "frm": "2026-07-20T00:00:00", "to": "2026-07-21T00:00:00",
        "env": "", "name": None, "tag": None, "session": None, "user": None,
        "limit": 100, "with_observations": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_cmd_traces_paginates_multiple_pages(capsys):
    m = _load()
    pages = [
        _make_list_result([_make_trace(id="t1"), _make_trace(id="t2")], total_pages=2),
        _make_list_result([_make_trace(id="t3")], total_pages=2),
    ]
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.side_effect = pages
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args())
    import json
    assert fake_lf.api.trace.list.call_count == 2
    data = json.loads(capsys.readouterr().out)
    assert len(data["traces"]) == 3
    assert data["total"] == 3


def test_cmd_traces_env_filter(capsys):
    m = _load()
    traces = [
        _make_trace(id="t1", metadata={"resourceAttributes": {"langfuse.environment": "SIT"}}),
        _make_trace(id="t2", metadata={"resourceAttributes": {"langfuse.environment": "PROD"}}),
        _make_trace(id="t3", metadata={"resourceAttributes": {"langfuse.environment": "SIT"}}),
    ]
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(traces, total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args(env="SIT"))
    import json
    data = json.loads(capsys.readouterr().out)
    assert len(data["traces"]) == 2
    assert all(t["env"] == "SIT" for t in data["traces"])


def test_cmd_traces_limit_truncation(capsys):
    m = _load()
    traces = [_make_trace(id=f"t{i}") for i in range(10)]
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(traces, total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args(limit=5))
    import json
    data = json.loads(capsys.readouterr().out)
    assert len(data["traces"]) == 5


def test_cmd_traces_with_observations_fetches_detail(capsys):
    """--with-observations → 逐条 trace.get 拿对象，输出含 observations。"""
    m = _load()
    import json
    list_traces = [_make_trace(id="t1"), _make_trace(id="t2")]
    obs = _make_obs(id="o1", name="gen", type="GENERATION", status="OK")
    def fake_get(trace_id):
        return _make_trace(id=trace_id, observations=[obs])
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(list_traces, total_pages=1)
    fake_lf.api.trace.get.side_effect = fake_get
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args(with_observations=True))
    assert fake_lf.api.trace.get.call_count == 2
    data = json.loads(capsys.readouterr().out)
    assert all("observations" in t for t in data["traces"])
    assert data["traces"][0]["observations"][0]["id"] == "o1"


def test_cmd_traces_with_observations_lazy_env_filter(capsys):
    """flag + env 过滤 → 只对 env 命中的 trace 调 get（lazy）。"""
    m = _load()
    list_traces = [
        _make_trace(id="t1", metadata={"resourceAttributes": {"langfuse.environment": "SIT"}}),
        _make_trace(id="t2", metadata={"resourceAttributes": {"langfuse.environment": "PROD"}}),
    ]
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(list_traces, total_pages=1)
    fake_lf.api.trace.get.side_effect = lambda trace_id: _make_trace(id=trace_id, observations=[])
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args(env="SIT", with_observations=True))
    # 只 t1 命中 SIT → 只 1 次 get
    assert fake_lf.api.trace.get.call_count == 1


def test_cmd_traces_default_no_get_calls(capsys):
    """默认（不带 flag）→ 不调 trace.get。"""
    m = _load()
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result([_make_trace(id="t1")], total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_traces(_traces_args())
    fake_lf.api.trace.get.assert_not_called()


# ---------- Task 4: cmd_errors ----------

def _errors_args(**overrides):
    defaults = {
        "frm": "2026-07-20T00:00:00", "to": "2026-07-21T00:00:00",
        "env": "", "limit": 50,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_cmd_errors_only_returns_error_traces(capsys):
    m = _load()
    import json
    list_traces = [_make_trace(id="t1"), _make_trace(id="t2")]
    err_obs = _make_obs(id="o1", name="gen", status="ERROR",
                        status_message="TimeoutException")
    ok_obs = _make_obs(id="o2", name="gen", status="OK")

    def fake_get(trace_id):
        if trace_id == "t1":
            return _make_trace(id="t1", name="trace-1", observations=[err_obs])
        return _make_trace(id="t2", name="trace-2", observations=[ok_obs])

    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(list_traces, total_pages=1)
    fake_lf.api.trace.get.side_effect = fake_get

    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_errors(_errors_args())

    data = json.loads(capsys.readouterr().out)
    assert data["total_errors"] == 1
    err = data["errors"][0]
    assert err["trace_id"] == "t1"
    assert err["obs_name"] == "gen"
    assert err["status_message"] == "TimeoutException"


def test_cmd_errors_env_filter_skips_non_env_traces(capsys):
    m = _load()
    import json
    list_traces = [
        _make_trace(id="t1", metadata={"resourceAttributes": {"langfuse.environment": "SIT"}}),
        _make_trace(id="t2", metadata={"resourceAttributes": {"langfuse.environment": "PROD"}}),
    ]
    err_obs = _make_obs(status="ERROR", status_message="x")

    def fake_get(trace_id):
        return _make_trace(id=trace_id, observations=[err_obs])

    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(list_traces, total_pages=1)
    fake_lf.api.trace.get.side_effect = fake_get

    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_errors(_errors_args(env="SIT"))

    # env_filter 在 trace.get 前过滤 → t2 不应触发 get
    assert fake_lf.api.trace.get.call_count == 1
    data = json.loads(capsys.readouterr().out)
    assert data["total_errors"] == 1
    assert data["errors"][0]["env"] == "SIT"


def test_cmd_errors_limit_truncation(capsys):
    m = _load()
    import json
    # 3 个 trace，每个有 2 个 ERROR observation → 共 6 个 error，limit=2 截断
    list_traces = [_make_trace(id=f"t{i}") for i in range(3)]
    err_obs = [_make_obs(id=f"e{j}", status="ERROR") for j in range(2)]

    def fake_get(trace_id):
        return _make_trace(id=trace_id, observations=err_obs)

    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result(list_traces, total_pages=1)
    fake_lf.api.trace.get.side_effect = fake_get

    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_errors(_errors_args(limit=2))

    data = json.loads(capsys.readouterr().out)
    assert data["total_errors"] == 2


# ---------- Task 5: cmd_session + main ----------

def test_cmd_session_sorts_by_timestamp(capsys):
    m = _load()
    import json
    t_late = _make_trace(id="t1", timestamp=datetime(2026, 7, 21, 10, tzinfo=timezone.utc))
    t_early = _make_trace(id="t2", timestamp=datetime(2026, 7, 20, 10, tzinfo=timezone.utc))
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result([t_late, t_early], total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        m.cmd_session(SimpleNamespace(id="s1", limit=50))
    data = json.loads(capsys.readouterr().out)
    assert data["session_id"] == "s1"
    assert data["traces"][0]["id"] == "t2"  # early 在前
    assert data["traces"][1]["id"] == "t1"


def test_main_trace_dispatch(capsys):
    m = _load()
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.get.return_value = _make_trace(id="x", observations=[])
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        code = m.main(["trace", "--id", "x"])
    assert code == 0
    fake_lf.api.trace.get.assert_called_once_with(trace_id="x")


def test_main_errors_dispatch(capsys):
    m = _load()
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result([], total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        code = m.main(["errors", "--from", "2026-07-20T00:00:00",
                       "--to", "2026-07-21T00:00:00"])
    assert code == 0


def test_main_traces_dispatch(capsys):
    m = _load()
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result([], total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        code = m.main(["traces", "--from", "2026-07-20T00:00:00",
                       "--to", "2026-07-21T00:00:00", "--env", "SIT"])
    assert code == 0


def test_main_session_dispatch(capsys):
    m = _load()
    fake_lf = mock.MagicMock()
    fake_lf.api.trace.list.return_value = _make_list_result([], total_pages=1)
    with mock.patch.object(m, "init_client", return_value=fake_lf):
        code = m.main(["session", "--id", "s1"])
    assert code == 0
