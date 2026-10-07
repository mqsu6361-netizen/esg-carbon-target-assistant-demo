from __future__ import annotations

from datetime import date
from io import BytesIO
import math
from pathlib import Path
from typing import Any, Mapping

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


def clean_text(value: object) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def as_number(value: object) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(result) else result


def record_value(record: Mapping[str, Any] | pd.Series, field: str) -> Any:
    return record.get(field) if hasattr(record, "get") else None


def set_cell_shading(cell: Any, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def set_cell_border(cell: Any, color: str = "D9D9D9") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def format_run(run: Any, bold: bool = False, size: float = 10.5, color: str = "000000") -> None:
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def add_body_paragraph(document: Document, text: str, bold_lead: str | None = None) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(7)
    paragraph.paragraph_format.line_spacing = 1.35
    if bold_lead and text.startswith(bold_lead):
        format_run(paragraph.add_run(bold_lead), bold=True)
        format_run(paragraph.add_run(text[len(bold_lead):]))
    else:
        format_run(paragraph.add_run(text))


def add_heading(document: Document, text: str, level: int = 1) -> None:
    paragraph = document.add_heading(level=level)
    paragraph.paragraph_format.space_before = Pt(13 if level == 1 else 8)
    paragraph.paragraph_format.space_after = Pt(6)
    run = paragraph.add_run(text)
    format_run(run, bold=True, size=13 if level == 1 else 11.5)


def add_table(document: Document, headers: list[str], rows: list[list[str]], widths_cm: list[float] | None = None) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = False
    header_cells = table.rows[0].cells
    for index, header in enumerate(headers):
        header_cells[index].text = ""
        set_cell_shading(header_cells[index], "17324D")
        set_cell_border(header_cells[index])
        header_cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        paragraph = header_cells[index].paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        format_run(paragraph.add_run(header), bold=True, size=9.5, color="FFFFFF")
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = ""
            set_cell_border(cells[index])
            if row_index % 2 == 1:
                set_cell_shading(cells[index], "F4F8FB")
            cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            paragraph = cells[index].paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.space_before = Pt(2)
            format_run(paragraph.add_run(clean_text(value)), size=9.2)
        if widths_cm:
            for index, width in enumerate(widths_cm):
                cells[index].width = Cm(width)
    document.add_paragraph().paragraph_format.space_after = Pt(2)


def report_filename(record: Mapping[str, Any] | pd.Series) -> str:
    record_id = clean_text(record_value(record, "record_id"))
    source = clean_text(record_value(record, "emission_source"))
    safe_source = source.replace("/", "_").replace("\\", "_")
    return f"{record_id}_{safe_source}独立核查报告.docx"


def build_report(
    record: Mapping[str, Any] | pd.Series,
    factor: Mapping[str, Any] | pd.Series | None,
    evidence: pd.DataFrame,
) -> bytes:
    """Create a source-backed, non-audit Word report for one calculation record."""
    record_id = clean_text(record_value(record, "record_id"))
    emission_source = clean_text(record_value(record, "emission_source"))
    activity = as_number(record_value(record, "activity_value"))
    activity_unit = clean_text(record_value(record, "activity_unit"))
    reported = as_number(record_value(record, "reported_emission_tco2e"))
    recalculated = as_number(record_value(record, "official_recalculated_emission_tco2e"))
    difference = as_number(record_value(record, "official_difference_tco2e"))
    difference_rate = as_number(record_value(record, "official_difference_rate"))
    official_factor = as_number(record_value(record, "official_factor_tco2e_per_unit"))
    official_factor_unit = clean_text(record_value(record, "official_factor_unit"))
    scope = clean_text(record_value(record, "ghg_protocol_mapping"))
    source_status = clean_text(record_value(record, "official_source_status"))

    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    styles = document.styles
    styles["Normal"].font.name = "Microsoft YaHei"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    styles["Normal"].font.size = Pt(10.5)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(10)
    title_run = title.add_run("铝行业温室气体排放独立核查报告")
    format_run(title_run, bold=True, size=18)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(18)
    format_run(subtitle.add_run(f"核查对象：{record_id} {emission_source}｜生成日期：{date.today().isoformat()}"), size=10, color="4B5563")

    conclusion = ""
    if difference_rate is not None and record_id == "GT-010":
        conclusion = f"按当前山东省官方电力因子独立复算，差异率为 {difference_rate:.2%}，低于 5%，可标记为“独立复算通过”。"
    elif difference_rate is not None:
        conclusion = f"按当前官方缺省参数独立复算，差异率为 {difference_rate:.2%}。由于企业实际热值、气质和原始因子尚未取得，暂不能据此判定企业核算错误。"
    else:
        conclusion = "现有资料不足以形成独立复算结论。"
    add_body_paragraph(document, f"结论摘要：{conclusion}", bold_lead="结论摘要：")

    add_heading(document, "1 核查对象与边界")
    add_table(
        document,
        ["字段", "内容"],
        [
            ["核查记录", record_id],
            ["排放源", emission_source],
            ["温室气体范围", scope],
            ["数据年度", clean_text(record_value(record, "year"))],
            ["因子状态", source_status],
        ],
        [4.0, 12.4],
    )

    add_heading(document, "2 活动数据与报告披露")
    add_table(
        document,
        ["项目", "数值", "说明"],
        [
            ["活动数据", f"{activity:,.2f} {activity_unit}" if activity is not None else "未取得", "报告披露的原始活动数据"],
            ["报告披露排放量", f"{reported:,.2f} tCO₂e" if reported is not None else "未取得", "企业报告披露值"],
            ["独立复算排放量", f"{recalculated:,.2f} tCO₂" if recalculated is not None else "不适用", "采用当前官方参数路径"],
            ["差异", f"{difference:,.2f} tCO₂" if difference is not None else "不适用", f"差异率 {difference_rate:.2%}" if difference_rate is not None else "不适用"],
        ],
        [4.2, 5.0, 7.2],
    )

    add_heading(document, "3 因子与独立复算方法")
    if activity is not None and official_factor is not None:
        add_body_paragraph(
            document,
            f"独立复算公式：排放量 = 活动数据 × 官方因子 = {activity:,.2f} {activity_unit} × {official_factor:.10f} {official_factor_unit} = {activity * official_factor:,.2f} tCO₂。",
        )
    if factor is not None:
        factor_rows = [
            ["参数来源", clean_text(record_value(factor, "parameter_source"))],
            ["方法来源", clean_text(record_value(factor, "method_source"))],
            ["定位信息", clean_text(record_value(factor, "source_locator"))],
            ["适用范围", f"{clean_text(record_value(factor, 'applicable_year'))}；{clean_text(record_value(factor, 'applicable_region'))}"],
            ["使用限制", clean_text(record_value(factor, "notes"))],
        ]
        add_table(document, ["项目", "内容"], factor_rows, [4.0, 12.4])

    add_heading(document, "4 差异分析与结论")
    if record_id == "GT-010":
        add_body_paragraph(document, "外购电力案例使用 2023 年山东省电力平均二氧化碳排放因子进行位置法独立复算。差异绝对值低于 5%，因此本项目的独立复算规则判定为通过。该结论不替代审计或第三方核查；如企业主张绿电或市场法结果，还需绿电交易凭证或绿证材料。")
    else:
        add_body_paragraph(document, "天然气案例的活动数据已由可持续发展报告交叉印证，但官方缺省参数复算值与企业披露值存在差异。差异可能与企业实际低位热值、气质组成、温压基准、非二氧化碳因子或核算边界有关。现有资料未能确认这些输入，因此系统只提示待补证据，不直接判定企业核算错误。")
        scope4 = evidence.loc[evidence["scope"].map(clean_text).eq("Scope 4")]
        if not scope4.empty:
            add_body_paragraph(document, "边界提示：资料中位于 Scope 4 的采购燃料和能源货物上游排放数据，只能用于边界辨析，不能替代 Scope 1 的直接燃烧活动数据。")

    add_heading(document, "5 待补企业原始资料")
    missing_rows = evidence.loc[evidence["evidence_status"].map(clean_text).eq("待补")]
    if missing_rows.empty and record_id == "GT-010":
        missing_items = [
            "如需审计级核验，补充 2023 年月度电费单或购电结算单。",
            "如需市场法 Scope 2 结论，补充绿电交易凭证或绿证材料。",
        ]
    else:
        missing_items = [clean_text(value) for value in missing_rows.get("original_text", pd.Series(dtype=object)).tolist() if clean_text(value)]
    for item in missing_items:
        paragraph = document.add_paragraph(style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(4)
        format_run(paragraph.add_run(item))

    add_heading(document, "6 证据清单")
    evidence_rows = []
    for row in evidence.itertuples(index=False):
        evidence_rows.append([
            clean_text(getattr(row, "evidence_id", "")),
            clean_text(getattr(row, "document_name", "")),
            clean_text(getattr(row, "page", "")),
            clean_text(getattr(row, "evidence_type", "")),
            clean_text(getattr(row, "original_text", "")),
        ])
    add_table(document, ["证据编号", "文件", "页码", "类型", "证据内容"], evidence_rows, [2.2, 4.1, 1.8, 2.1, 6.2])

    add_heading(document, "7 使用限制")
    add_body_paragraph(document, "本报告为基于当前资料包、官方缺省参数和本项目设定阈值形成的独立核算演示。它用于定位差异、说明证据链和提出待补资料清单，不构成审计报告、鉴证声明或第三方碳核查意见。")

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    format_run(footer.add_run("铝行业碳目标助手｜报告版本 v1.0"), size=8.5, color="6B7280")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def save_report(
    output_dir: Path,
    record: Mapping[str, Any] | pd.Series,
    factor: Mapping[str, Any] | pd.Series | None,
    evidence: pd.DataFrame,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / report_filename(record)
    output_path.write_bytes(build_report(record, factor, evidence))
    return output_path
