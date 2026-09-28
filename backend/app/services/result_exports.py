from __future__ import annotations

import base64
from difflib import SequenceMatcher
from io import BytesIO
import math
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image as PILImage, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as PDFImage, KeepTogether, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, TableStyle, XPreformatted


ACCENT = "4F46D8"
INK = "172033"
MUTED = "657087"
LINK_RE = re.compile(r"\[([^]]+)]\((https?://[^)]+)\)")
INTERNAL_RESULT_LINE_RE = re.compile(
    r"^\s*-\s*(?:\*\*)?(?:Evidence|Confidence):(?:\*\*)?\s*.*$",
    re.IGNORECASE | re.MULTILINE,
)


def _safe_filename(title: str, extension: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", title).strip("-")[:70] or "orchestai-result"
    return f"{stem}.{extension}"


def presentation_markdown(markdown: str) -> str:
    """Hide audit-only labels while preserving the stored structured evidence."""
    typography = str.maketrans({
        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " ",
    })
    cleaned = INTERNAL_RESULT_LINE_RE.sub("", markdown).translate(typography)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _datasets(structured: dict | None) -> list[dict]:
    values = (structured or {}).get("datasets") or []
    return [value for value in values[:3] if isinstance(value, dict) and value.get("series")]


def _timelines(structured: dict | None) -> list[dict]:
    values = (structured or {}).get("timelines") or []
    return [value for value in values[:3] if isinstance(value, dict) and len(value.get("events") or []) >= 2]


def _chart_png(dataset: dict) -> bytes:
    width, height = 1200, 650
    left, right, top, bottom = 105, 45, 90, 105
    image = PILImage.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    palette = ["#4F46D8", "#16946A", "#D97706", "#C2415D", "#2563A8"]
    series = [item for item in dataset.get("series", [])[:5] if isinstance(item, dict)]
    labels = list(dict.fromkeys(str(point.get("label")) for item in series for point in item.get("points", []) if isinstance(point, dict)))
    values = [float(point["value"]) for item in series for point in item.get("points", []) if isinstance(point, dict) and isinstance(point.get("value"), (int, float)) and math.isfinite(float(point["value"]))]
    if not labels or not values:
        raise ValueError("The dataset has no renderable chart values.")
    minimum, maximum = min(values), max(values)
    if minimum == maximum:
        minimum, maximum = minimum - 1, maximum + 1
    padding = (maximum - minimum) * 0.1
    minimum, maximum = min(0, minimum - padding), maximum + padding
    plot_width, plot_height = width - left - right, height - top - bottom

    draw.text((left, 28), str(dataset.get("title") or "Data visualization")[:120], fill="#172033", stroke_width=0)
    draw.text((left, height - 30), str(dataset.get("x_label") or "Period")[:80], fill="#657087")
    y_caption = str(dataset.get("y_label") or "Value")
    if dataset.get("unit"):
        y_caption += f" ({dataset['unit']})"
    draw.text((8, top - 30), y_caption[:80], fill="#657087")
    draw.line((left, top, left, top + plot_height), fill="#9AA3B2", width=2)
    draw.line((left, top + plot_height, left + plot_width, top + plot_height), fill="#9AA3B2", width=2)
    for tick in range(6):
        value = minimum + (maximum - minimum) * tick / 5
        y = top + plot_height - plot_height * tick / 5
        draw.line((left, y, left + plot_width, y), fill="#E5E7EB", width=1)
        draw.text((12, y - 7), f"{value:,.2f}".rstrip("0").rstrip("."), fill="#657087")
    x_position = {label: left + (plot_width * index / max(len(labels) - 1, 1)) for index, label in enumerate(labels)}
    for label, x in x_position.items():
        draw.text((x - min(len(label) * 3, 38), top + plot_height + 12), label[:14], fill="#657087")
    chart_type = "bar" if dataset.get("chart_type") == "bar" else "line"
    for series_index, item in enumerate(series):
        color = palette[series_index % len(palette)]
        point_map = {str(point.get("label")): float(point["value"]) for point in item.get("points", []) if isinstance(point, dict) and isinstance(point.get("value"), (int, float))}
        coordinates = [(x_position[label], top + plot_height - (value - minimum) / (maximum - minimum) * plot_height) for label, value in point_map.items() if label in x_position]
        if chart_type == "bar":
            bar_width = max(8, min(48, plot_width / max(len(labels), 1) / max(len(series), 1) * 0.7))
            offset = (series_index - (len(series) - 1) / 2) * bar_width
            for x, y in coordinates:
                draw.rectangle((x + offset - bar_width / 2, y, x + offset + bar_width / 2, top + plot_height), fill=color)
        else:
            if len(coordinates) > 1:
                draw.line(coordinates, fill=color, width=4)
            for x, y in coordinates:
                draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=color, outline="white", width=2)
        legend_x = left + series_index * 205
        draw.rectangle((legend_x, height - 65, legend_x + 18, height - 47), fill=color)
        draw.text((legend_x + 26, height - 66), str(item.get("name") or "Series")[:25], fill="#172033")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _timeline_png(timeline: dict) -> bytes:
    width, height = 1400, 430
    image = PILImage.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    events = timeline.get("events") or []
    left, right, axis_y = 100, width - 100, 215
    draw.text((left, 30), str(timeline.get("title") or "Timeline")[:120], fill="#172033")
    draw.line((left, axis_y, right, axis_y), fill="#AEB5C3", width=5)
    for index, event in enumerate(events):
        x = left + (right - left) * index / max(len(events) - 1, 1)
        draw.ellipse((x - 10, axis_y - 10, x + 10, axis_y + 10), fill="#4F46D8")
        label_y = axis_y - 105 if index % 2 == 0 else axis_y + 35
        draw.text((x - 70, label_y), str(event.get("label") or "Event")[:24], fill="#172033")
        draw.text((x - 70, label_y + 28), str(event.get("date") or "")[:18], fill="#657087")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _append_docx_charts(document: Document, structured: dict | None) -> None:
    figure_number = 1
    for dataset in _datasets(structured):
        image = BytesIO(_chart_png(dataset))
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run().add_picture(image, width=Inches(6.5))
        unit = f"; unit: {dataset['unit']}" if dataset.get("unit") else ""
        caption = document.add_paragraph(f"Figure {figure_number}. {dataset.get('title', 'Data visualization')} ({dataset.get('x_label', 'Category')} by {dataset.get('y_label', 'Value')}{unit})")
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption.runs[0].italic = True
        caption.runs[0].font.size = Pt(9)
        caption.runs[0].font.color.rgb = RGBColor.from_string(MUTED)
        figure_number += 1
    for timeline in _timelines(structured):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run().add_picture(BytesIO(_timeline_png(timeline)), width=Inches(6.5))
        caption = document.add_paragraph(f"Figure {figure_number}. {timeline.get('title', 'Timeline')}")
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        figure_number += 1


def _blocks(markdown: str):
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.startswith("```"):
            language = line[3:].strip()
            index += 1
            code_lines = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            yield "code", (language, "\n".join(code_lines))
            continue
        if line.startswith("|") and index + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[index + 1].strip()):
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if index == 0 or not all(re.fullmatch(r"[: -]+", cell) for cell in cells):
                    rows.append(cells)
                index += 1
            if len(rows) > 1 and all(re.fullmatch(r"[: -]+", cell) for cell in rows[1]):
                rows.pop(1)
            yield "table", rows
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            yield "heading", (min(level, 3), line[level:].strip())
        elif line.startswith("- "):
            yield "bullet", line[2:].strip()
        else:
            paragraph = [line]
            index += 1
            while index < len(lines):
                next_line = lines[index].strip()
                if not next_line or next_line.startswith(("#", "- ", "|")):
                    break
                paragraph.append(next_line)
                index += 1
            yield "paragraph", " ".join(paragraph)
            continue
        index += 1


def _plain(text: str) -> str:
    text = LINK_RE.sub(lambda match: match.group(1), text)
    return text.replace("**", "").replace("`", "")


def _add_docx_hyperlink(paragraph, label: str, url: str) -> None:
    relationship = paragraph.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship)
    run = OxmlElement("w:r")
    properties = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), ACCENT)
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    properties.extend((color, underline))
    run.append(properties)
    text = OxmlElement("w:t")
    text.text = label
    run.append(text)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _add_docx_inline(paragraph, text: str) -> None:
    position = 0
    for match in LINK_RE.finditer(text):
        if match.start() > position:
            paragraph.add_run(_plain(text[position:match.start()]))
        _add_docx_hyperlink(paragraph, match.group(1), match.group(2))
        position = match.end()
    if position < len(text):
        paragraph.add_run(_plain(text[position:]))


def _configure_docx(document: Document) -> None:
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.right_margin = section.bottom_margin = section.left_margin = Inches(1)
    section.header_distance = section.footer_distance = Inches(0.492)
    styles = document.styles
    normal = styles["Normal"]
    normal.font.name, normal.font.size, normal.font.color.rgb = "Calibri", Pt(11), RGBColor.from_string(INK)
    normal.paragraph_format.space_after, normal.paragraph_format.line_spacing = Pt(6), 1.1
    for style_name, size, before, after in (("Heading 1", 16, 16, 8), ("Heading 2", 13, 12, 6), ("Heading 3", 12, 8, 4)):
        style = styles[style_name]
        style.font.name, style.font.size, style.font.color.rgb = "Calibri", Pt(size), RGBColor.from_string(ACCENT)
        style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(before), Pt(after)
        style.paragraph_format.keep_with_next = True
    header = section.header.paragraphs[0]
    header.text = "ORCHESTAI  |  RESULT"
    header.runs[0].font.size, header.runs[0].font.color.rgb = Pt(8), RGBColor.from_string(MUTED)
    footer = section.footer.paragraphs[0]
    footer.text, footer.alignment = "Generated by OrchestAI", WD_ALIGN_PARAGRAPH.RIGHT
    footer.runs[0].font.size, footer.runs[0].font.color.rgb = Pt(8), RGBColor.from_string(MUTED)


def deduplicate_claims(claims: list[dict]) -> list[dict]:
    stopwords = {"a", "an", "and", "are", "as", "at", "be", "by", "can", "for", "from", "in", "is", "it", "of", "on", "or", "that", "the", "their", "they", "this", "to", "via", "with", "without"}

    def tokens(value: str) -> set[str]:
        words = re.findall(r"[a-z0-9]+", value.lower().replace("installation", "install").replace("installing", "install").replace("students", "student").replace("sites", "site"))
        return {word[:-1] if len(word) > 5 and word.endswith("s") else word for word in words if word not in stopwords and len(word) > 2}

    unique: list[dict] = []
    for claim in claims:
        text = " ".join(str(claim.get("text") or "").lower().split())
        if text and any(
            SequenceMatcher(None, text, " ".join(str(item.get("text") or "").lower().split())).ratio() >= 0.82
            or len(tokens(text) & tokens(str(item.get("text") or ""))) >= 3
            for item in unique
        ):
            continue
        unique.append(claim)
    return unique


def _evidence_status(claim: dict) -> str:
    status = str(claim.get("status") or "unverified").replace("_", " ").title()
    if status == "Unsupported" and not claim.get("source_refs"):
        return "Unsupported — no relevant source found"
    return status


def _append_docx_evidence(document: Document, structured: dict | None) -> None:
    structured = structured or {}
    claims, sources = deduplicate_claims(structured.get("claims") or []), structured.get("sources") or []
    if not claims and not sources:
        return
    catalog = {str(source.get("id")): source for source in sources}
    document.add_page_break()
    document.add_heading("Appendix A — Verification and sources", level=1)
    document.add_paragraph("This appendix contains the evidence trace. Internal registry identifiers are intentionally omitted.")
    for claim in claims:
        paragraph = document.add_paragraph()
        status = _evidence_status(claim)
        run = paragraph.add_run(f"{status}: ")
        run.bold = True
        paragraph.add_run(str(claim.get("text") or "Claim"))
        if claim.get("verification_reason"):
            document.add_paragraph(f"Reason: {claim['verification_reason']}", style="List Bullet")
        references = [catalog.get(str(ref)) for ref in claim.get("source_refs") or []]
        references = [source for source in references if source]
        if references:
            source_line = document.add_paragraph(style="List Bullet")
            source_line.add_run("Sources: ").bold = True
            for number, source in enumerate(references):
                if number:
                    source_line.add_run("; ")
                if source.get("url"):
                    _add_docx_hyperlink(source_line, str(source.get("title") or source["url"]), str(source["url"]))
                else:
                    source_line.add_run(str(source.get("title") or "Uploaded document"))
    if sources:
        document.add_heading("Source catalogue", level=2)
        seen: set[str] = set()
        for number, source in enumerate(sources, 1):
            identity = str(source.get("url") or source.get("title") or source.get("id"))
            if identity in seen:
                continue
            seen.add(identity)
            paragraph = document.add_paragraph(style="List Number")
            label = str(source.get("title") or source.get("filename") or "Uploaded document")
            paragraph.add_run(label).bold = True
            if source.get("provider"):
                paragraph.add_run(f" — {source['provider']}")
            if source.get("url"):
                paragraph.add_run(" — ")
                _add_docx_hyperlink(paragraph, str(source["url"]), str(source["url"]))


def _contents(blocks: list[tuple[str, object]]) -> list[tuple[int, str]]:
    return [(value[0], _plain(value[1])) for kind, value in blocks if kind == "heading"]


def _add_docx_contents(document: Document, headings: list[tuple[int, str]]) -> None:
    if len(headings) < 3:
        return
    document.add_page_break()
    document.add_heading("Table of contents", level=1)
    for level, text in headings:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.left_indent = Inches(0.22 * max(level - 1, 0))
        paragraph.add_run(text)
    document.add_page_break()


def build_docx(title: str, markdown: str, structured: dict | None) -> tuple[str, bytes]:
    document = Document()
    _configure_docx(document)
    blocks = list(_blocks(presentation_markdown(markdown)))
    if blocks and blocks[0][0] == "heading" and _plain(blocks[0][1][1]).casefold() == title.casefold():
        blocks.pop(0)
    title_paragraph = document.add_paragraph()
    title_run = title_paragraph.add_run(title)
    title_run.bold, title_run.font.size, title_run.font.color.rgb = True, Pt(26), RGBColor.from_string(INK)
    document.add_paragraph("OrchestAI generated report")
    _add_docx_contents(document, _contents(blocks))
    table_number = 1
    code_number = 1
    for kind, value in blocks:
        if kind == "heading":
            level, text = value
            if level == 1:
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.space_after = Pt(12)
                run = paragraph.add_run(_plain(text))
                run.bold, run.font.size, run.font.color.rgb = True, Pt(24), RGBColor.from_string(INK)
            else:
                document.add_heading(_plain(text), level=level - 1)
        elif kind == "bullet":
            paragraph = document.add_paragraph(style="List Bullet")
            _add_docx_inline(paragraph, value)
        elif kind == "table":
            rows = value
            caption = document.add_paragraph(f"Table {table_number}. Report data")
            caption.runs[0].italic = True
            table_number += 1
            table = document.add_table(rows=len(rows), cols=max(len(row) for row in rows))
            table.style = "Table Grid"
            table.autofit = False
            widths = [Inches(6.5 / len(table.columns))] * len(table.columns)
            for row_index, row in enumerate(rows):
                row_properties = table.rows[row_index]._tr.get_or_add_trPr()
                cant_split = OxmlElement("w:cantSplit")
                row_properties.append(cant_split)
                for column_index, cell_text in enumerate(row):
                    cell = table.cell(row_index, column_index)
                    cell.width = widths[column_index]
                    cell.text = _plain(cell_text)
                    if row_index == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
                        shading = OxmlElement("w:shd")
                        shading.set(qn("w:fill"), "F2F4F7")
                        cell._tc.get_or_add_tcPr().append(shading)
                        repeat = OxmlElement("w:tblHeader")
                        repeat.set(qn("w:val"), "true")
                        row_properties.append(repeat)
        elif kind == "code":
            language, code = value
            label = document.add_paragraph()
            label_run = label.add_run(f"Code listing {code_number}. {language.upper() or 'CODE'}")
            code_number += 1
            label_run.bold, label_run.font.size, label_run.font.color.rgb = True, Pt(8), RGBColor.from_string(MUTED)
            for code_line in code.splitlines() or [""]:
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.left_indent = Inches(0.12)
                shading = OxmlElement("w:shd")
                shading.set(qn("w:fill"), "F2F4F7")
                paragraph._p.get_or_add_pPr().append(shading)
                run = paragraph.add_run(code_line or " ")
                run.font.name, run.font.size, run.font.color.rgb = "Consolas", Pt(8), RGBColor.from_string(INK)
        else:
            paragraph = document.add_paragraph()
            _add_docx_inline(paragraph, value)
    _append_docx_charts(document, structured)
    for artifact in (structured or {}).get("sandbox_artifacts", []):
        if str(artifact.get("content_type", "")).startswith("image/") and artifact.get("base64"):
            document.add_picture(BytesIO(base64.b64decode(artifact["base64"])), width=Inches(6.5))
            document.add_paragraph(str(artifact.get("filename") or "Sandbox-generated chart"))
    _append_docx_evidence(document, structured)
    buffer = BytesIO()
    document.save(buffer)
    return _safe_filename(title, "docx"), buffer.getvalue()


def _pdf_inline(text: str) -> str:
    output, position = [], 0
    for match in LINK_RE.finditer(text):
        output.append(escape(_plain(text[position:match.start()])))
        output.append(f'<link href="{escape(match.group(2))}" color="#{ACCENT}">{escape(match.group(1))}</link>')
        position = match.end()
    output.append(escape(_plain(text[position:])))
    return "".join(output)


def _pdf_footer(canvas, document) -> None:
    canvas.saveState()
    canvas.setFillColor(colors.HexColor(f"#{MUTED}"))
    canvas.setFont("Helvetica", 8)
    canvas.drawString(inch, 0.55 * inch, "Generated by OrchestAI")
    canvas.drawRightString(7.5 * inch, 0.55 * inch, f"Page {document.page}")
    canvas.restoreState()


def build_pdf(title: str, markdown: str, structured: dict | None) -> tuple[str, bytes]:
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    body = ParagraphStyle("OrchestAIBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=10.5, leading=15, textColor=colors.HexColor(f"#{INK}"), spaceAfter=8)
    heading = {
        1: ParagraphStyle("Title", parent=body, fontName="Helvetica-Bold", fontSize=24, leading=28, spaceAfter=15),
        2: ParagraphStyle("H1", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=colors.HexColor(f"#{ACCENT}"), spaceBefore=12, spaceAfter=8, keepWithNext=True),
        3: ParagraphStyle("H2", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=colors.HexColor(f"#{ACCENT}"), spaceBefore=10, spaceAfter=6, keepWithNext=True),
    }
    code_style = ParagraphStyle("OrchestAICode", parent=body, fontName="Courier", fontSize=7.2, leading=9, leftIndent=8, rightIndent=8, backColor=colors.HexColor("#F2F4F7"), borderPadding=7, spaceBefore=5, spaceAfter=9)
    blocks = list(_blocks(presentation_markdown(markdown)))
    if blocks and blocks[0][0] == "heading" and _plain(blocks[0][1][1]).casefold() == title.casefold():
        blocks.pop(0)
    story = [Paragraph(escape(title), heading[1]), Paragraph("OrchestAI generated report", body)]
    contents = _contents(blocks)
    if len(contents) >= 3:
        story.extend((PageBreak(), Paragraph("Table of contents", heading[2])))
        for level, text in contents:
            toc_style = ParagraphStyle(f"TOC{level}", parent=body, leftIndent=max(level - 1, 0) * 14, spaceAfter=4)
            story.append(Paragraph(escape(text), toc_style))
        story.append(PageBreak())
    table_number = 1
    code_number = 1
    for kind, value in blocks:
        if kind == "heading":
            level, text = value
            story.append(Paragraph(_pdf_inline(text), heading[level]))
        elif kind == "bullet":
            story.append(Paragraph(f"&#8226;&nbsp;&nbsp;{_pdf_inline(value)}", body))
        elif kind == "table":
            story.append(Paragraph(f"<i>Table {table_number}. Report data</i>", body))
            table_number += 1
            rows = [[Paragraph(_pdf_inline(cell), body) for cell in row] for row in value]
            table = LongTable(rows, colWidths=[6.5 * inch / len(rows[0])] * len(rows[0]), repeatRows=1, splitByRow=1)
            table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F7")), ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(f"#{INK}")), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D7DBE4")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            story.extend((table, Spacer(1, 8)))
        elif kind == "code":
            language, code = value
            story.append(Paragraph(f"Code listing {code_number}. {escape(language.upper() or 'CODE')}", ParagraphStyle("CodeLabel", parent=body, fontName="Helvetica-Bold", fontSize=8, textColor=colors.HexColor(f"#{MUTED}"), spaceBefore=5, spaceAfter=3)))
            code_number += 1
            story.append(XPreformatted(escape(code), code_style))
        else:
            story.append(Paragraph(_pdf_inline(value), body))
    figure_number = 1
    for dataset in _datasets(structured):
        chart = BytesIO(_chart_png(dataset))
        unit = f"; unit: {dataset['unit']}" if dataset.get("unit") else ""
        caption = f"Figure {figure_number}. {dataset.get('title') or 'Data visualization'} ({dataset.get('x_label', 'Category')} by {dataset.get('y_label', 'Value')}{unit})"
        story.extend((Spacer(1, 10), KeepTogether([PDFImage(chart, width=6.5 * inch, height=3.52 * inch), Paragraph(f"<i>{escape(caption)}</i>", body)])))
        figure_number += 1
    for timeline in _timelines(structured):
        chart = BytesIO(_timeline_png(timeline))
        story.extend((Spacer(1, 10), KeepTogether([PDFImage(chart, width=6.5 * inch, height=2 * inch), Paragraph(f"<i>Figure {figure_number}. {escape(str(timeline.get('title') or 'Timeline'))}</i>", body)])))
        figure_number += 1
    for artifact in (structured or {}).get("sandbox_artifacts", []):
        if str(artifact.get("content_type", "")).startswith("image/") and artifact.get("base64"):
            image = BytesIO(base64.b64decode(artifact["base64"]))
            caption = f"Figure {figure_number}. {escape(str(artifact.get('filename') or 'Sandbox-generated chart'))}"
            story.extend((Spacer(1, 10), KeepTogether([PDFImage(image, width=6.5 * inch, height=3.8 * inch), Paragraph(f"<i>{caption}</i>", body)])))
            figure_number += 1
    structured = structured or {}
    claims, sources = deduplicate_claims(structured.get("claims") or []), structured.get("sources") or []
    if claims or sources:
        catalog = {str(source.get("id")): source for source in sources}
        appendix_heading = ParagraphStyle("AppendixHeading", parent=heading[2], spaceBefore=0, leading=21)
        story.extend((PageBreak(), Spacer(1, 8), Paragraph("Appendix A - Verification and sources", appendix_heading), Paragraph("This appendix contains the evidence trace. Internal registry identifiers are intentionally omitted.", body)))
        for claim in claims:
            status = _evidence_status(claim)
            story.append(Paragraph(f"<b>{escape(status)}:</b> {escape(str(claim.get('text') or 'Claim'))}", body))
            if claim.get("verification_reason"):
                story.append(Paragraph(f"<b>Reason:</b> {escape(str(claim['verification_reason']))}", body))
            refs = [catalog.get(str(ref)) for ref in claim.get("source_refs") or []]
            refs = [source for source in refs if source]
            if refs:
                links = []
                for source in refs:
                    label = escape(str(source.get("title") or source.get("url") or "Uploaded document"))
                    links.append(f'<link href="{escape(str(source["url"]))}" color="#{ACCENT}">{label}</link>' if source.get("url") else label)
                story.append(Paragraph("<b>Sources:</b> " + "; ".join(links), body))
        if sources:
            story.append(Paragraph("Source catalogue", heading[3]))
            seen: set[str] = set()
            source_number = 1
            for source in sources:
                identity = str(source.get("url") or source.get("title") or source.get("id"))
                if identity in seen:
                    continue
                seen.add(identity)
                label = escape(str(source.get("title") or source.get("filename") or "Uploaded document"))
                provider = f" — {escape(str(source['provider']))}" if source.get("provider") else ""
                url = f' — <link href="{escape(str(source["url"]))}" color="#{ACCENT}">{escape(str(source["url"]))}</link>' if source.get("url") else ""
                story.append(Paragraph(f"{source_number}. <b>{label}</b>{provider}{url}", body))
                source_number += 1
    pdf = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=inch, leftMargin=inch, topMargin=0.8 * inch, bottomMargin=0.8 * inch, title=title, author="OrchestAI")
    pdf.build(story, onFirstPage=_pdf_footer, onLaterPages=_pdf_footer)
    return _safe_filename(title, "pdf"), buffer.getvalue()
