"""
专利 Markdown → Word 转换工具

使用方式：
  python md2docx.py <input.md> [-t template.docx] [-o output.docx]

基于已有的专利 Word 模板，将 Markdown 内容按章节填入表格对应单元格，
自动处理 Markdown 格式（加粗、代码块、列表、标题）转为 Word 原生格式。
"""

import argparse
import io
import re
import sys
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement

# ============================================================
# Markdown 段落解析
# ============================================================


def parse_md_sections(md_text: str) -> dict[str, str]:
    """
    将 Markdown 按章节拆分为有序字典。
    - # (h1) 作为文档标题
    - ## (h2) 作为主要章节分隔符
    - ### / #### (h3/h4) 保留在内容中，不拆分
    - 代码块（```...```）内的行不参与标题检测
    """
    lines = md_text.split("\n")
    sections: list[tuple[str, str]] = []  # [(key, content)]
    current_key = "_title"
    current_lines: list[str] = []
    in_code_block = False

    for line in lines:
        # 跟踪代码块状态
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            current_lines.append(line)
            continue

        # 代码块内的行直接追加，不检测标题
        if in_code_block:
            current_lines.append(line)
            continue

        # h1: 文档标题
        if line.startswith("# ") and not line.startswith("## "):
            if current_lines:
                sections.append((current_key, "\n".join(current_lines).strip()))
            current_key = line.lstrip("# ").strip()
            current_lines = []
        # h2: 主要章节
        elif line.startswith("## ") and not line.startswith("### "):
            if current_lines:
                sections.append((current_key, "\n".join(current_lines).strip()))
            current_key = line.lstrip("# ").strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_key, "\n".join(current_lines).strip()))

    return sections


def map_section_to_row(sections: list[tuple[str, str]]) -> dict[int, str]:
    """将 Markdown 章节列表映射到模板表格行号。"""
    row_content: dict[int, str] = {}

    # 提取发明名称（h1 标题）
    for key, content in sections:
        if key != "_title":
            row_content[0] = key
            break

    # h2 章节关键词映射到表格行号
    keyword_map = {
        1: ["发明人"],
        2: ["背景技术"],
        3: ["本发明解决的技术问题", "解决的技术问题"],
        4: ["具体实施例", "本发明提供的技术方案", "提供的技术方案"],
        5: ["有益效果"],
        6: ["附图说明"],
    }

    for key, content in sections:
        if key == "_title":
            continue
        for row_idx, keywords in keyword_map.items():
            if any(kw in key for kw in keywords):
                if row_idx not in row_content:
                    row_content[row_idx] = ""
                row_content[row_idx] += content + "\n"
                break

    return row_content


# ============================================================
# Markdown 行解析为 runs
# ============================================================


def parse_inline_runs(text: str):
    """解析单行文本中的 Markdown 内联格式，返回 (text, bold, code) 元组列表。"""
    result = []
    pos = 0

    # 匹配 **bold**, `code`, ***bold+italic***
    pattern = re.compile(r"(\*\*\*(.+?)\*\*\*|\*\*(.+?)\*\*|`([^`]+)`)")

    for m in pattern.finditer(text):
        # 前面的普通文本
        if m.start() > pos:
            result.append((text[pos : m.start()], False, False))

        if m.group(2):  # ***bold+italic***
            result.append((m.group(2), True, False))
        elif m.group(3):  # **bold**
            result.append((m.group(3), True, False))
        elif m.group(4):  # `code`
            result.append((m.group(4), False, True))

        pos = m.end()

    # 剩余文本
    if pos < len(text):
        result.append((text[pos:], False, False))

    if not result:
        result = [(text, False, False)]

    return result


# ============================================================
# Word 内容填充
# ============================================================


def clear_cell(cell):
    """清空表格单元格的所有段落内容，保留第一个空段落。"""
    paras = cell.paragraphs
    # 清空第一个段落的内容
    if paras:
        for r in list(paras[0].runs):
            r._element.getparent().remove(r._element)
    # 删除其余段落
    while len(cell.paragraphs) > 1:
        p_elem = cell.paragraphs[-1]._element
        parent = p_elem.getparent()
        if parent is not None:
            parent.remove(p_elem)


def add_run_to_paragraph(para, text: str, bold: bool = False, code: bool = False, size: float = 10.5, heading: bool = False):
    """向段落添加一个 run，设置格式。与模板样式一致。

    heading=True: 章节标题（宋体+蓝色+加粗）
    bold=True:    行内加粗（楷体+黑色+加粗）
    code=True:    代码块（楷体+黑色+9pt）
    默认:         正文（楷体+黑色）
    """
    run = para.add_run(text)
    run.font.size = Pt(size)

    if heading:
        # 章节标题：宋体、蓝色、加粗
        run.font.bold = True
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        run.font.color.rgb = RGBColor(0x00, 0x00, 0xFF)
    elif code:
        # 代码块：楷体、黑色、小字
        run.font.name = "楷体_GB2312"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体_GB2312")
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
    elif bold:
        # 行内加粗：楷体、黑色、加粗
        run.font.bold = True
        run.font.name = "楷体_GB2312"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体_GB2312")
    else:
        # 正文：楷体、黑色
        run.font.name = "楷体_GB2312"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体_GB2312")


def add_paragraph_to_cell(cell, after_para=None):
    """在单元格中添加新段落，返回段落对象。"""
    new_p = OxmlElement("w:p")
    if after_para:
        after_para._element.addnext(new_p)
    else:
        cell._element.append(new_p)
    from docx.text.paragraph import Paragraph

    return Paragraph(new_p, cell)


def _add_formatted_line(para, prefix: str, content: str):
    """向段落添加格式化行：前缀 + 带内联格式的文本。"""
    if prefix:
        add_run_to_paragraph(para, prefix)
    runs = parse_inline_runs(content)
    for text, bold, code in runs:
        add_run_to_paragraph(para, text, bold=bold, code=code)


def _derive_png_filename(heading_text: str, counter: int) -> str:
    """根据最近的 ### 标题生成 PNG 文件名。"""
    # 尝试匹配 "附图N：xxx" 或 "附图NN：xxx"
    m = re.match(r"附图(\d+)\s*[：:]\s*(.+)", heading_text)
    if m:
        fig_num = m.group(1)
        desc = m.group(2).strip()
        # 清理为安全文件名：去特殊字符，空格换下划线，截断
        desc = re.sub(r"[^\w一-鿿\-]", "_", desc)
        desc = desc.strip("_")[:50]
        return f"附图{fig_num}_{desc}.png"
    # 回退：序号命名
    return f"plantuml_diagram_{counter}.png"


def render_plantuml_to_png(plantuml_text: str, output_path: Path) -> bool:
    """将 PlantUML 源码渲染为 PNG 并保存到 output_path。

    Returns:
        True 表示成功，False 表示失败（调用方应降级为文本输出）。
    """
    try:
        import plantuml as _plantuml

        server = _plantuml.PlantUML(url="http://www.plantuml.com/plantuml/img/")
        png_data = server.processes(plantuml_text)
        if isinstance(png_data, str):
            # 某些版本返回 base64 字符串
            import base64

            png_data = base64.b64decode(png_data)
        output_path.write_bytes(png_data)
        print(f"  📊 PlantUML 图片已保存: {output_path.name}")
        return True
    except ImportError:
        print("警告：plantuml 包未安装，跳过图片渲染。安装命令：pip install plantuml", file=sys.stderr)
    except Exception as e:
        print(f"警告：PlantUML 渲染失败，降级为文本: {e}", file=sys.stderr)
    return False


def add_image_to_paragraph(para, image_path: str, width_cm: float, doc_part):
    """向段落中插入图片（表格单元格内需要通过 doc_part 管理图片关系）。"""
    inline = doc_part.new_pic_inline(image_path, Cm(width_cm), None)
    # inline (wp:inline) 必须包裹在 w:drawing 内才能正确显示
    drawing = OxmlElement("w:drawing")
    drawing.append(inline)
    run = para.add_run()
    run._element.append(drawing)
    return run


def fill_cell_with_md(cell, md_text: str, md_dir: str | None = None, doc_part=None):
    """将 Markdown 文本填充到表格单元格，保留格式。"""
    # 清空单元格
    clear_cell(cell)

    lines = md_text.strip().split("\n")
    first_para = cell.paragraphs[0]
    current_para = first_para

    in_code_block = False
    code_lines: list[str] = []
    code_lang: str = ""  # 语言标识，如 "plantuml"
    last_heading_text: str = ""  # 最近的 ### 标题，用于 PNG 文件名
    plantuml_counter: int = 0  # PlantUML 图片序号

    for line in lines:
        # === 代码块 ===
        if line.strip().startswith("```"):
            if in_code_block:
                # 结束代码块
                code_text = "\n".join(code_lines)

                if code_lang == "plantuml" and md_dir:
                    # PlantUML 渲染
                    plantuml_counter += 1
                    png_name = _derive_png_filename(last_heading_text, plantuml_counter)
                    png_path = Path(md_dir) / png_name

                    if render_plantuml_to_png(code_text, png_path):
                        # 成功：插入图片
                        current_para = add_paragraph_to_cell(cell, current_para)
                        add_image_to_paragraph(current_para, str(png_path), width_cm=14.0, doc_part=doc_part)
                        current_para = add_paragraph_to_cell(cell, current_para)
                    else:
                        # 失败：降级为等宽文本
                        add_run_to_paragraph(current_para, code_text, code=True)
                        current_para = add_paragraph_to_cell(cell, current_para)
                else:
                    # 非植物UML代码块：保持原有行为
                    add_run_to_paragraph(current_para, code_text, code=True)
                    current_para = add_paragraph_to_cell(cell, current_para)

                code_lines = []
                code_lang = ""
                in_code_block = False
            else:
                # 开始代码块，提取语言标识
                in_code_block = True
                code_lang = line.strip()[3:].strip().lower()
                code_lines = []
            continue

        if in_code_block:
            code_lines.append(line)
            continue

        # === 空行 ===
        if not line.strip():
            current_para = add_paragraph_to_cell(cell, current_para)
            continue

        # === 标题行 (## / ### / ####) ===
        if re.match(r'^#{2,4}\s', line):
            heading_text = line.lstrip("# ").strip()
            last_heading_text = heading_text  # 记录标题，用于 PlantUML 文件命名
            add_run_to_paragraph(current_para, heading_text, bold=True, size=11, heading=True)
            current_para = add_paragraph_to_cell(cell, current_para)
            continue

        # === 分隔线 ===
        if line.strip() == "---":
            current_para = add_paragraph_to_cell(cell, current_para)
            continue

        # === 列表项 (- / * / 1. ) ===
        list_match = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", line)
        if list_match:
            indent = len(list_match.group(1)) // 2
            marker = list_match.group(2)
            content = list_match.group(3)
            prefix = "    " * indent + ("• " if marker in "-*" else marker + " ")
            _add_formatted_line(current_para, prefix, content)
            current_para = add_paragraph_to_cell(cell, current_para)
            continue

        # === 表格行 (| ... |) ===
        if line.strip().startswith("|") and "|" in line.strip()[1:]:
            # 跳过分隔行 (|---|---|)
            if re.match(r'^\|[\s\-:|]+\|$', line.strip()):
                continue
            add_run_to_paragraph(current_para, line.strip(), code=True)
            current_para = add_paragraph_to_cell(cell, current_para)
            continue

        # === 普通段落 ===
        _add_formatted_line(current_para, "", line)
        current_para = add_paragraph_to_cell(cell, current_para)

    # 如果还在代码块中，输出剩余代码
    if in_code_block and code_lines:
        code_text = "\n".join(code_lines)
        if code_lang == "plantuml" and md_dir:
            plantuml_counter += 1
            png_name = _derive_png_filename(last_heading_text, plantuml_counter)
            png_path = Path(md_dir) / png_name
            if render_plantuml_to_png(code_text, png_path):
                current_para = add_paragraph_to_cell(cell, current_para)
                add_image_to_paragraph(current_para, str(png_path), width_cm=14.0)
            else:
                add_run_to_paragraph(current_para, code_text, code=True)
        else:
            add_run_to_paragraph(current_para, code_text, code=True)


# ============================================================
# 主流程
# ============================================================


def convert(md_path: str, template_path: str, output_path: str):
    """执行 Markdown → Word 转换。"""
    # 1. 读取 Markdown
    md_text = Path(md_path).read_text(encoding="utf-8")
    md_dir = str(Path(md_path).parent)

    # 2. 解析章节
    sections = parse_md_sections(md_text)
    row_map = map_section_to_row(sections)

    # 3. 打开模板
    doc = Document(template_path)

    # 4. 获取表格
    body = doc.element.body
    from docx.oxml.ns import qn as _qn

    tbls = body.findall(_qn("w:tbl"))
    if not tbls:
        print("错误：模板中未找到表格", file=sys.stderr)
        sys.exit(1)

    tbl = tbls[0]
    rows = tbl.findall(_qn("w:tr"))

    print(f"解析到 {len(sections)} 个章节，映射到 {len(row_map)} 个表格行")
    for ri in sorted(row_map.keys()):
        print(f"  Row {ri}: {row_map[ri][:60]}...")

    # 5. 填充内容
    for row_idx, content in row_map.items():
        if row_idx >= len(rows):
            print(f"警告：行号 {row_idx} 超出表格范围", file=sys.stderr)
            continue

        cells = rows[row_idx].findall(_qn("w:tc"))
        if len(cells) < 2:
            continue

        from docx.table import _Cell

        cell = _Cell(cells[1], tbl)

        if row_idx == 0:
            # Row 0（专利名称）：保持模板样式，仅替换文字
            para = cell.paragraphs[0]
            for r in list(para.runs):
                r._element.getparent().remove(r._element)
            run = para.add_run(content.strip())
            run.font.name = "宋体"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
            run.font.bold = True
            continue

        print(f"  填充行 {row_idx}: {content[:50]}...")
        fill_cell_with_md(cell, content, md_dir=md_dir, doc_part=doc.part)

    # 6. 保存
    doc.save(output_path)
    print(f"\n✅ 已生成: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="专利 Markdown → Word 转换")
    parser.add_argument("input", help="输入 Markdown 文件路径")
    parser.add_argument("-t", "--template", default="patent/模板/一种基于LLM实现的报销单据智能审核Agent方案v1.0.docx", help="Word 模板文件路径")
    parser.add_argument("-o", "--output", default=None, help="输出 Word 文件路径（默认与输入同名 .docx）")
    args = parser.parse_args()

    output = args.output or Path(args.input).with_suffix(".docx")

    convert(args.input, args.template, str(output))


if __name__ == "__main__":
    main()
