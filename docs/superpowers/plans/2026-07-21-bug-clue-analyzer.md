# maycur-ai-bug-clue-analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 bug-clue-analyzer skill——`collect_clue.py` 脚本（必填校验+时间窗+产出）+ SKILL.md 流程（TB/对话双收集）。

**Architecture:** Claude 语义提取字段（调 tb skill + 对话）→ 组装 JSON 传给 `collect_clue.py`。脚本做确定性逻辑：`validate_fields` → `compute_time_window` → `render_clue_md`（+ `render_tb_md`），写 `clue/clue.md`（+ `clue/{tb_id}.md`）。

**Tech Stack:** Python 3.8+ stdlib（argparse/json/datetime/pathlib），无第三方依赖。

## Global Constraints

- 必填校验：`traceId` 非空 → 通过；否则 `entCode` + `环境` + (`单据号` OR (`异常代码` OR `异常提示`)) 齐全
- 时间窗：有 TB（source="tb" 且 occurred_at 非空）→ `from=occurred_at-1天, to=occurred_at`；否则 `from=now-48h, to=now`
- `occurred_at` 为 ISO 字符串（本地时间，无时区后缀），由 Claude 从 TB 字段提取后传入
- 输入 payload 为 JSON（文件或 stdin），脚本不调 MCP（TB 查询归 Claude）
- 输出：`{output_dir}/clue.md`（必有）+ `{output_dir}/{tb_id}.md`（source="tb" 且有 tb_raw 时）
- 校验失败 → exit 1，stderr 列缺失字段
- Windows GBK：`main()` 首行 `sys.stdout.reconfigure(encoding="utf-8")`

---

### Task 1: validate_fields 必填校验

**Files:**
- Create: `skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`
- Test: `tests/test_collect_clue.py`

**Interfaces:**
- Produces: `validate_fields(fields: dict) -> tuple[bool, list[str]]`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_collect_clue.py
import importlib.util
from pathlib import Path

def _load():
    spec = importlib.util.spec_from_file_location(
        "collect_clue",
        Path("skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py"),
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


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
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：FAIL（模块/函数不存在）

- [ ] **Step 3: 写 validate_fields**

```python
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
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：6 PASS

- [ ] **Step 5: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py tests/test_collect_clue.py
git commit -m "feat(bug-clue): validate_fields 必填校验"
```

---

### Task 2: compute_time_window 时间窗

**Files:**
- Modify: `skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`
- Test: `tests/test_collect_clue.py`（追加）

**Interfaces:**
- Consumes: Task 1 的模块
- Produces: `compute_time_window(source: str, occurred_at: str|None, now=None) -> tuple[str, str]`

- [ ] **Step 1: 追加失败测试**

```python
# 追加到 tests/test_collect_clue.py
from datetime import datetime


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
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：3 个新测试 FAIL

- [ ] **Step 3: 写 compute_time_window**

在 `collect_clue.py` 追加：

```python
from datetime import datetime, timedelta


def compute_time_window(source: str, occurred_at: str | None, now=None) -> tuple[str, str]:
    """时间窗。有 TB 发生时间→from=occurred-1天, to=occurred；否则 now-48h~now。"""
    if now is None:
        now = datetime.now()
    if source == "tb" and occurred_at:
        occ = datetime.fromisoformat(occurred_at.replace("Z", ""))
        return (occ - timedelta(days=1)).isoformat(timespec="seconds"), occ.isoformat(timespec="seconds")
    return (now - timedelta(hours=48)).isoformat(timespec="seconds"), now.isoformat(timespec="seconds")
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：全 PASS（9 个）

- [ ] **Step 5: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py tests/test_collect_clue.py
git commit -m "feat(bug-clue): compute_time_window 时间窗计算"
```

---

### Task 3: render_clue_md 线索文档

**Files:**
- Modify: `skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`
- Test: `tests/test_collect_clue.py`（追加）

**Interfaces:**
- Consumes: Task 1/2
- Produces: `render_clue_md(data: dict, time_window: tuple[str, str]) -> str`

- [ ] **Step 1: 追加失败测试**

```python
# 追加到 tests/test_collect_clue.py
def test_render_clue_md_contains_all_fields():
    m = _load()
    data = {
        "bug_id": "bug-20260721-login",
        "source": "dialogue",
        "tb_id": "",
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
    assert "traceId" in md and "优先" in md  # 有 traceId 的备注
    assert "12345" in md  # tb 来源
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：2 个新测试 FAIL

- [ ] **Step 3: 写 render_clue_md**

在 `collect_clue.py` 追加：

```python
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

    # 主关键字：按查询价值排序，非空项前置
    kws = [k for k in [fields.get("entCode"), fields.get("单据号"),
                       fields.get("异常代码"), fields.get("异常提示")] if (k or "").strip()]
    kw_line = " / ".join(kws) if kws else "（无）"

    if trace_id:
        log_note = "有 traceId，优先按 traceId 查 langfuser + slser"
        missing = "无"
    else:
        log_note = f"无 traceId，按主关键字查 sls + langfuser"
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
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：全 PASS（11 个）

- [ ] **Step 5: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py tests/test_collect_clue.py
git commit -m "feat(bug-clue): render_clue_md 线索文档生成"
```

---

### Task 4: render_tb_md TB 完整信息文档

**Files:**
- Modify: `skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`
- Test: `tests/test_collect_clue.py`（追加）

**Interfaces:**
- Consumes: Task 1-3
- Produces: `render_tb_md(tb_raw: dict, tb_id: str) -> str`

- [ ] **Step 1: 追加失败测试**

```python
# 追加到 tests/test_collect_clue.py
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
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：2 个新测试 FAIL

- [ ] **Step 3: 写 render_tb_md**

在 `collect_clue.py` 追加：

```python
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
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：全 PASS（13 个）

- [ ] **Step 5: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py tests/test_collect_clue.py
git commit -m "feat(bug-clue): render_tb_md TB 完整信息文档"
```

---

### Task 5: main CLI 串联

**Files:**
- Modify: `skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py`
- Test: `tests/test_collect_clue.py`（追加）

**Interfaces:**
- Consumes: Task 1-4
- Produces: `main(argv: list[str] | None) -> int`，读 JSON 输入，校验+算时间窗+写文件

**输入 payload JSON 结构**：
```json
{
  "bug_id": "...", "source": "tb|dialogue", "tb_id": "...",
  "summary": "...",
  "tb_raw": { ... },
  "fields": {"entCode":"...", "单据号":"...", "环境":"...", "异常代码":"...",
             "异常提示":"...", "traceId":"...", "发生时间":"ISO", "env_source":"..."},
  "output_dir": "bugs/bug-x/clue"
}
```

- [ ] **Step 1: 追加失败测试**

```python
# 追加到 tests/test_collect_clue.py
import json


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
```

- [ ] **Step 2: 跑测试确认失败**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：3 个新测试 FAIL

- [ ] **Step 3: 写 main**

在 `collect_clue.py` 追加：

```python
import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    p = argparse.ArgumentParser(description="bug-clue 收集：校验+时间窗+产出")
    p.add_argument("--input", required=True, help="payload JSON 文件路径（或 - 读 stdin）")
    args = p.parse_args(argv)

    raw = Path("/dev/stdin").read_text(encoding="utf-8") if args.input == "-" \
        else Path(args.input).read_text(encoding="utf-8")
    payload = json.loads(raw)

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
    (out_dir / "clue.md").write_text(render_clue_md(payload, tw), encoding="utf-8")

    if source == "tb" and payload.get("tb_id") and payload.get("tb_raw"):
        (out_dir / f"{payload['tb_id']}.md").write_text(
            render_tb_md(payload["tb_raw"], payload["tb_id"]), encoding="utf-8")

    print(f"✅ clue.md 已生成（时间窗 {tw[0]} ~ {tw[1]}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: 跑测试确认通过**

```bash
python -m pytest tests/test_collect_clue.py -v
```
预期：全 PASS（16 个）

- [ ] **Step 5: 手动验证（真实 payload）**

```bash
cd D:/git/copilot-skills
python -c "
import json
p = {'bug_id':'b1','source':'dialogue','summary':'test','fields':{'entCode':'EC1','单据号':'BX1','环境':'prod','异常代码':'','异常提示':'','traceId':'','发生时间':'','env_source':'用户明确'},'output_dir':'/tmp/clue_test'}
open('/tmp/clue_in.json','w').write(json.dumps(p))
"
python skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py --input /tmp/clue_in.json
cat /tmp/clue_test/clue.md
```

- [ ] **Step 6: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py tests/test_collect_clue.py
git commit -m "feat(bug-clue): main CLI 串联校验+时间窗+产出"
```

---

### Task 6: SKILL.md 流程文档

**Files:**
- Create: `skills/maycur-ai-analyzer/bug-clue-analyzer/SKILL.md`

**Interfaces:**
- Consumes: Task 1-5 的 `collect_clue.py`、tb skill

- [ ] **Step 1: 写 SKILL.md**

```markdown
---
name: maycur-ai-bug-clue-analyzer
description: 缺陷线索分析（AI 平台）。从 TB（调 tb skill）或用户对话提取缺陷线索，校验必填信息，计算时间窗，产出 clue/clue.md（+ {tb_id}.md）。由 bug-killer 编排器作为链路起点调度。触发词：缺陷线索、bug 线索、信息收集。
---

# maycur-ai-bug-clue-analyzer — 缺陷线索分析

链路起点：从用户输入或 TB 提取缺陷线索，产出 `clue/clue.md` 指引下游 log-analyzer 查日志。**不支持独立使用**，只在 bug-killer 编排下跑。

## 收集优先级

1. 对话或 TB 中出现 **traceId** → 立即结束收集，直接进日志分析
2. 有 TB → 重点提取异常代码/异常提示（便于日志查询）→ 其次 entCode/单据号/环境
3. 都没有 → 向用户索取

## 必填校验（collect_clue.py 执行）

- 有 traceId → 通过
- 否则必须：entCode + 环境 +（单据号 OR 异常信息）齐全

## Claude vs 脚本分工

- **Claude**：调 tb skill `QueryTaskV3`（TB 方式）+ 语义提取字段
- **collect_clue.py**：必填校验 + 时间窗 + 生成 clue.md / {tb_id}.md

## 执行流程

1. 接收 bug-killer 编排器传入 `{bug_dir, 用户原始输入}`
2. 判断来源：
   - 输入含 tb id → **TB 方式**：调 tb skill `QueryTaskV3` 拿 TB 详情（存入 tb_raw）
   - 否则 → **对话方式**：AskUserQuestion 收集（traceId？entCode？单据号？环境？异常代码/提示？）
3. 语义提取字段：entCode / 单据号 / 环境 / 异常代码 / 异常提示 / traceId / 发生时间（TB 自定义字段优先，回退创建时间）
4. 若已获 traceId → 跳过进一步收集
5. 组装 payload JSON：

```json
{
  "bug_id": "...", "source": "tb|dialogue", "tb_id": "...",
  "summary": "一句话现象",
  "tb_raw": { ...QueryTaskV3 返回... },
  "fields": {"entCode":"...","单据号":"...","环境":"prod|sit|uat",
             "异常代码":"...","异常提示":"...","traceId":"...",
             "发生时间":"ISO本地时间","env_source":"用户明确|TB字段|堆栈推断"},
  "output_dir": "<bug_dir>/clue"
}
```

6. 调脚本：

```bash
python <skill-dir>/scripts/collect_clue.py --input <payload.json>
```

7. 脚本退出码 1（校验失败）→ 读 stderr 缺失字段 → AskUserQuestion 补 → 重调脚本
8. 退出码 0 → `clue/clue.md`（+ `clue/{tb_id}.md`）已生成，结束

## 时间窗（脚本计算）

- 有 TB：`from = 发生时间 - 1天`，`to = 发生时间`
- 无 TB：`from = now - 48h`，`to = now`

## 产出

- `clue/clue.md`（必有）：线索摘要 + 关键字段 + 时间窗 + 日志查询建议
- `clue/{tb_id}.md`（TB 方式）：TB 完整信息文档

## 边界

- 不查日志（log-analyzer）、不调 opser（code-manager）、不做代码分析（code-analyzer）
- 单一路径：查日志（sls + langfuser）
- 不独立使用

## 依赖

- tb skill（TB 方式）：`QueryTaskV3`
- collect_clue.py（自带脚本）
```

- [ ] **Step 2: 提交**

```bash
git add skills/maycur-ai-analyzer/bug-clue-analyzer/SKILL.md
git commit -m "docs(bug-clue): SKILL.md 流程文档"
```

---

## 验证清单

```bash
# 1. 全部单测
python -m pytest tests/test_collect_clue.py -v   # 16 PASS

# 2. 真实 payload 端到端（无 TB）
python skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py --input <valid_payload.json>

# 3. TB payload 端到端（产 {tb_id}.md）
python skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py --input <tb_payload.json>

# 4. 校验失败路径（exit 1 + 缺失字段）
python skills/maycur-ai-analyzer/bug-clue-analyzer/scripts/collect_clue.py --input <invalid_payload.json>
```

## 自审

- [x] spec 覆盖：两种收集方式 ✓ / 必填校验 ✓ / 时间窗 ✓ / clue.md schema ✓ / {tb_id}.md ✓ / 不独立使用 ✓ / Claude-脚本分工 ✓
- [x] 无占位符：每个函数有完整实现 + 测试
- [x] 类型一致：`validate_fields` / `compute_time_window` / `render_clue_md` / `render_tb_md` / `main` 在各 task 一致
- [x] 字段键名一致：`单据号`/`环境`/`异常代码`/`异常提示`/`发生时间`/`traceId`/`entCode`/`env_source` 贯穿
