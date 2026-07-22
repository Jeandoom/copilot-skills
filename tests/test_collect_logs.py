"""log-analyzer collect_logs.py 测试（clue.md 解析 + traceId 提取 + 物料组装）。"""

import importlib.util
import json
from pathlib import Path

import pytest


def _load():
    spec = importlib.util.spec_from_file_location(
        "collect_logs",
        Path("skills/maycur-ai-analyzer/log-analyzer/scripts/collect_logs.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_CLUE_MD = """# Bug 线索：用户登录报错

## 元信息
- bug_id: bug-20260721-login
- created_at: 2026-07-21T10:00:00
- 来源: 对话

## 现象
用户登录报错

## 关键字段
- entCode: EC001
- 单据号: BX20260721001
- 环境: prod  推断来源: 用户明确
- 异常代码: NullPointerException
- 异常提示: Cannot invoke method on null
- traceId: abc123def456abcd

## 时间窗
- from: 2026-07-19T10:00:00  to: 2026-07-21T10:00:00
- 计算依据: 默认48h

## 日志查询建议
- 路径: 查日志（sls + langfuser）
"""


_CLUE_MD_MINIMAL = """# Bug 线索：test

## 关键字段
- entCode: 无
- 单据号: 无
- 环境: sit  推断来源: 堆栈推断
- 异常代码: 无
- 异常提示: 无
- traceId: 无

## 时间窗
- from: 2026-07-19T10:00:00  to: 2026-07-21T10:00:00
"""


# ---------- Task 1: parse_clue_md ----------

def test_parse_clue_md_full(tmp_path):
    m = _load()
    p = tmp_path / "clue.md"
    p.write_text(_CLUE_MD, encoding="utf-8")
    c = m.parse_clue_md(str(p))
    assert c["trace_id"] == "abc123def456abcd"
    assert c["ent_code"] == "EC001"
    assert c["bill_no"] == "BX20260721001"
    assert c["env"] == "prod"  # 后缀 "推断来源" 被剥离
    assert c["keywords"] == ["NullPointerException", "Cannot invoke method on null"]
    assert c["time_window"]["from"] == "2026-07-19T10:00:00"
    assert c["time_window"]["to"] == "2026-07-21T10:00:00"


def test_parse_clue_md_none_values_become_empty(tmp_path):
    m = _load()
    p = tmp_path / "clue.md"
    p.write_text(_CLUE_MD_MINIMAL, encoding="utf-8")
    c = m.parse_clue_md(str(p))
    assert c["trace_id"] == ""  # "无" → 空串
    assert c["ent_code"] == ""
    assert c["bill_no"] == ""
    assert c["env"] == "sit"
    assert c["keywords"] == []  # 两个都"无" → 空列表


def test_parse_clue_md_missing_file_raises(tmp_path):
    m = _load()
    with pytest.raises((FileNotFoundError, OSError)):
        m.parse_clue_md(str(tmp_path / "nonexistent.md"))


# ---------- Task 1: extract_trace_ids ----------

def test_extract_trace_ids_finds_16_and_32_hex():
    m = _load()
    logs = [
        {"content": "error traceId=80c6ca996caa6cf4 at ..."},
        {"msg": "request id aabbccddeeff00112233445566778899 failed"},
        {"content": "no trace id here"},
    ]
    ids = m.extract_trace_ids(logs)
    assert "80c6ca996caa6cf4" in ids  # 16 位
    assert "aabbccddeeff00112233445566778899" in ids  # 32 位


def test_extract_trace_ids_dedup_preserves_order():
    m = _load()
    logs = [
        {"x": "trace 80c6ca996caa6cf4"},
        {"y": "again 80c6ca996caa6cf4 and aabbccddeeff0011"},
        {"z": "first 80c6ca996caa6cf4"},
    ]
    ids = m.extract_trace_ids(logs)
    assert ids == ["80c6ca996caa6cf4", "aabbccddeeff0011"]


def test_extract_trace_ids_empty_logs():
    m = _load()
    assert m.extract_trace_ids([]) == []
    assert m.extract_trace_ids([{"content": "no hex here"}]) == []


# ---------- Task 1: assemble_artifact ----------

def test_assemble_artifact_sls_extracts_ids():
    m = _load()
    conditions = {"trace_id": "", "ent_code": "EC1", "keywords": ["NPE"]}
    raw = [{"content": "trace=80c6ca996caa6cf4 err"}, {"content": "x"}]
    art = m.assemble_artifact(conditions, raw, extract_ids=True)
    assert art["query_conditions"] == conditions
    assert art["discovered_trace_ids"] == ["80c6ca996caa6cf4"]
    assert art["row_count"] == 2
    assert art["raw_data"] == raw


def test_assemble_artifact_langfuse_no_id_extraction():
    m = _load()
    conditions = {"trace_id": "abc123"}
    raw = [{"id": "abc123", "name": "gen"}]
    art = m.assemble_artifact(conditions, raw, extract_ids=False)
    assert art["discovered_trace_ids"] == []  # langfuse 不提取
    assert art["row_count"] == 1


def test_assemble_artifact_empty_raw():
    m = _load()
    art = m.assemble_artifact({}, [], extract_ids=True)
    assert art["row_count"] == 0
    assert art["discovered_trace_ids"] == []
    assert art["raw_data"] == []


# ---------- Task 2: main CLI ----------

def test_main_orchestration_mode(tmp_path):
    m = _load()
    (tmp_path / "clue.md").write_text(_CLUE_MD, encoding="utf-8")
    (tmp_path / "lf.json").write_text(
        json.dumps([{"id": "abc123def456abcd", "name": "gen"}]), encoding="utf-8")
    (tmp_path / "sls.json").write_text(
        json.dumps([{"content": "trace=80c6ca996caa6cf4 err"}]), encoding="utf-8")
    out_dir = tmp_path / "logs"
    code = m.main([
        "--clue", str(tmp_path / "clue.md"),
        "--langfuse-result", str(tmp_path / "lf.json"),
        "--sls-result", str(tmp_path / "sls.json"),
        "--output-dir", str(out_dir),
    ])
    assert code == 0
    lf = json.loads((out_dir / "langfuse-trace.json").read_text(encoding="utf-8"))
    sls = json.loads((out_dir / "sls-logs.json").read_text(encoding="utf-8"))
    assert lf["query_conditions"]["trace_id"] == "abc123def456abcd"
    assert lf["row_count"] == 1
    assert lf["discovered_trace_ids"] == []
    assert sls["row_count"] == 1
    assert sls["discovered_trace_ids"] == ["80c6ca996caa6cf4"]


def test_main_independent_mode_sls_only(tmp_path):
    m = _load()
    (tmp_path / "sls.json").write_text(
        json.dumps([{"content": "trace=aabbccddeeff0011"}]), encoding="utf-8")
    out_dir = tmp_path / "logs"
    code = m.main([
        "--conditions", '{"trace_id":"","ent_code":"EC1","keywords":["NPE"]}',
        "--sls-result", str(tmp_path / "sls.json"),
        "--output-dir", str(out_dir),
    ])
    assert code == 0
    lf = json.loads((out_dir / "langfuse-trace.json").read_text(encoding="utf-8"))
    assert lf["row_count"] == 0  # 无 langfuse 结果
    sls = json.loads((out_dir / "sls-logs.json").read_text(encoding="utf-8"))
    assert sls["row_count"] == 1
    assert sls["discovered_trace_ids"] == ["aabbccddeeff0011"]


def test_main_missing_result_files(tmp_path):
    m = _load()
    (tmp_path / "clue.md").write_text(_CLUE_MD, encoding="utf-8")
    out_dir = tmp_path / "logs"
    code = m.main([
        "--clue", str(tmp_path / "clue.md"),
        "--output-dir", str(out_dir),
    ])
    assert code == 0
    lf = json.loads((out_dir / "langfuse-trace.json").read_text(encoding="utf-8"))
    sls = json.loads((out_dir / "sls-logs.json").read_text(encoding="utf-8"))
    assert lf["row_count"] == 0
    assert sls["row_count"] == 0


def test_main_clue_and_conditions_mutex(tmp_path):
    m = _load()
    (tmp_path / "clue.md").write_text(_CLUE_MD, encoding="utf-8")
    code = m.main([
        "--clue", str(tmp_path / "clue.md"),
        "--conditions", '{"trace_id":"x"}',
        "--output-dir", str(tmp_path),
    ])
    assert code == 1


def test_main_neither_clue_nor_conditions(tmp_path):
    m = _load()
    code = m.main(["--output-dir", str(tmp_path)])
    assert code == 1


def test_main_langfuse_dict_result_unwrapped(tmp_path):
    """langfuse_query.py trace --id 输出单 dict（非 list）→ 应包成 list。"""
    m = _load()
    (tmp_path / "clue.md").write_text(_CLUE_MD, encoding="utf-8")
    (tmp_path / "lf.json").write_text(
        json.dumps({"id": "abc123def456abcd", "observations": []}), encoding="utf-8")
    out_dir = tmp_path / "logs"
    code = m.main([
        "--clue", str(tmp_path / "clue.md"),
        "--langfuse-result", str(tmp_path / "lf.json"),
        "--output-dir", str(out_dir),
    ])
    assert code == 0
    lf = json.loads((out_dir / "langfuse-trace.json").read_text(encoding="utf-8"))
    assert lf["row_count"] == 1  # 单 dict → 包成 1 元素 list
