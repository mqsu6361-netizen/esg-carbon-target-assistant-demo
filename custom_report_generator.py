from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from esg_disclosure import build_disclosure_status, disclosure_display, report_chapter_for_row
from esg_environment_report import _add_heading, _add_table, _add_text, _run_style
from project_registry import get_current_project


TEMPLATE_TITLES = {
    "ESG 披露草稿": "ESG 披露数据草稿",
    "环境专题报告": "环境绩效数据专题报告",
    "碳排放核查摘要": "碳排放数据核查摘要",
    "自定义指标简报": "自定义指标简报",
}


def clean_text(value: object) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def custom_report_filename(template: str) -> str:
    stem = TEMPLATE_TITLES.get(template, "自定义指标简报").replace(" ", "")
    project = get_current_project()
    safe_name = "".join(char for char in project["project_name"] if char not in '\\/:*?\"<>|').strip() or "项目"
    return f"{safe_name}_{stem}_{date.today().isoformat()}.docx"


def selected_data_preview(records: pd.DataFrame) -> pd.DataFrame:
    columns = ["esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "candidate_id"]
    preview = records.reindex(columns=columns).copy()
    return preview.rename(columns={
        "esg_topic": "主题", "emission_source": "子主题", "field_name": "指标", "value": "数值",
        "unit": "单位", "source_file_name": "证据文件", "page": "文件定位", "candidate_id": "证据编号",
    })


def build_custom_report_preview(
    template: str,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
) -> dict[str, object]:
    """Return the structured content shown before a Word report is generated."""
    profile = profile or {}
    records = records.copy()
    calculation_results = calculation_results.copy() if calculation_results is not None else pd.DataFrame()

    for column in ("esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "candidate_id", "original_text"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(clean_text)
    records.loc[records["esg_topic"].eq(""), "esg_topic"] = "待分类"

    calculation_columns = [
        "calculation_id", "calculation_name", "scope", "recalculated_emission_tco2e",
        "reported_emission_tco2e", "difference_rate", "calculation_status", "conclusion",
        "factor_source", "factor_locator", "factor_id", "formula",
    ]
    for column in calculation_columns:
        if column not in calculation_results.columns:
            calculation_results[column] = ""

    profile_fields = [
        ("company_name", "企业全称"), ("company_short_name", "企业简称"), ("industry", "所属行业"),
        ("main_business", "主营业务"), ("major_products", "主要产品"),
        ("headquarters", "总部或主要经营地"), ("operations_boundary", "主要经营/生产范围"),
        ("reporting_period", "报告期间"), ("reporting_standard", "编制依据"),
    ]
    governance_fields = [
        ("esg_governance_structure", "ESG 治理架构"), ("board_responsibility", "董事会/委员会职责"),
        ("esg_executive_department", "ESG 执行部门或机制"), ("stakeholder_engagement", "利益相关方沟通机制"),
        ("materiality_process", "实质性议题识别"),
    ]

    def profile_rows(fields: list[tuple[str, str]]) -> pd.DataFrame:
        return pd.DataFrame(
            [(label, clean_text(profile.get(key, ""))) for key, label in fields if clean_text(profile.get(key, ""))],
            columns=["项目", "内容"],
        )

    summary = pd.DataFrame(
        [
            ("报告模板", template),
            ("企业名称", clean_text(profile.get("company_name", "")) or "待补充"),
            ("报告年度", clean_text(profile.get("report_year", "")) or "待补充"),
            ("披露边界", clean_text(profile.get("reporting_boundary", "")) or "待补充"),
            ("已选指标条数", str(len(records))),
            ("已选核算结果条数", str(len(calculation_results))),
            ("证据文件数", str(records["source_file_name"].replace("", pd.NA).nunique())),
            ("数据主题", "、".join(records["esg_topic"].drop_duplicates().tolist()) or "仅使用核算结果"),
        ],
        columns=["项目", "内容"],
    )

    calculation_preview = calculation_results.reindex(columns=calculation_columns).copy()
    if not calculation_preview.empty:
        calculation_preview["独立复算 tCO₂e"] = pd.to_numeric(
            calculation_preview["recalculated_emission_tco2e"], errors="coerce"
        ).map(lambda value: f"{value:,.2f}" if pd.notna(value) else "待补充")
        calculation_preview = calculation_preview.rename(columns={
            "calculation_id": "核算编号", "calculation_name": "核算项目", "scope": "范围",
            "reported_emission_tco2e": "企业披露值 tCO₂e", "difference_rate": "差异率", "calculation_status": "状态",
        })[["核算编号", "核算项目", "范围", "独立复算 tCO₂e", "企业披露值 tCO₂e", "差异率", "状态"]]

    evidence = records.reindex(columns=["candidate_id", "source_file_name", "page", "field_name", "original_text"]).rename(columns={
        "candidate_id": "证据编号", "source_file_name": "文件", "page": "文件定位", "field_name": "指标", "original_text": "原文片段",
    })
    calculation_evidence = calculation_results.reindex(columns=["calculation_id", "factor_source", "factor_locator", "factor_id", "formula"]).rename(columns={
        "calculation_id": "核算编号", "factor_source": "因子来源", "factor_locator": "来源定位", "factor_id": "因子编号", "formula": "计算公式",
    })

    return {
        "title": TEMPLATE_TITLES.get(template, "自定义指标简报"),
        "summary": summary,
        "profile": profile_rows(profile_fields),
        "governance": profile_rows(governance_fields),
        "disclosure": disclosure_display(build_disclosure_status(_preview_knowledge(records, profile, calculation_results))),
        "metrics": selected_data_preview(records),
        "calculations": calculation_preview,
        "evidence": evidence,
        "calculation_evidence": calculation_evidence,
    }


def _preview_knowledge(
    records: pd.DataFrame,
    profile: dict[str, str],
    calculation_results: pd.DataFrame,
) -> pd.DataFrame:
    """Shape report input into the lightweight knowledge rows required by the checklist."""
    rows: list[dict[str, str]] = []
    for row in records.itertuples(index=False):
        rows.append({
            "knowledge_id": clean_text(getattr(row, "candidate_id", "")),
            "topic": f"{clean_text(getattr(row, 'esg_topic', ''))} {clean_text(getattr(row, 'emission_source', ''))}",
            "field_name": clean_text(getattr(row, "field_name", "")),
            "value": clean_text(getattr(row, "value", "")),
            "original_text": clean_text(getattr(row, "original_text", "")),
            "source_file_name": clean_text(getattr(row, "source_file_name", "")),
        })
    for field_key, value in profile.items():
        if clean_text(value):
            rows.append({
                "knowledge_id": f"PROFILE-{field_key}",
                "topic": "企业档案",
                "field_name": clean_text(field_key),
                "value": clean_text(value),
                "original_text": clean_text(value),
                "source_file_name": "企业档案已确认字段",
            })
    for row in calculation_results.itertuples(index=False):
        rows.append({
            "knowledge_id": clean_text(getattr(row, "calculation_id", "")),
            "topic": f"{clean_text(getattr(row, 'scope', ''))} {clean_text(getattr(row, 'emission_source', ''))}",
            "field_name": "独立复算排放量",
            "value": clean_text(getattr(row, "recalculated_emission_tco2e", "")),
            "original_text": clean_text(getattr(row, "formula", "")),
            "source_file_name": clean_text(getattr(row, "factor_source", "")),
        })
    return pd.DataFrame(rows)


def _add_profile_table(document: Document, profile: dict[str, str], fields: list[tuple[str, str]]) -> bool:
    rows = [[label, clean_text(profile.get(key, ""))] for key, label in fields if clean_text(profile.get(key, ""))]
    if not rows:
        _add_text(document, "企业档案中暂无已确认字段。本节未使用推断内容填充。")
        return False
    _add_table(document, ["项目", "内容"], rows)
    return True


def build_custom_report(
    template: str,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
) -> bytes:
    """Create a report only from user-confirmed uploaded data and its page-level evidence."""
    calculation_results = calculation_results.copy() if calculation_results is not None else pd.DataFrame()
    if records.empty and calculation_results.empty:
        raise ValueError("至少选择一条已确认指标或核算结果后才能生成报告。")
    title_text = TEMPLATE_TITLES.get(template, "自定义指标简报")
    profile = profile or {}
    records = records.copy()
    for column in ("esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "candidate_id", "original_text"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(clean_text)
    records.loc[records["esg_topic"].eq(""), "esg_topic"] = "待分类"

    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(title.add_run(title_text), bold=True, size=18)
    project = get_current_project()
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(16)
    _run_style(subtitle.add_run(f"由行业 ESG 与碳目标助手生成｜{project['industry_name']}｜生成日期：{date.today().isoformat()}"), size=10, color="4B5563")

    _add_heading(document, "1 报告说明")
    _add_text(document, "本报告仅使用用户在本系统中逐条确认的上传数据，以及企业档案中已确认的非空字段。每项数据均保留原始文件、PDF页码、原文片段和证据编号，以便复核。未被选择或未确认的候选项不会进入本报告。")
    _add_table(document, ["项目", "内容"], [
        ["报告模板", template],
        ["企业名称", clean_text(profile.get("company_name", "待补充")) or "待补充"],
        ["报告年度", clean_text(profile.get("report_year", "")) or project["report_year"] or "待补充"],
        ["行业模板", project["industry_name"]],
        ["披露边界", clean_text(profile.get("reporting_boundary", "待补充")) or "待补充"],
        ["已选指标条数", str(len(records))],
        ["已选核算结果条数", str(len(calculation_results))],
        ["证据文件数", str(records["source_file_name"].nunique())],
        ["数据主题", "、".join(records["esg_topic"].drop_duplicates().tolist()) or "仅使用核算结果"],
    ])

    _add_heading(document, "2 企业基本信息")
    _add_profile_table(document, profile, [
        ("company_name", "企业全称"), ("company_short_name", "企业简称"), ("industry", "所属行业"),
        ("main_business", "主营业务"), ("major_products", "主要产品"),
        ("headquarters", "总部或主要经营地"), ("operations_boundary", "主要经营/生产范围"),
        ("reporting_period", "报告期间"), ("reporting_standard", "编制依据"),
    ])

    _add_heading(document, "3 ESG治理与重要性议题")
    _add_profile_table(document, profile, [
        ("esg_governance_structure", "ESG治理架构"), ("board_responsibility", "董事会/委员会职责"),
        ("esg_executive_department", "ESG执行部门或机制"), ("stakeholder_engagement", "利益相关方沟通机制"),
        ("materiality_process", "实质性议题识别"),
    ])

    _add_heading(document, "4 ESG披露完整度检查")
    disclosure = disclosure_display(build_disclosure_status(_preview_knowledge(records, profile, calculation_results)))
    disclosure_rows = disclosure[["章节", "披露项", "数据状态", "报告状态", "证据编号"]].values.tolist()
    _add_text(document, "本检查仅针对本次选入报告的已确认资料及企业档案字段。待补充项目不会由系统自动填入报告正文。")
    _add_table(document, ["章节", "披露项", "数据状态", "报告状态", "证据编号"], disclosure_rows)

    _add_heading(document, "5 已选披露指标")
    if records.empty:
        _add_text(document, "本报告未选取单项披露指标。")
    else:
        records["_report_chapter"] = records.apply(
            lambda row: report_chapter_for_row(row.get("esg_topic", ""), row.get("field_name", "")), axis=1
        )
        for chapter, group in records.groupby("_report_chapter", sort=False):
            _add_heading(document, chapter, level=2)
            rows = [[
                clean_text(row.esg_topic), clean_text(row.field_name), clean_text(row.value), clean_text(row.unit),
                f"{clean_text(row.source_file_name)}｜文件定位 {clean_text(row.page)}",
            ] for row in group.itertuples(index=False)]
            _add_table(document, ["主题", "指标", "数值", "单位", "证据定位"], rows)

    _add_heading(document, "6 已确认独立核算结果")
    if calculation_results.empty:
        _add_text(document, "本报告未选取已确认的独立核算结果。")
    else:
        rows = [[
            clean_text(row.calculation_name), clean_text(row.scope),
            f"{float(row.recalculated_emission_tco2e):,.2f} tCO₂e",
            clean_text(row.reported_emission_tco2e) or "未比较",
            clean_text(row.calculation_status),
        ] for row in calculation_results.itertuples(index=False)]
        _add_table(document, ["核算项目", "范围", "独立复算", "企业披露值", "状态"], rows)
        for row in calculation_results.itertuples(index=False):
            _add_text(document, f"{clean_text(row.calculation_name)}：{clean_text(row.conclusion)}")

    _add_heading(document, "7 证据追溯")
    evidence_rows = [[
        clean_text(row.candidate_id), clean_text(row.source_file_name), clean_text(row.page),
        clean_text(row.field_name), clean_text(row.original_text),
    ] for row in records.itertuples(index=False)]
    _add_table(document, ["证据编号", "文件", "PDF页码", "指标", "原文片段"], evidence_rows)

    if not calculation_results.empty:
        calculation_evidence_rows = [[
            clean_text(row.calculation_id), clean_text(row.factor_source), clean_text(row.factor_locator),
            clean_text(row.factor_id), clean_text(row.formula),
        ] for row in calculation_results.itertuples(index=False)]
        _add_table(document, ["核算编号", "因子来源", "来源定位", "因子编号", "计算公式"], calculation_evidence_rows)

    _add_heading(document, "8 使用限制")
    if template == "碳排放核查摘要":
        _add_text(document, "本摘要展示已确认的碳相关活动数据或披露数据。若要形成独立复算结论，还需要适用的排放因子、边界说明、单位换算路径和原始核算凭证。")
    else:
        _add_text(document, "本报告是数据整理与披露草稿，不构成审计、鉴证、合规结论或对外正式 ESG 报告。对外使用前应由业务、ESG或法务负责人核对数据口径、组织边界、单位和更新情况。")

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(footer.add_run("行业 ESG 与碳目标助手｜已确认资料驱动的报告"), size=8.5, color="6B7280")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def save_custom_report(
    output_dir: Path,
    template: str,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / custom_report_filename(template)
    output_path.write_bytes(build_custom_report(template, records, profile, calculation_results))
    return output_path
