"""render_report.py 测试。"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import pytest  # noqa: E402

pytest.importorskip("markdown")  # 无 markdown 库则跳过
from render_report import render, render_file  # noqa: E402


def test_render_basic():
    html = render("# 标题\n\n这是**粗体**。", "测试")
    # toc 扩展会给 h1 加 id 属性，故用宽松匹配（<h1 ...>标题</h1>）
    assert "<h1" in html and "标题</h1>" in html
    assert "<strong>粗体</strong>" in html
    assert "<title>测试</title>" in html
    assert "<!DOCTYPE html>" in html


def test_render_table_and_image():
    md_text = "| 代码 | 名称 |\n|---|---|\n| 600519 | 茅台 |\n\n![走势](assets/a.png)"
    html = render(md_text)
    assert "<table>" in html and "<th>代码</th>" in html
    assert "<img" in html and "assets/a.png" in html


def test_render_file(tmp_path):
    src = tmp_path / "r.md"
    src.write_text("# X\n\n正文", encoding="utf-8")
    out = render_file(src)
    assert out.exists() and out.suffix == ".html"
    html = out.read_text(encoding="utf-8")
    assert "<h1" in html and "X</h1>" in html
