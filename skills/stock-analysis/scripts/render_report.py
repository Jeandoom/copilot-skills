#!/usr/bin/env python3
"""md → html 转换：内嵌基础样式，图片以相对路径引用。依赖 markdown 库。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import markdown as md  # type: ignore
except ImportError:
    print("ERROR: 缺少 markdown 库，请运行: uv pip install markdown", file=sys.stderr)
    sys.exit(2)

_CSS = """
<style>
body{font-family:-apple-system,'Microsoft YaHei',sans-serif;max-width:960px;margin:24px auto;padding:0 16px;color:#222;line-height:1.7}
h1,h2,h3{color:#1a3a5c}
table{border-collapse:collapse;width:100%;margin:12px 0}
th,td{border:1px solid #ddd;padding:6px 10px;text-align:left}
th{background:#f4f7fa}
tr:nth-child(even){background:#fafcff}
img{max-width:100%;height:auto;border:1px solid #eee}
code{background:#f4f4f4;padding:2px 4px;border-radius:3px}
blockquote{border-left:4px solid #4a90e2;margin:0;padding:4px 16px;color:#555;background:#fafcff}
</style>
"""


def render(md_text: str, title: str = "分析报告") -> str:
    html_body = md.markdown(md_text, extensions=["tables", "fenced_code", "toc"])
    return (
        "<!DOCTYPE html>\n<html lang='zh-CN'><head><meta charset='utf-8'>\n"
        f"<title>{title}</title>\n{_CSS}\n</head>\n<body>\n{html_body}\n</body></html>\n"
    )


def render_file(input_md: str | Path, output_html: str | Path | None = None) -> Path:
    in_p = Path(input_md)
    out_p = Path(output_html) if output_html else in_p.with_suffix(".html")
    html = render(in_p.read_text(encoding="utf-8"), title=in_p.stem)
    out_p.write_text(html, encoding="utf-8")
    return out_p


def _main() -> int:
    p = argparse.ArgumentParser(description="markdown → html 转换")
    p.add_argument("input", help="输入 .md 文件")
    p.add_argument("-o", "--output", help="输出 .html 路径（默认同名 .html）")
    args = p.parse_args()
    print(f"rendered: {render_file(args.input, args.output)}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
