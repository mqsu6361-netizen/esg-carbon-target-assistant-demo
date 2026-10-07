"""Explainable, local semantic extraction for the MVP.

This module deliberately does not call a cloud model.  It expands the strict
regular-expression extractors with documented aliases and nearby values, while
retaining the original text and location for every suggestion.  Suggestions are
never final facts: the Streamlit pages still require a human confirmation.
"""

from __future__ import annotations

import re
from hashlib import sha256
from typing import Any

import pandas as pd

from document_reader import read_document_text
from pdf_extractor import CANDIDATE_COLUMNS, infer_company, infer_scope, infer_year


PROFILE_CANDIDATE_COLUMNS = [
    "candidate_id", "section", "field_key", "field_name", "value", "source_file_name",
    "source_file_hash", "page", "original_text", "extraction_method", "confidence", "confirmation_status",
]


# Each item is intentionally visible in code: it is the explanation of how a
# business phrase is mapped to a normalized project field.
METRIC_SPECS = [
    ("碳核算", "外购电力", "活动数据", "Scope 2", ("外购电力", "购入电力", "年度购电量", "电力采购量", "采购电量", "电力消耗量")),
    ("碳核算", "天然气", "活动数据", "Scope 1", ("天然气用量", "天然气消耗", "燃气消耗", "天然气", "燃气用量")),
    ("环境 E", "温室气体", "温室气体排放总量", "待人工确认", ("温室气体排放总量", "温室气体总排放", "碳排放总量", "GHG排放总量")),
    ("环境 E", "温室气体", "范围一温室气体排放", "Scope 1", ("范围一温室气体排放", "范围1温室气体排放", "Scope 1 排放", "直接温室气体排放")),
    ("环境 E", "温室气体", "范围二温室气体排放", "Scope 2", ("范围二温室气体排放", "范围2温室气体排放", "Scope 2 排放", "间接温室气体排放")),
    ("环境 E", "能源", "能源消耗总量", "待人工确认", ("能源消耗总量", "综合能源消耗", "能耗总量", "能源消费总量")),
    ("环境 E", "水资源", "总取水量", "待人工确认", ("总取水量", "取水量", "用水量")),
    ("环境 E", "废水", "工业废水达标排放总量", "待人工确认", ("工业废水达标排放总量", "废水达标排放量", "废水排放量")),
    ("环境 E", "大气污染物", "SOx排放量", "待人工确认", ("SOx排放量", "硫氧化物排放量")),
    ("环境 E", "大气污染物", "NOx排放量", "待人工确认", ("NOx排放量", "氮氧化物排放量")),
    ("环境 E", "大气污染物", "颗粒物排放量", "待人工确认", ("颗粒物排放量", "烟尘排放量")),
    ("环境 E", "废弃物", "有害废弃物产生总量", "待人工确认", ("有害废弃物产生总量", "危险废物产生量", "危废产生量")),
    ("环境 E", "废弃物", "一般工业固废产生总量", "待人工确认", ("一般工业固体废弃物产生总量", "一般工业固废产生量", "一般固废产生量")),
    ("社会 S", "雇佣", "员工总人数", "待人工确认", ("员工总人数", "员工人数", "在册员工")),
    ("社会 S", "培训", "培训覆盖率", "待人工确认", ("培训覆盖率", "员工培训覆盖率")),
    ("社会 S", "培训", "员工培训总时长", "待人工确认", ("员工培训总时长", "培训总时长")),
    ("社会 S", "职业健康与安全", "因工损失工作时间", "待人工确认", ("因工损失工作时间", "损失工作日")),
    ("社会 S", "职业健康与安全", "工伤死亡人数", "待人工确认", ("工伤死亡人数", "因工死亡人数")),
    ("社会 S", "研发", "研发投入总额", "待人工确认", ("研发投入总额", "研发经费", "研发投入")),
    ("管治 G", "供应链", "供应商总数", "待人工确认", ("供应商总数", "供应商数量")),
]

PROFILE_FIELDS = {
    "company_name": ("报告元数据", "企业全称", ("企业全称", "公司名称", "报告主体")),
    "company_short_name": ("报告元数据", "企业简称", ("企业简称", "公司简称", "简称")),
    "report_title": ("报告元数据", "报告名称", ("报告名称", "报告标题")),
    "report_year": ("报告元数据", "报告年度", ("报告年度", "报告年份")),
    "reporting_period": ("报告元数据", "报告期间", ("报告期间", "报告期", "披露期间")),
    "reporting_boundary": ("报告元数据", "披露边界", ("披露边界", "报告边界", "组织边界", "组织范围")),
    "reporting_standard": ("报告元数据", "编制依据", ("编制依据", "报告标准", "披露标准")),
    "industry": ("企业基本信息", "所属行业", ("所属行业", "行业分类", "行业")),
    "main_business": ("企业基本信息", "主营业务", ("主营业务", "核心业务", "主要业务")),
    "major_products": ("企业基本信息", "主要产品", ("主要产品", "产品与服务", "核心产品")),
    "headquarters": ("企业基本信息", "总部或主要经营地", ("总部", "主要经营地", "注册地址")),
    "operations_boundary": ("企业基本信息", "主要经营/生产范围", ("生产基地", "经营范围", "主要经营范围")),
    "esg_governance_structure": ("ESG治理", "ESG治理架构", ("ESG治理架构", "ESG管理架构", "可持续发展治理架构")),
    "board_responsibility": ("ESG治理", "董事会/委员会职责", ("董事会职责", "委员会职责", "董事会责任")),
    "esg_executive_department": ("ESG治理", "ESG执行部门或机制", ("ESG工作组", "ESG执行部门", "可持续发展工作组")),
    "stakeholder_engagement": ("ESG治理", "利益相关方沟通机制", ("利益相关方沟通", "利益相关方参与", "沟通机制")),
    "materiality_process": ("ESG治理", "实质性议题识别", ("实质性议题识别", "实质性分析", "重要性议题")),
}

NUMBER_WITH_UNIT = re.compile(
    r"(?<![\d.])([0-9][0-9,]*(?:\.\d+)?)\s*(tCO₂e|tCO2e|吨二氧化碳当量|万?吨|tce|kWh|MWh|GJ|kJ|Nm³|Nm3|m³|m3|立方米|千瓦时|万元|亿元|元|%|％|人|名|家|个|小时|h|天|日|宗|件)?",
    flags=re.IGNORECASE,
)


def _clean(value: object) -> str:
    return "" if value is None else str(value).strip()


def _excerpt(text: str, start: int, end: int, radius: int = 140) -> str:
    return re.sub(r"\s+", " ", text[max(0, start - radius): min(len(text), end + radius)]).strip()


def _normal_unit(unit: str) -> str:
    normalized = unit.strip().lower().replace(" ", "")
    return {
        "m3": "m³", "nm3": "Nm³", "kwh": "kWh", "千瓦时": "kWh", "％": "%",
        "tco2e": "tCO₂e", "吨二氧化碳当量": "tCO₂e",
    }.get(normalized, unit.strip())


def _nearby_number(text: str, match_start: int, match_end: int) -> tuple[str, str, str] | None:
    """Return nearest non-year number, unit and confidence around a matched alias."""
    window_start = max(0, match_start - 30)
    window_end = min(len(text), match_end + 100)
    window = text[window_start:window_end]
    candidates: list[tuple[int, str, str]] = []
    for number_match in NUMBER_WITH_UNIT.finditer(window):
        value = number_match.group(1).replace(",", "")
        # Dates/years are poor ESG metric candidates unless an explicit unit accompanies them.
        if re.fullmatch(r"20\d{2}", value) and not number_match.group(2):
            continue
        distance = min(abs(window_start + number_match.start() - match_start), abs(window_start + number_match.end() - match_end))
        candidates.append((distance, value, _normal_unit(number_match.group(2) or "")))
    if not candidates:
        return None
    _, value, unit = min(candidates, key=lambda item: item[0])
    if not unit:
        # Spreadsheet/CSV readers preserve labels such as
        # “数值：1200 | 单位：kWh”; the unit is not adjacent to the number.
        labeled_unit = re.search(r"(?:单位|unit)\s*[:：]\s*([^|｜\n]+)", window, flags=re.IGNORECASE)
        if labeled_unit:
            unit = _normal_unit(labeled_unit.group(1).strip())
    return value, unit, "高" if unit else "中"


def extract_semantic_candidates(file_bytes: bytes, document_name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Create traceable metric suggestions from aliases and nearby numerical context."""
    locations, reader_metadata = read_document_text(file_bytes, document_name)
    all_text = "\n".join(text for _, text in locations)
    source_hash = sha256(file_bytes).hexdigest()[:16]
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str, str, str, str]] = set()

    for location, text in locations:
        for esg_topic, emission_source, field_name, default_scope, aliases in METRIC_SPECS:
            for alias in aliases:
                for match in re.finditer(re.escape(alias), text, flags=re.IGNORECASE):
                    nearby = _nearby_number(text, match.start(), match.end())
                    if nearby is None:
                        continue
                    value, unit, confidence = nearby
                    key = (emission_source, field_name, str(location), value, unit)
                    if key in seen:
                        continue
                    seen.add(key)
                    excerpt = _excerpt(text, match.start(), match.end())
                    rows.append({
                        "candidate_id": "",
                        "source_file_name": document_name,
                        "source_file_hash": source_hash,
                        "company": infer_company(all_text),
                        "year": infer_year(all_text),
                        "page": str(location),
                        "esg_topic": esg_topic,
                        "emission_source": emission_source,
                        "field_name": field_name,
                        "value": value,
                        "unit": unit,
                        "scope": default_scope if default_scope != "待人工确认" else infer_scope(excerpt, emission_source),
                        "original_text": excerpt,
                        "extraction_method": f"智能语义映射：命中“{alias}”→{field_name}",
                        "confidence": confidence,
                        "confirmation_status": "待人工确认",
                    })
    for index, row in enumerate(rows, start=1):
        row["candidate_id"] = f"AI-{source_hash[:6]}-{index:03d}"
    return pd.DataFrame(rows, columns=CANDIDATE_COLUMNS), {
        "document_name": document_name,
        "source_file_hash": source_hash,
        "page_count": reader_metadata["page_count"],
        "text_page_count": reader_metadata["text_page_count"],
        "document_type": reader_metadata["document_type"],
        "company": infer_company(all_text),
        "year": infer_year(all_text),
    }


def merge_metric_candidates(rule_candidates: pd.DataFrame, semantic_candidates: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Keep rule results first and only remove exactly duplicated suggestions."""
    combined = pd.concat([rule_candidates, semantic_candidates], ignore_index=True)
    if combined.empty:
        return pd.DataFrame(columns=CANDIDATE_COLUMNS), 0
    keys = ["emission_source", "field_name", "page", "value", "unit"]
    duplicate = combined.duplicated(subset=keys, keep="first")
    added_count = int((~duplicate & combined["candidate_id"].astype(str).str.startswith("AI-")).sum())
    return combined.loc[~duplicate].reindex(columns=CANDIDATE_COLUMNS).reset_index(drop=True), added_count


def _profile_value_from_line(text: str, alias: str, field_key: str) -> str:
    key_value = re.search(rf"field_key\s*[:：]\s*{re.escape(field_key)}[^\n]*?value\s*[:：]\s*([^|｜\n]+)", text, flags=re.IGNORECASE)
    if key_value:
        return key_value.group(1).strip()
    labeled = re.search(rf"{re.escape(alias)}\s*(?:[:：为]|是)\s*([^|｜。；\n]{{2,160}})", text, flags=re.IGNORECASE)
    if labeled:
        return labeled.group(1).strip(" ：:;；。")
    return ""


def extract_semantic_profile_candidates(file_bytes: bytes, document_name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Create auditable enterprise-profile suggestions from labels and table keys."""
    locations, reader_metadata = read_document_text(file_bytes, document_name)
    source_hash = sha256(file_bytes).hexdigest()[:16]
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for location, text in locations:
        for field_key, (section, field_name, aliases) in PROFILE_FIELDS.items():
            # Spreadsheet templates expose field_key directly, which is more reliable than an alias.
            aliases_to_try = (field_key, *aliases)
            for alias in aliases_to_try:
                for match in re.finditer(re.escape(alias), text, flags=re.IGNORECASE):
                    value = _profile_value_from_line(text, alias, field_key)
                    if not value:
                        continue
                    key = (field_key, str(location), value)
                    if key in seen:
                        continue
                    seen.add(key)
                    rows.append({
                        "candidate_id": "",
                        "section": section,
                        "field_key": field_key,
                        "field_name": field_name,
                        "value": value,
                        "source_file_name": document_name,
                        "source_file_hash": source_hash,
                        "page": str(location),
                        "original_text": _excerpt(text, match.start(), match.end()),
                        "extraction_method": f"智能语义映射：命中“{alias}”→{field_name}",
                        "confidence": "高" if alias == field_key else "中",
                        "confirmation_status": "待人工确认",
                    })
                    break
                if any(row["field_key"] == field_key and row["page"] == str(location) for row in rows):
                    break
    for index, row in enumerate(rows, start=1):
        row["candidate_id"] = f"AI-PROFILE-{source_hash[:6]}-{index:03d}"
    return pd.DataFrame(rows, columns=PROFILE_CANDIDATE_COLUMNS), {
        "document_name": document_name,
        "source_file_hash": source_hash,
        "page_count": reader_metadata["page_count"],
        "text_page_count": reader_metadata["text_page_count"],
        "document_type": reader_metadata["document_type"],
    }


def merge_profile_candidates(rule_candidates: pd.DataFrame, semantic_candidates: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    combined = pd.concat([rule_candidates, semantic_candidates], ignore_index=True)
    if combined.empty:
        return pd.DataFrame(columns=PROFILE_CANDIDATE_COLUMNS), 0
    keys = ["field_key", "page", "value"]
    duplicate = combined.duplicated(subset=keys, keep="first")
    added_count = int((~duplicate & combined["candidate_id"].astype(str).str.startswith("AI-PROFILE-")).sum())
    return combined.loc[~duplicate].reindex(columns=PROFILE_CANDIDATE_COLUMNS).reset_index(drop=True), added_count
