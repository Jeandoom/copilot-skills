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
