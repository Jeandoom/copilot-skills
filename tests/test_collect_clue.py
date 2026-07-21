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


# ===== Task 2: compute_time_window =====

def test_time_window_tb():
    m = _load()
    frm, to = m.compute_time_window("tb", "2026-07-20T14:30:00", now=datetime(2026, 7, 21, 10, 0))
    assert frm == "2026-07-19T14:30:00"
    assert to == "2026-07-20T14:30:00"


def test_time_window_dialogue_default_48h():
    m = _load()
    frm, to = m.compute_time_window("dialogue", None, now=datetime(2026, 7, 21, 10, 0))
    assert frm == "2026-07-19T10:00:00"
    assert to == "2026-07-21T10:00:00"


def test_time_window_tb_missing_occurred_falls_back_to_48h():
    m = _load()
    frm, to = m.compute_time_window("tb", None, now=datetime(2026, 7, 21, 10, 0))
    assert frm == "2026-07-19T10:00:00"


# ===== Task 3: render_clue_md =====

def test_render_clue_md_contains_all_fields():
    m = _load()
    data = {
        "bug_id": "bug-20260721-login", "source": "dialogue", "tb_id": "",
        "summary": "用户登录报错",
        "fields": {
            "entCode": "EC1", "单据号": "BX1", "环境": "prod",
            "异常代码": "NPE", "异常提示": "null obj",
            "traceId": "", "env_source": "用户明确",
        },
    }
    md = m.render_clue_md(data, ("2026-07-19T10:00:00", "2026-07-21T10:00:00"))
    assert "bug-20260721-login" in md
    assert "EC1" in md and "BX1" in md and "prod" in md
    assert "NPE" in md and "null obj" in md
    assert "查日志" in md
    assert "2026-07-19T10:00:00" in md and "2026-07-21T10:00:00" in md
    assert "用户登录报错" in md


def test_render_clue_md_trace_id_note():
    m = _load()
    data = {
        "bug_id": "b1", "source": "tb", "tb_id": "12345", "summary": "",
        "fields": {"traceId": "tr-1", "entCode": "EC1", "单据号": "", "环境": "sit",
                   "异常代码": "", "异常提示": "", "env_source": ""},
    }
    md = m.render_clue_md(data, ("2026-07-19T10:00:00", "2026-07-20T14:30:00"))
    assert "tr-1" in md
    assert "traceId" in md and "优先" in md
    assert "12345" in md


# ===== Task 4: render_tb_md =====

def test_render_tb_md_renders_known_fields():
    m = _load()
    tb_raw = {
        "id": "12345", "content": "登录失败", "note": "备注信息",
        "status": {"name": "进行中"}, "created_at": "2026-07-20T10:00:00",
        "updated_at": "2026-07-20T11:00:00",
        "customfields": [{"name": "entCode", "value": "EC1"}],
    }
    md = m.render_tb_md(tb_raw, "12345")
    assert "12345" in md
    assert "登录失败" in md
    assert "备注信息" in md
    assert "EC1" in md


def test_render_tb_md_handles_minimal():
    m = _load()
    md = m.render_tb_md({"id": "99", "content": "标题"}, "99")
    assert "99" in md and "标题" in md


# ===== Task 5: main =====

def _valid_payload(output_dir):
    return {
        "bug_id": "bug-20260721-x", "source": "dialogue", "tb_id": "", "summary": "登录报错",
        "fields": {"entCode": "EC1", "单据号": "BX1", "环境": "prod",
                   "异常代码": "", "异常提示": "", "traceId": "", "发生时间": "", "env_source": "用户明确"},
        "output_dir": str(output_dir),
    }


def test_main_writes_clue_md(tmp_path):
    m = _load()
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(_valid_payload(tmp_path / "clue")), encoding="utf-8")
    code = m.main(["--input", str(inp)])
    assert code == 0
    assert (tmp_path / "clue" / "clue.md").is_file()


def test_main_writes_tb_md_when_tb(tmp_path):
    m = _load()
    payload = _valid_payload(tmp_path / "clue")
    payload.update({"source": "tb", "tb_id": "12345",
                    "fields": {**payload["fields"], "发生时间": "2026-07-20T14:30:00"},
                    "tb_raw": {"id": "12345", "content": "TB标题"}})
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(payload), encoding="utf-8")
    code = m.main(["--input", str(inp)])
    assert code == 0
    assert (tmp_path / "clue" / "clue.md").is_file()
    assert (tmp_path / "clue" / "12345.md").is_file()


def test_main_validation_fail_exits_1(tmp_path, capsys):
    m = _load()
    payload = _valid_payload(tmp_path / "clue")
    payload["fields"] = {"entCode": "", "单据号": "", "环境": "", "异常代码": "",
                          "异常提示": "", "traceId": "", "发生时间": ""}
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(payload), encoding="utf-8")
    code = m.main(["--input", str(inp)])
    assert code == 1
    err = capsys.readouterr().err
    assert "entCode" in err
