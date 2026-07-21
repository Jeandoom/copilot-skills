"""slser 查询辅助脚本测试（非平凡逻辑：时间范围解析 + 平台检测）。"""

import importlib.util
import platform
import datetime
from pathlib import Path
from unittest import mock

import pytest


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_parse_range_today():
    m = _load("sls_q_today", "skills/slser/scripts/sls_query.py")
    frm, to = m.parse_range("today")
    assert frm <= to
    assert (to - frm) <= 24 * 3600  # 今天0点到现在，不超过一天


def test_parse_range_hours():
    m = _load("sls_q_hours", "skills/slser/scripts/sls_query.py")
    frm, to = m.parse_range("48h")
    assert to - frm == 48 * 3600


def test_parse_range_hour_window():
    m = _load("sls_q_win", "skills/slser/scripts/sls_query.py")
    frm, to = m.parse_range("9-11")
    assert 2 * 3600 < (to - frm) < 4 * 3600


def test_parse_range_invalid():
    m = _load("sls_q_bad", "skills/slser/scripts/sls_query.py")
    with pytest.raises(SystemExit):
        m.parse_range("bogus")


def test_ua_format():
    m = _load("sls_q_ua", "skills/slser/scripts/sls_query.py")
    ua = m._ua()
    assert ua.startswith("AlibabaCloud-Agent-Skills/alibabacloud-sls-query/")
    tail = ua.split("/")[-1]
    assert len(tail) == 32 and all(c in "0123456789abcdef" for c in tail)


def test_detect_platform():
    m = _load("inst_cli", "skills/slser/scripts/install_aliyun_cli.py")
    with mock.patch.object(platform, "system", return_value="Windows"):
        assert m.detect_platform() == "windows"
    with mock.patch.object(platform, "system", return_value="Darwin"):
        assert m.detect_platform() == "macos"
    with mock.patch.object(platform, "system", return_value="Linux"):
        assert m.detect_platform() == "linux"
