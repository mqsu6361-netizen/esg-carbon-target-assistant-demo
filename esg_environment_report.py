from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


SOURCE_DOCUMENT = "创新集团2023年esg.pdf"
SOURCE_LABEL = "创新新材 2023 环境、社会及管治报告"
SOURCE_METRIC_PAGE = "报告第89–90页（PDF第47页）"
SOURCE_MANAGEMENT_PAGE = "报告第19–22、47–48页（PDF第12–13、26页）"

ENVIRONMENT_METRICS: tuple[dict[str, str], ...] = (
    {"category": "气候与能源", "indicator": "温室气体排放总量", "value": "865,967.35", "unit": "tCO₂e", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "范围一温室气体排放", "value": "387,053.55", "unit": "tCO₂e", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "范围二温室气体排放", "value": "478,913.80", "unit": "tCO₂e", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "能源消耗总量", "value": "272,109.36", "unit": "tce", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "直接能源消耗总量", "value": "203,646.04", "unit": "tce", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "天然气消耗量", "value": "166,541,868.00", "unit": "m³", "source": SOURCE_METRIC_PAGE},
    {"category": "气候与能源", "indicator": "外购电力", "value": "557,065,287.99", "unit": "kWh", "source": SOURCE_METRIC_PAGE},
    {"category": "资源与水", "indicator": "总取水量", "value": "2,647,465.33", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "资源与水", "indicator": "工业废水达标排放总量", "value": "19,499.00", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "大气污染物", "indicator": "SOx排放量", "value": "20.72", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "大气污染物", "indicator": "NOx排放量", "value": "208.86", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "大气污染物", "indicator": "颗粒物排放量", "value": "43.78", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "大气污染物", "indicator": "VOC排放量", "value": "2.01", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "废弃物与循环", "indicator": "有害废弃物产生总量", "value": "61,141.56", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "废弃物与循环", "indicator": "一般工业固废产生总量", "value": "637,436.18", "unit": "t", "source": SOURCE_METRIC_PAGE},
    {"category": "废弃物与循环", "indicator": "再生铝回收总量", "value": "698,900.00", "unit": "t", "source": SOURCE_METRIC_PAGE},
)


def _run_style(run: Any, *, bold: bool = False, size: float = 10.5, color: str = "000000") -> None:
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def _shade(cell: Any, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _add_heading(document: Document, text: str, level: int = 1) -> None:
    paragraph = document.add_heading(level=level)
    paragraph.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    paragraph.paragraph_format.space_after = Pt(5)
    _run_style(paragraph.add_run(text), bold=True, size=13 if level == 1 else 11.5)


def _add_text(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(7)
    paragraph.paragraph_format.line_spacing = 1.35
    _run_style(paragraph.add_run(text))


def _add_table(document: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = True
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        _shade(cell, "17324D")
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run_style(paragraph.add_run(header), bold=True, size=9.2, color="FFFFFF")
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cell = cells[index]
            cell.text = ""
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index % 2:
                _shade(cell, "F4F8FB")
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2)
            _run_style(paragraph.add_run(value), size=9)
    document.add_paragraph().paragraph_format.space_after = Pt(2)


def esg_report_filename() -> str:
    return "创新新材_2023_ESG环境绩效报告草稿.docx"


def build_esg_environment_report() -> bytes:
    """Create an evidence-linked E-section draft, deliberately not a full ESG report."""
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(title.add_run("创新新材 2023 ESG 环境绩效报告草稿"), bold=True, size=18)
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(16)
    _run_style(subtitle.add_run(f"数据年度：2023｜生成日期：{date.today().isoformat()}｜环境 E 模块"), size=10, color="4B5563")

    _add_text(document, "报告定位：本文件将现有 ESG 报告中已披露、可定位页码的环境指标整理为可预览、可下载的环境绩效草稿，并保留证据出处。它不是完整 ESG 报告，不覆盖社会（S）和管治（G）主题，也不构成审计、鉴证或 GRI 合规声明。")

    _add_heading(document, "1 报告边界与证据基础")
    _add_table(document, ["项目", "说明"], [
        ["报告主体", "创新新材（用户确认“创新集团”为同一报告主体的常用称谓）"],
        ["报告期间", "2023年1月1日至2023年12月31日"],
        ["数据边界", "以《创新新材2023环境、社会及管治报告》披露口径为准；关键绩效指标覆盖范围与公司合并报表范围相同。"],
        ["主证据", f"{SOURCE_DOCUMENT}，{SOURCE_METRIC_PAGE}"],
        ["环境管理证据", f"{SOURCE_DOCUMENT}，{SOURCE_MANAGEMENT_PAGE}"],
    ])

    _add_heading(document, "2 环境绩效指标")
    for category in ("气候与能源", "资源与水", "大气污染物", "废弃物与循环"):
        rows = [[item["indicator"], item["value"], item["unit"], item["source"]] for item in ENVIRONMENT_METRICS if item["category"] == category]
        _add_heading(document, category, level=2)
        _add_table(document, ["指标", "2023年披露值", "单位", "证据定位"], rows)

    _add_heading(document, "3 已披露的环境管理实践")
    _add_table(document, ["主题", "已披露内容", "证据定位"], [
        ["绿色原料与循环", "使用绿电铝和再生铝144.06万吨；综合循环利用再生铝101.39万吨；通过ISO 14001环境管理体系认证的子公司占比100%。", "报告第19–20页（PDF第12页）"],
        ["节能与减排", "披露环保资金投入5,892.98万元；余热回收发电3,564万kWh；清洁技术改造预计年节约天然气173万m³。", "报告第21–22页（PDF第13页）"],
        ["水与废弃物", "循环冷却水用而不外排；部分生产废水回用；危险废弃物委托有资质第三方处置，并说明以零填埋为目标。", "报告第47–48页（PDF第26页）"],
    ])

    _add_heading(document, "4 与碳核算模块的衔接")
    _add_text(document, "本项目的铝行业碳目标助手已对天然气和外购电力建立独立复算与证据追溯案例。ESG报告披露的全公司温室气体与能源总量，与专项案例可能存在组织边界、数据口径和汇总范围差异，不能直接以某一专项案例替代本页全公司 ESG 指标。")

    _add_heading(document, "5 披露缺口与下一步人工核验")
    _add_table(document, ["待补或待核验项", "原因", "建议材料或动作"], [
        ["范围三温室气体排放", "现有 ESG 报告 GRI 对照中未披露该数值。", "供应链、运输、采购原料等 Scope 3 核算边界、活动数据与因子清单。"],
        ["能源与水资源强度", "当前已提取总量与部分产品温室气体强度，尚未建立统一分母及逐年可比口径。", "产品产量、营业收入或其他选定强度分母，以及2022年同口径数据。"],
        ["废弃物去向与回收率", "已披露产生/处置总量，但尚未形成可审计的去向分类和回收率计算表。", "危废及一般固废台账、转移联单、资源化利用证明。"],
        ["环境合规与第三方保证", "报告披露管理实践，不等于对所有环境数据完成第三方鉴证。", "环境监测报告、排污许可执行报告、第三方鉴证声明。"],
    ])

    _add_heading(document, "6 使用限制")
    _add_text(document, "本草稿仅使用项目文件夹内已提供的公开 ESG 报告，并逐项标注来源页码。生成前应由业务或 ESG 负责人核对指标口径、合并范围、单位及当期更正信息；确认后再用于对外披露。")

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(footer.add_run("铝行业碳目标助手｜ESG 环境模块 v1.0"), size=8.5, color="6B7280")
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def save_esg_environment_report(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / esg_report_filename()
    output_path.write_bytes(build_esg_environment_report())
    return output_path
