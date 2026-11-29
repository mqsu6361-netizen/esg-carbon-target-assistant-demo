from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Cm, Pt

from esg_disclosure import build_disclosure_status, disclosure_display, report_chapter_for_row
from esg_environment_report import _add_heading, _add_table, _add_text, _run_style
from project_registry import get_current_project
from report_preflight import build_publication_preflight
from report_content import approval_record_frame
from report_visuals import key_performance_table, scope_emission_chart_png


REPORT_TEMPLATE_OPTIONS = ["完整 ESG 工作草稿", "环境与碳数据附件", "管理层指标简报", "ESG 正式版候选报告"]

TEMPLATE_TITLES = {
    "完整 ESG 工作草稿": "ESG 工作草稿（可追溯底稿）",
    "环境与碳数据附件": "环境与碳数据附件",
    "管理层指标简报": "ESG 管理层指标简报",
    "ESG 正式版候选报告": "环境、社会及治理（ESG）报告（候选稿）",
}

TEMPLATE_DESCRIPTIONS = {
    "完整 ESG 工作草稿": "用于形成正式 ESG 报告前的完整可追溯底稿：企业档案、治理、披露缺口、指标、核算和证据都会保留。",
    "环境与碳数据附件": "用于环境/碳专业复核或作为正式报告附件：仅保留环境与碳指标、Scope 核算、因子和来源证据。",
    "管理层指标简报": "用于内部沟通：聚焦核心指标、数据成熟度、缺口和需要管理层确认的事项，不展开完整原文证据。",
    "ESG 正式版候选报告": "用于进入企业审阅、修改与批准流程的完整候选稿。仅在报告基础、证据追溯及 E/S/G 最低覆盖检查通过后生成；不等同于审计、鉴证或合规结论。",
}

LEGACY_TEMPLATE_ALIASES = {
    "ESG 披露草稿": "完整 ESG 工作草稿",
    "环境专题报告": "环境与碳数据附件",
    "碳排放核查摘要": "环境与碳数据附件",
    "自定义指标简报": "管理层指标简报",
}


def clean_text(value: object) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def normalize_template(template: str) -> str:
    normalized = LEGACY_TEMPLATE_ALIASES.get(template, template)
    if normalized not in TEMPLATE_TITLES:
        raise ValueError("无效的报告输出类型。")
    return normalized


def report_template_description(template: str) -> str:
    return TEMPLATE_DESCRIPTIONS[normalize_template(template)]


def _environment_records(records: pd.DataFrame) -> pd.DataFrame:
    """Keep only environment or carbon-related metrics for the technical attachment."""
    if records.empty:
        return records.copy()
    searchable_columns = [column for column in ("esg_topic", "emission_source", "field_name", "scope") if column in records.columns]
    searchable = records.reindex(columns=searchable_columns).fillna("").astype(str).agg(" ".join, axis=1)
    terms = ("环境", "碳", "温室", "排放", "能源", "电力", "天然气", "水", "废弃", "污染", "scope")
    mask = searchable.str.lower().map(lambda value: any(term.lower() in value for term in terms))
    return records.loc[mask].copy()


def _source_file_summary(records: pd.DataFrame) -> pd.DataFrame:
    if records.empty:
        return pd.DataFrame([{"来源文件": "—", "引用定位": "本报告未选取单项指标", "引用指标数": "—"}])
    rows = []
    for name, group in records.groupby("source_file_name", dropna=False):
        locations = "、".join(sorted({clean_text(value) for value in group["page"] if clean_text(value)})) or "待补充"
        rows.append({"来源文件": clean_text(name) or "待补充", "引用定位": locations, "引用指标数": len(group)})
    return pd.DataFrame(rows)


def custom_report_filename(template: str) -> str:
    stem = TEMPLATE_TITLES[normalize_template(template)].replace(" ", "")
    project = get_current_project()
    safe_name = "".join(char for char in project["project_name"] if char not in '\\/:*?\"<>|').strip() or "项目"
    return f"{safe_name}_{stem}_{datetime.now():%Y%m%d-%H%M%S}.docx"


def release_package_filename() -> str:
    project = get_current_project()
    safe_name = "".join(char for char in project["project_name"] if char not in '\\/:*?\"<>|').strip() or "项目"
    return f"{safe_name}_ESG发布审批包_{datetime.now():%Y%m%d-%H%M%S}.zip"


def _add_cover_page(
    document: Document,
    title_text: str,
    project: dict[str, str],
    profile: dict[str, str],
    record_count: int,
    calculation_count: int,
) -> str:
    """Add a clearly labelled internal-draft cover before report content."""
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    for _ in range(5):
        document.add_paragraph()

    draft = document.add_paragraph()
    draft.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(draft.add_run("内部工作草稿｜人工复核必需"), bold=True, size=13, color="B45309")

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(title.add_run(title_text), bold=True, size=24, color="0F766E")

    project_name = clean_text(profile.get("company_name", "")) or project["project_name"]
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(subtitle.add_run(project_name), bold=True, size=15)

    details = document.add_paragraph()
    details.alignment = WD_ALIGN_PARAGRAPH.CENTER
    details.paragraph_format.space_before = Pt(16)
    details.paragraph_format.space_after = Pt(18)
    _run_style(
        details.add_run(
            f"行业模板：{project['industry_name']}\n"
            f"报告年度：{clean_text(profile.get('report_year', '')) or project['report_year'] or '待补充'}\n"
            f"生成时间：{generated_at}\n"
            f"已选数据：{record_count} 条指标、{calculation_count} 项核算结果"
        ),
        size=11,
        color="4B5563",
    )

    notice = document.add_paragraph()
    notice.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(
        notice.add_run("本文件为数据整理草稿，不构成审计、鉴证、合规结论或正式对外报告。"),
        size=10,
        color="9A3412",
    )
    notice.add_run().add_break(WD_BREAK.PAGE)
    return generated_at


def _add_candidate_cover_page(
    document: Document,
    project: dict[str, str],
    profile: dict[str, str],
    record_count: int,
    calculation_count: int,
) -> str:
    """Cover for a review-ready candidate, not a public final report."""
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    for _ in range(4):
        document.add_paragraph()

    status = document.add_paragraph()
    status.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(status.add_run("发布候选稿｜待人工审批"), bold=True, size=13, color="17324D")

    company = clean_text(profile.get("company_name", "")) or project["project_name"]
    title = clean_text(profile.get("report_title", "")) or f"{company} {clean_text(profile.get('report_year', '')) or project['report_year']} 环境、社会及治理（ESG）报告"
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(heading.add_run(title), bold=True, size=23, color="17324D")

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_before = Pt(18)
    _run_style(
        subtitle.add_run(
            f"报告主体：{company}\n"
            f"报告期间：{clean_text(profile.get('reporting_period', '')) or clean_text(profile.get('report_year', '')) or project['report_year']}\n"
            f"编制依据：{clean_text(profile.get('reporting_standard', ''))}\n"
            f"生成时间：{generated_at}｜已引用 {record_count} 条指标、{calculation_count} 项核算结果"
        ),
        size=10.5,
        color="4B5563",
    )

    notice = document.add_paragraph()
    notice.alignment = WD_ALIGN_PARAGRAPH.CENTER
    notice.paragraph_format.space_before = Pt(22)
    _run_style(
        notice.add_run("本候选稿仅可在完成业务、ESG、财务/环境与管理层审批后作为对外版本依据。"),
        size=10,
        color="9A3412",
    )
    notice.add_run().add_break(WD_BREAK.PAGE)
    return generated_at


def _add_draft_header(section) -> None:
    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(header.add_run("内部工作草稿｜仅供人工复核"), bold=True, size=8.5, color="9CA3AF")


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
    report_content: dict[str, str] | None = None,
) -> dict[str, object]:
    """Return the structured content shown before a Word report is generated."""
    template = normalize_template(template)
    profile = profile or {}
    report_content = report_content or {}
    records = records.copy()
    calculation_results = calculation_results.copy() if calculation_results is not None else pd.DataFrame()

    for column in ("esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "candidate_id", "original_text"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(clean_text)
    records.loc[records["esg_topic"].eq(""), "esg_topic"] = "待分类"
    if template == "环境与碳数据附件":
        records = _environment_records(records)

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
    preflight = build_publication_preflight(records, profile, calculation_results)

    return {
        "report_type": template,
        "title": TEMPLATE_TITLES.get(template, "自定义指标简报"),
        "description": report_template_description(template),
        "summary": summary,
        "profile": profile_rows(profile_fields),
        "governance": profile_rows(governance_fields),
        "disclosure": disclosure_display(build_disclosure_status(_preview_knowledge(records, profile, calculation_results))),
        "metrics": selected_data_preview(records),
        "calculations": calculation_preview,
        "evidence": evidence,
        "calculation_evidence": calculation_evidence,
        "source_files": _source_file_summary(records),
        "preflight": preflight,
        "narratives": report_content,
        "kpis": key_performance_table(records),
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


def _add_source_file_section(document: Document, records: pd.DataFrame, section_number: int | str) -> None:
    _add_heading(document, f"{section_number} 来源文件清单")
    source_rows = _source_file_summary(records).astype(str).values.tolist()
    _add_table(document, ["来源文件", "引用定位", "引用指标数"], source_rows)


def _add_review_section(document: Document, section_number: int | str) -> None:
    _add_heading(document, f"{section_number} 人工复核与批准")
    _add_text(document, "对外使用或作为管理决策依据前，请由相关责任人核对数据边界、统计口径、单位、来源文件、计算方法和报告表述。")
    _add_table(document, ["复核角色", "姓名/部门", "复核结论", "签字/日期"], [
        ["数据提供人", "", "□ 已核对来源与口径", ""],
        ["ESG/业务复核", "", "□ 已核对披露内容", ""],
        ["环境/财务复核", "", "□ 已核对核算与单位", ""],
        ["最终批准人", "", "□ 同意作为正式版本依据", ""],
    ])


def _finish_document(document: Document, section, footer_text: str = "行业 ESG 与碳目标助手｜内部工作草稿｜已确认资料驱动") -> bytes:
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(footer.add_run(footer_text), size=8.5, color="6B7280")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _add_candidate_contents(document: Document) -> None:
    _add_heading(document, "目录")
    _add_text(document, "管理层致辞（如适用）\n一、关于本报告\n二、ESG治理、利益相关方与重要性议题\n三、环境：应对气候变化与资源管理\n四、社会：员工、安全与价值链\n五、治理：规范经营与风险管理\n六、关键绩效与核算结果\n七、未来展望\n八、指标索引、证据与审批\n九、来源文件清单\n十、人工复核与批准")


def _candidate_metrics_by_chapter(records: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    if records.empty:
        return []
    rows = records.copy()
    rows["_report_chapter"] = rows.apply(
        lambda row: report_chapter_for_row(row.get("esg_topic", ""), row.get("field_name", "")), axis=1
    )
    chapter_order = ["环境绩效", "社会绩效", "管治与供应链", "行业环境绩效", "其他已确认数据"]
    return [(chapter, rows.loc[rows["_report_chapter"].eq(chapter)].copy()) for chapter in chapter_order if not rows.loc[rows["_report_chapter"].eq(chapter)].empty]


def _add_candidate_metric_table(document: Document, group: pd.DataFrame) -> None:
    rows = [[
        clean_text(row.field_name), clean_text(row.value), clean_text(row.unit),
        f"{clean_text(row.source_file_name)}｜{clean_text(row.page)}",
    ] for row in group.itertuples(index=False)]
    _add_table(document, ["指标", "本期数据", "单位", "证据定位"], rows)


def _build_formal_candidate_report(
    document: Document,
    records: pd.DataFrame,
    calculation_results: pd.DataFrame,
    profile: dict[str, str],
    project: dict[str, str],
    generated_at: str,
    report_content: dict[str, str],
) -> None:
    """Create a structured candidate report using only confirmed, selected data."""
    _add_candidate_contents(document)

    chair_message = clean_text(report_content.get("chair_message", ""))
    if chair_message:
        _add_heading(document, "管理层致辞")
        _add_text(document, chair_message)

    _add_heading(document, "一、关于本报告")
    _add_text(document, "本报告围绕环境、社会及治理议题，披露报告主体在本报告期间的管理实践与已确认绩效信息。所有量化指标均引用至本地已确认资料；未确认信息不会被系统推断或补写。")
    _add_table(document, ["项目", "说明"], [
        ["报告主体", clean_text(profile.get("company_name", "")) or project["project_name"]],
        ["报告期间", clean_text(profile.get("reporting_period", "")) or clean_text(profile.get("report_year", "")) or project["report_year"]],
        ["披露边界", clean_text(profile.get("reporting_boundary", ""))],
        ["编制依据", clean_text(profile.get("reporting_standard", ""))],
        ["主要业务", clean_text(profile.get("main_business", "")) or clean_text(profile.get("major_products", ""))],
        ["数据生成时间", generated_at],
    ])

    _add_heading(document, "二、ESG治理、利益相关方与重要性议题")
    _add_text(document, "公司已确认的 ESG 治理与重要性议题信息如下。对外发布前，应由治理责任部门进一步核对职责分工、会议/监督机制和本年度实施情况。")
    _add_profile_table(document, profile, [
        ("esg_governance_structure", "ESG治理架构"),
        ("board_responsibility", "董事会/委员会职责"),
        ("esg_executive_department", "ESG执行部门或机制"),
        ("stakeholder_engagement", "利益相关方沟通机制"),
        ("materiality_process", "实质性议题识别"),
    ])

    annual_highlights = clean_text(report_content.get("annual_highlights", ""))
    if annual_highlights:
        _add_heading(document, "年度可持续发展亮点", level=2)
        _add_text(document, annual_highlights)

    chapter_labels = {
        "环境绩效": ("三、环境：应对气候变化与资源管理", "本章呈现已确认的环境与气候相关数据。年度比较、目标进展和强度指标仅在具备同口径历史数据与分母时加入。"),
        "社会绩效": ("四、社会：员工、安全与价值链", "本章呈现已确认的员工、培训、职业健康安全或供应链相关信息。"),
        "管治与供应链": ("五、治理：规范经营与风险管理", "本章呈现已确认的治理、合规、商业道德或供应链管理信息。"),
        "行业环境绩效": ("三、环境：行业重点与资源循环", "本节补充与当前行业模板相关的已确认环境绩效信息。"),
        "其他已确认数据": ("六、其他已确认绩效信息", "以下信息已被确认并保留原始证据，待人工判断其在正式报告中的最佳归属。"),
    }
    added_sections: set[str] = set()
    for chapter, group in _candidate_metrics_by_chapter(records):
        heading, lead = chapter_labels[chapter]
        if heading not in added_sections:
            _add_heading(document, heading)
            _add_text(document, lead)
            added_sections.add(heading)
        _add_heading(document, f"{chapter}关键绩效", level=2)
        _add_candidate_metric_table(document, group)
        narrative_key = {
            "环境绩效": "environment_narrative",
            "行业环境绩效": "environment_narrative",
            "社会绩效": "social_narrative",
            "管治与供应链": "governance_narrative",
        }.get(chapter, "")
        narrative = clean_text(report_content.get(narrative_key, "")) if narrative_key else ""
        if narrative:
            _add_heading(document, "经管理层确认的实践说明", level=2)
            _add_text(document, narrative)

    _add_heading(document, "六、关键绩效与核算结果")
    kpis = key_performance_table(records)
    if not kpis.empty:
        _add_heading(document, "关键绩效概览", level=2)
        _add_table(document, ["主题", "指标", "本期数据", "单位"], kpis.astype(str).values.tolist())
    chart = scope_emission_chart_png(records, calculation_results)
    if chart is not None:
        document.add_picture(chart, width=Cm(14.5))
        caption = document.add_paragraph()
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run_style(caption.add_run("图 1 温室气体排放范围构成（仅展示同口径、已确认数据）"), size=9, color="4B5563")
    else:
        _add_text(document, "范围排放图未生成：当前缺少至少两项同口径、已确认的 Scope 1/2/3 排放数据。系统不会用不可比或推断数据绘图。")
    if calculation_results.empty:
        _add_text(document, "本次候选稿未纳入独立碳核算结果。若披露碳排放或减排目标，请在专项核算完成并经复核后补充本节。")
    else:
        rows = [[
            clean_text(row.calculation_name), clean_text(row.scope),
            f"{float(row.recalculated_emission_tco2e):,.2f} tCO₂e",
            clean_text(row.calculation_status), clean_text(row.conclusion),
        ] for row in calculation_results.itertuples(index=False)]
        _add_table(document, ["核算项目", "范围", "独立复算", "状态", "复核结论"], rows)

    future_outlook = clean_text(report_content.get("future_outlook", ""))
    _add_heading(document, "七、未来展望")
    if future_outlook:
        _add_text(document, future_outlook)
    else:
        _add_text(document, "本候选稿尚未纳入经确认的未来展望。正式发布前，请由管理层或相关责任部门补充已批准的行动重点、时间安排及适用目标。")

    _add_heading(document, "八、指标索引、证据与审批")
    _add_text(document, "下表为本候选稿的本地可追溯索引。该索引支持内部复核，不替代外部鉴证、法定披露清单或交易所合规意见。")
    evidence_rows = [[
        clean_text(row.candidate_id), clean_text(row.field_name), clean_text(row.source_file_name),
        clean_text(row.page), clean_text(row.original_text),
    ] for row in records.itertuples(index=False)]
    _add_table(document, ["证据编号", "指标", "来源文件", "定位", "原文片段"], evidence_rows)
    _add_source_file_section(document, records, "九、")
    _add_review_section(document, "十、")


def _build_environment_attachment(
    document: Document,
    records: pd.DataFrame,
    calculation_results: pd.DataFrame,
    profile: dict[str, str],
) -> None:
    _add_heading(document, "1 附件用途与数据边界")
    _add_text(document, "本附件用于环境与碳数据的专业复核和正式报告引用。仅纳入已确认的环境/碳相关指标及已确认独立核算结果；不会补写未确认数据。")
    _add_table(document, ["项目", "内容"], [
        ["企业名称", clean_text(profile.get("company_name", "")) or "待补充"],
        ["报告期间", clean_text(profile.get("reporting_period", "")) or clean_text(profile.get("report_year", "")) or "待补充"],
        ["组织/披露边界", clean_text(profile.get("reporting_boundary", "")) or "待补充"],
        ["环境与碳指标条数", str(len(records))],
        ["独立核算结果条数", str(len(calculation_results))],
    ])

    _add_heading(document, "2 已确认环境与碳指标")
    if records.empty:
        _add_text(document, "未从本次选择中识别到环境或碳相关指标。请在工作台中选择环境/碳指标，或选择已确认核算结果。")
    else:
        rows = [[
            clean_text(row.esg_topic), clean_text(row.emission_source), clean_text(row.field_name),
            clean_text(row.value), clean_text(row.unit), f"{clean_text(row.source_file_name)}｜{clean_text(row.page)}",
        ] for row in records.itertuples(index=False)]
        _add_table(document, ["主题", "排放源/子主题", "指标", "数值", "单位", "证据定位"], rows)

    _add_heading(document, "3 Scope 核算与差异复核")
    if calculation_results.empty:
        _add_text(document, "本次未选择已确认独立核算结果。若需形成碳核算附件，请先在“核算分析”完成并确认活动数据、因子、公式和差异判断。")
    else:
        rows = [[
            clean_text(row.calculation_name), clean_text(row.scope),
            f"{float(row.recalculated_emission_tco2e):,.2f} tCO₂e",
            clean_text(row.reported_emission_tco2e) or "未比较", clean_text(row.calculation_status),
        ] for row in calculation_results.itertuples(index=False)]
        _add_table(document, ["核算项目", "范围", "独立复算", "企业披露值", "状态"], rows)
        _add_heading(document, "3.1 因子、公式与结论", level=2)
        for row in calculation_results.itertuples(index=False):
            _add_text(document, f"{clean_text(row.calculation_name)}：{clean_text(row.conclusion)}")
            _add_text(document, f"公式：{clean_text(row.formula)}｜因子：{clean_text(row.factor_source)}｜定位：{clean_text(row.factor_locator)}")

    _add_heading(document, "4 待补专业核算材料")
    _add_text(document, "请补齐原始能源结算单或台账、适用排放因子版本、单位换算路径、组织与运营边界说明，以及必要的原始凭证。未补齐前，不应将本附件作为审计或鉴证结论。")
    _add_source_file_section(document, records, 5)
    _add_review_section(document, 6)


def _build_management_brief(
    document: Document,
    records: pd.DataFrame,
    calculation_results: pd.DataFrame,
    profile: dict[str, str],
) -> None:
    _add_heading(document, "1 管理层摘要")
    disclosure = disclosure_display(build_disclosure_status(_preview_knowledge(records, profile, calculation_results)))
    ready_count = int(disclosure["数据状态"].eq("已具备").sum())
    _add_text(document, "本简报用于内部沟通和下一步决策，不替代正式 ESG 报告或专业核算附件。所有结论均应回到来源文件和人工复核记录确认。")
    _add_table(document, ["关注维度", "当前状态"], [
        ["已选核心指标", f"{len(records)} 条"],
        ["已确认独立核算", f"{len(calculation_results)} 项"],
        ["ESG 核心清单已具备", f"{ready_count} / {len(disclosure)} 项"],
        ["企业档案完备性", "请在数据中心查看待补字段"],
    ])

    _add_heading(document, "2 核心指标概览")
    if records.empty:
        _add_text(document, "本次未选择单项指标。可仅展示已确认独立核算结果。")
    else:
        rows = [[clean_text(row.esg_topic), clean_text(row.field_name), clean_text(row.value), clean_text(row.unit)] for row in records.itertuples(index=False)]
        _add_table(document, ["主题", "核心指标", "数值", "单位"], rows)
    if not calculation_results.empty:
        _add_heading(document, "2.1 核算结果摘要", level=2)
        rows = [[
            clean_text(row.calculation_name), clean_text(row.scope),
            f"{float(row.recalculated_emission_tco2e):,.2f} tCO₂e", clean_text(row.calculation_status),
        ] for row in calculation_results.itertuples(index=False)]
        _add_table(document, ["核算项目", "范围", "独立复算", "状态"], rows)

    _add_heading(document, "3 建议管理层确认的事项")
    missing = disclosure.loc[disclosure["数据状态"].eq("待补充")]
    if missing.empty:
        _add_text(document, "当前 MVP 清单中的项目均已有已确认资料；正式发布前仍应确认报告边界、年度、单位和数据口径。")
    else:
        rows = missing[["章节", "披露项", "待补建议"]].values.tolist()
        _add_table(document, ["领域", "待确认/待补项", "建议行动"], rows)

    _add_source_file_section(document, records, 4)
    _add_review_section(document, 5)


def build_custom_report(
    template: str,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
    report_content: dict[str, str] | None = None,
) -> bytes:
    """Create a report only from user-confirmed uploaded data and its page-level evidence."""
    template = normalize_template(template)
    calculation_results = calculation_results.copy() if calculation_results is not None else pd.DataFrame()
    if records.empty and calculation_results.empty:
        raise ValueError("至少选择一条已确认指标或核算结果后才能生成报告。")
    title_text = TEMPLATE_TITLES[template]
    profile = profile or {}
    report_content = report_content or {}
    records = records.copy()
    for column in ("esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "candidate_id", "original_text"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(clean_text)
    records.loc[records["esg_topic"].eq(""), "esg_topic"] = "待分类"
    if template == "环境与碳数据附件":
        records = _environment_records(records)
        if records.empty and calculation_results.empty:
            raise ValueError("环境与碳数据附件需要至少选择一条环境/碳指标或已确认独立核算结果。")

    preflight = build_publication_preflight(records, profile, calculation_results)
    if template == "ESG 正式版候选报告" and not preflight["ready"]:
        blocked = preflight["checklist"].loc[preflight["checklist"]["状态"].eq("阻断"), "检查项"].tolist()
        raise ValueError(f"正式版候选报告尚未通过发布前检查：{'、'.join(blocked)}。请先完成相应资料确认。")

    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    project = get_current_project()
    if template == "ESG 正式版候选报告":
        generated_at = _add_candidate_cover_page(document, project, profile, len(records), len(calculation_results))
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run_style(header.add_run("ESG报告候选稿｜待人工审批"), bold=True, size=8.5, color="6B7280")
    else:
        generated_at = _add_cover_page(
            document, title_text, project, profile, len(records), len(calculation_results)
        )
        _add_draft_header(section)

    if template == "环境与碳数据附件":
        _build_environment_attachment(document, records, calculation_results, profile)
        return _finish_document(document, section)
    if template == "管理层指标简报":
        _build_management_brief(document, records, calculation_results, profile)
        return _finish_document(document, section)
    if template == "ESG 正式版候选报告":
        _build_formal_candidate_report(
            document, records, calculation_results, profile, project, generated_at, report_content
        )
        return _finish_document(document, section, "行业 ESG 与碳目标助手｜ESG报告候选稿｜待人工审批")

    _add_heading(document, "1 报告说明")
    _add_text(document, "本报告仅使用用户在本系统中逐条确认的上传数据，以及企业档案中已确认的非空字段。每项数据均保留原始文件、PDF页码、原文片段和证据编号，以便复核。未被选择或未确认的候选项不会进入本报告。")
    _add_table(document, ["项目", "内容"], [
        ["报告模板", template],
        ["文件状态", "内部工作草稿｜人工复核必需"],
        ["生成时间", generated_at],
        ["系统版本", "本地版 V1.0"],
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

    _add_source_file_section(document, records, 8)

    _add_heading(document, "9 使用限制")
    _add_text(document, "本报告是数据整理与披露草稿，不构成审计、鉴证、合规结论或对外正式 ESG 报告。对外使用前应由业务、ESG或法务负责人核对数据口径、组织边界、单位和更新情况。")

    _add_review_section(document, 10)
    return _finish_document(document, section)


def save_custom_report(
    output_dir: Path,
    template: str,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
    report_content: dict[str, str] | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / custom_report_filename(template)
    output_path.write_bytes(build_custom_report(template, records, profile, calculation_results, report_content))
    return output_path


def _csv_bytes(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def save_release_package(
    output_dir: Path,
    records: pd.DataFrame,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
    report_content: dict[str, str] | None = None,
) -> Path:
    """Create a local ZIP for review; never uploads evidence or report content."""
    profile = profile or {}
    report_content = report_content or {}
    calculations = calculation_results.copy() if calculation_results is not None else pd.DataFrame()
    preflight = build_publication_preflight(records, profile, calculations)
    if not preflight["ready"]:
        raise ValueError("发布审批包尚未通过发布前检查，不能生成。")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / release_package_filename()
    candidate = build_custom_report("ESG 正式版候选报告", records, profile, calculations, report_content)
    management = build_custom_report("管理层指标简报", records, profile, calculations, report_content)
    environment_records = _environment_records(records)
    attachment = None
    if not environment_records.empty or not calculations.empty:
        attachment = build_custom_report("环境与碳数据附件", records, profile, calculations, report_content)

    evidence = selected_data_preview(records)
    with ZipFile(output_path, "w", compression=ZIP_DEFLATED) as package:
        package.writestr("01_ESG正式版候选报告.docx", candidate)
        package.writestr("02_管理层指标简报.docx", management)
        if attachment is not None:
            package.writestr("03_环境与碳数据附件.docx", attachment)
        package.writestr("04_发布前检查.csv", _csv_bytes(preflight["checklist"]))
        package.writestr("05_待补披露项.csv", _csv_bytes(preflight["missing_disclosure"]))
        package.writestr("06_已选指标与证据索引.csv", _csv_bytes(evidence))
        package.writestr("07_审批记录.csv", _csv_bytes(approval_record_frame(report_content)))
        package.writestr(
            "README.txt",
            "本发布审批包仅保存在本机，内容来自当前项目中人工确认的数据。\n"
            "候选报告须经业务、ESG、环境/财务及最终批准人复核后，方可作为对外版本依据。\n".encode("utf-8"),
        )
    return output_path
