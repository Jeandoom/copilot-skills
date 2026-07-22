"""langfuser 查询脚本测试（非平凡逻辑：凭据加载 + ISO 解析 + 环境提取 + 翻页 + ERROR 检测）。"""

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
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
    """造一个最小 trace mock。"""
    t = mock.MagicMock()
    t.metadata = metadata
    for k, v in kw.items():
        setattr(t, k, v)
    return t


def _make_obs(**kw):
    """造一个最小 observation mock。"""
    o = mock.MagicMock()
    defaults = {
        "id": "obs-1",
        "name": "gen",
        "type": "GENERATION",
        "status": "OK",
        "start_time": None,
        "end_time": None,
        "level": "DEFAULT",
        "status_message": "",
    }
    defaults.update(kw)
    for k, v in defaults.items():
        setattr(o, k, v)
    return o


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
