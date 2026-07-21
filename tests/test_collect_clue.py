"""bug-clue-analyzer collect_clue.py 测试。"""

import importlib.util
import json
from datetime import datetime
from pathlib import Path


def _load():
    spec = importlib.util.spec_from_file_location(
        "collect_clue",
        Path("skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ===== Task 1: validate_fields =====

def test_validate_trace_id_passes():
    m = _load()
    ok, missing = m.validate_fields({"traceId": "abc123", "entCode": ""})
    assert ok is True and missing == []


def test_validate_all_required_present():
    m = _load()
    ok, missing = m.validate_fields({
        "traceId": "", "entCode": "EC1", "环境": "prod",
        "单据号": "BX1", "异常代码": "", "异常提示": "",
    })
    assert ok is True


def test_validate_anomaly_as_alternative_to_bill():
    m = _load()
    ok, _ = m.validate_fields({
        "traceId": "", "entCode": "EC1", "环境": "prod",
        "单据号": "", "异常代码": "", "异常提示": "NPE",
    })
    assert ok is True


def test_validate_missing_entcode():
    m = _load()
    ok, missing = m.validate_fields({
        "traceId": "", "entCode": "", "环境": "prod",
        "单据号": "BX1", "异常代码": "", "异常提示": "",
    })
    assert ok is False and "entCode" in missing


def test_validate_missing_env():
    m = _load()
    ok, missing = m.validate_fields({
        "traceId": "", "entCode": "EC1", "环境": "",
        "单据号": "BX1", "异常代码": "", "异常提示": "",
    })
    assert ok is False and "环境" in missing


def test_validate_missing_bill_and_anomaly():
    m = _load()
    ok, missing = m.validate_fields({
        "traceId": "", "entCode": "EC1", "环境": "prod",
        "单据号": "", "异常代码": "", "异常提示": "",
    })
    assert ok is False
    assert any("单据号" in x or "异常" in x for x in missing)
