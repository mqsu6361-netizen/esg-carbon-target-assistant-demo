"""Publication readiness checks for the local ESG report workflow.

The checks intentionally distinguish a traceable internal draft from a
candidate report that may enter an organisation's review and approval flow.
They never infer missing facts or claim compliance with an external standard.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from esg_disclosure import build_disclosure_status
from user_workspace import clean_text


_PROFILE_REQUIREMENTS = (
    ("company_name", "报告主体", "请在企业档案确认企业全称。"),
    ("report_year", "报告年度", "请在企业档案确认本次报告年度。"),
    ("reporting_period", "报告期间", "请补充起止日期，例如“2025年1月1日—2025年12月31日”。"),
    ("reporting_boundary", "披露边界", "请说明纳入报告的实体、子公司或生产基地。"),
    ("reporting_standard", "编制依据", "请确认采用的披露依据或内部编制口径。"),
    ("esg_governance_structure", "ESG治理架构", "请说明决策、监督和执行层级。"),
    ("stakeholder_engagement", "利益相关方沟通", "请说明对象、沟通方式或反馈机制。"),
    ("materiality_process", "重要性议题识别", "请说明重要性议题的识别方法、参与方或结论。"),
)


def _as_text(value: object) -> str:
    return clean_text(value)


def _looks_numeric(value: object) -> bool:
    """Treat ordinary reported numbers as requiring an explicit unit."""
    text = _as_text(value).replace(",", "")
    return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text))


def _record_knowledge(records: pd.DataFrame, profile: dict[str, str], calculations: pd.DataFrame) -> pd.DataFrame:
    """Shape report selections into the minimum structure used by disclosures."""
    rows: list[dict[str, str]] = []
    for row in records.itertuples(index=False):
        rows.append({
            "knowledge_id": _as_text(getattr(row, "candidate_id", "")),
            "topic": f"{_as_text(getattr(row, 'esg_topic', ''))} {_as_text(getattr(row, 'emission_source', ''))}",
            "field_name": _as_text(getattr(row, "field_name", "")),
            "value": _as_text(getattr(row, "value", "")),
            "original_text": _as_text(getattr(row, "original_text", "")),
            "source_file_name": _as_text(getattr(row, "source_file_name", "")),
        })
    for field_key, value in profile.items():
        if _as_text(value):
            rows.append({
                "knowledge_id": f"PROFILE-{field_key}",
                "topic": "企业档案",
                "field_name": _as_text(field_key),
                "value": _as_text(value),
                "original_text": _as_text(value),
                "source_file_name": "企业档案已确认字段",
            })
    for row in calculations.itertuples(index=False):
        rows.append({
            "knowledge_id": _as_text(getattr(row, "calculation_id", "")),
            "topic": _as_text(getattr(row, "scope", "")),
            "field_name": "独立复算排放量",
            "value": _as_text(getattr(row, "recalculated_emission_tco2e", "")),
            "original_text": _as_text(getattr(row, "formula", "")),
            "source_file_name": _as_text(getattr(row, "factor_source", "")),
        })
    return pd.DataFrame(rows)


def build_publication_preflight(
    records: pd.DataFrame | None,
    profile: dict[str, str] | None = None,
    calculation_results: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Return a conservative, explainable readiness assessment.

    A passed check means the local system has the minimum confirmed material
    needed to create a *candidate* report. It is deliberately not a legal,
    accounting, assurance, or regulatory-compliance conclusion.
    """
    profile = profile or {}
    records = records.copy() if records is not None else pd.DataFrame()
    calculations = calculation_results.copy() if calculation_results is not None else pd.DataFrame()
    for column in ("candidate_id", "field_name", "value", "unit", "source_file_name", "page", "esg_topic", "emission_source", "original_text"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(_as_text)

    rows: list[dict[str, str]] = []

    def add(category: str, item: str, status: str, reason: str, action: str) -> None:
        rows.append({"类别": category, "检查项": item, "状态": status, "说明": reason, "建议动作": action})

    for key, label, action in _PROFILE_REQUIREMENTS:
        value = _as_text(profile.get(key, ""))
        if value:
            add("报告基础", label, "通过", "已在企业档案中确认。", "—")
        else:
            add("报告基础", label, "阻断", "尚无已确认内容。", action)

    if records.empty and calculations.empty:
        add("数据基础", "已确认数据", "阻断", "尚未选择任何已确认指标或独立核算结果。", "先在资料入库或核算分析中确认数据，再回到报告生成。")
    else:
        add("数据基础", "已确认数据", "通过", f"已选择 {len(records)} 条指标和 {len(calculations)} 项独立核算结果。", "—")

    missing_source = records.loc[records["source_file_name"].eq("")]
    missing_locator = records.loc[records["page"].eq("")]
    missing_unit = records.loc[records["unit"].eq("") & records["value"].map(_looks_numeric)]
    for label, subset, action in (
        ("指标来源文件", missing_source, "为每条进入报告的指标补充来源文件后再确认。"),
        ("指标文件定位", missing_locator, "补充页码、工作表或其他可复核定位。"),
        ("指标单位", missing_unit, "为数值指标确认计量单位；文字性披露可将数值留空。"),
    ):
        if subset.empty:
            add("数据可追溯", label, "通过", "当前已选指标未发现缺失项。", "—")
        else:
            add("数据可追溯", label, "阻断", f"有 {len(subset)} 条已选指标缺少该信息。", action)

    disclosure = build_disclosure_status(_record_knowledge(records, profile, calculations))
    domain_map = {"环境绩效": "环境（E）", "社会绩效": "社会（S）", "管治与供应链": "治理（G）"}
    for chapter, label in domain_map.items():
        scoped = disclosure.loc[disclosure["chapter"].eq(chapter)]
        ready_count = int(scoped["status"].eq("已具备").sum())
        if ready_count:
            add("ESG覆盖", label, "通过", f"关键清单已具备 {ready_count} 项。", "—")
        else:
            add("ESG覆盖", label, "阻断", "当前选择中没有可写入该维度的已确认披露信息。", f"补充至少一项{label}已确认指标或制度/实践证据。")

    warnings = disclosure.loc[disclosure["status"].eq("待补充")]
    if warnings.empty:
        add("披露完整度", "MVP披露清单", "通过", "当前行业清单均匹配到已确认资料。", "仍需由业务、ESG或法务负责人复核口径。")
    else:
        add("披露完整度", "MVP披露清单", "提示", f"仍有 {len(warnings)} 项待补充；不会自动补写到报告正文。", "在数据中心查看待补建议，决定补充或说明不适用。")

    checklist = pd.DataFrame(rows, columns=["类别", "检查项", "状态", "说明", "建议动作"])
    blocking = checklist.loc[checklist["状态"].eq("阻断")]
    passed = checklist.loc[checklist["状态"].eq("通过")]
    return {
        "ready": blocking.empty,
        "blocking_count": len(blocking),
        "passed_count": len(passed),
        "checklist": checklist,
        "disclosure": disclosure,
        "missing_disclosure": warnings,
    }
