"""Build and search the local, confirmed-only knowledge index.

The index is deliberately small and tabular for this MVP.  Every row retains
its file and locator, so answers can cite evidence instead of sounding like an
untraceable chatbot response.
"""

from __future__ import annotations

import re

import pandas as pd

from calculation_engine import load_confirmed_calculations
from user_workspace import clean_text, load_confirmed_records
# Use the same stable storage module as the Streamlit enterprise-profile page.
# Importing the root module directly creates a second cached function instance
# when the page is embedded, leaving the report workflow with stale values.
from profile_repository import load_profile_records


KNOWLEDGE_COLUMNS = [
    "knowledge_id", "knowledge_type", "topic", "field_name", "value", "unit",
    "source_file_name", "file_locator", "original_text", "confirmation_status",
    "confirmed_at", "retrieval_text",
]

QUERY_ALIASES = {
    "温室气体": ("温室气体", "碳排放", "ghg", "co2"),
    "范围一": ("范围一", "范围1", "scope1", "scope 1", "直接排放"),
    "范围二": ("范围二", "范围2", "scope2", "scope 2", "间接排放"),
    "独立复算": ("独立复算", "复算结果", "核算结果", "差异率"),
    "外购电力": ("外购电力", "购入电力", "购电", "用电", "电力"),
    "天然气": ("天然气", "燃气"),
    "企业全称": ("企业全称", "公司名称", "公司名字", "企业名称"),
    "主营业务": ("主营业务", "核心业务", "主要业务"),
    "所属行业": ("所属行业", "行业"),
    "ESG治理架构": ("esg治理", "治理架构", "esg管理"),
    "利益相关方沟通机制": ("利益相关方", "沟通机制"),
    "实质性议题识别": ("实质性议题", "重要性议题"),
    "员工总人数": ("员工人数", "员工总数", "雇员"),
    "培训覆盖率": ("培训覆盖率", "培训"),
    "供应商总数": ("供应商",),
    "废弃物": ("废弃物", "固废", "危废", "危险废物"),
    "取水量": ("取水", "用水", "水资源"),
}


def _empty_index() -> pd.DataFrame:
    return pd.DataFrame(columns=KNOWLEDGE_COLUMNS)


def _load_confirmed_profile_records() -> pd.DataFrame:
    """Use the current project's enterprise-profile records only."""
    profile = load_profile_records().copy()
    required = {"section", "field_key", "field_name", "value", "source_file_name", "page", "original_text", "confirmation_status", "updated_at"}
    for column in required:
        if column not in profile.columns:
            profile[column] = ""
    return profile


def load_confirmed_profile_values_for_index() -> dict[str, str]:
    """Expose confirmed profile values without importing a Streamlit page module."""
    profile = _load_confirmed_profile_records()
    if profile.empty:
        return {}
    confirmed = profile.loc[
        profile["confirmation_status"].map(clean_text).eq("已确认")
        & profile["value"].map(clean_text).ne("")
    ]
    return {
        clean_text(row.field_key): clean_text(row.value)
        for row in confirmed.itertuples(index=False)
    }


def _searchable_text(row: dict[str, object]) -> str:
    values = [
        row.get("knowledge_type", ""), row.get("topic", ""), row.get("field_name", ""),
        row.get("value", ""), row.get("unit", ""), row.get("original_text", ""),
    ]
    return " ".join(clean_text(value).lower() for value in values)


def load_confirmed_knowledge() -> pd.DataFrame:
    """Return only user-confirmed metrics and enterprise-profile fields."""
    rows: list[dict[str, str]] = []

    metrics = load_confirmed_records()
    for row in metrics.itertuples(index=False):
        item = {
            "knowledge_id": f"METRIC-{clean_text(row.candidate_id)}",
            "knowledge_type": "已确认指标",
            "topic": f"{clean_text(row.esg_topic)} / {clean_text(row.emission_source)}",
            "field_name": clean_text(row.field_name),
            "value": clean_text(row.value),
            "unit": clean_text(row.unit),
            "source_file_name": clean_text(row.source_file_name),
            "file_locator": clean_text(row.page),
            "original_text": clean_text(row.original_text),
            "confirmation_status": "已确认",
            "confirmed_at": clean_text(getattr(row, "confirmed_at", "")),
        }
        item["retrieval_text"] = _searchable_text(item)
        rows.append(item)

    profile = _load_confirmed_profile_records()
    if not profile.empty:
        profile = profile.loc[
            profile["confirmation_status"].map(clean_text).eq("已确认")
            & profile["value"].map(clean_text).ne("")
        ]
        for row in profile.itertuples(index=False):
            item = {
                "knowledge_id": f"PROFILE-{clean_text(row.field_key)}",
                "knowledge_type": "已确认企业档案",
                "topic": clean_text(row.section),
                "field_name": clean_text(row.field_name),
                "value": clean_text(row.value),
                "unit": "",
                "source_file_name": clean_text(row.source_file_name),
                "file_locator": clean_text(row.page),
                "original_text": clean_text(row.original_text),
                "confirmation_status": "已确认",
                "confirmed_at": clean_text(getattr(row, "updated_at", "")),
            }
            item["retrieval_text"] = _searchable_text(item)
            rows.append(item)

    calculations = load_confirmed_calculations()
    for row in calculations.itertuples(index=False):
        item = {
            "knowledge_id": clean_text(row.calculation_id),
            "knowledge_type": "已确认核算结果",
            "topic": f"{clean_text(row.scope)} / {clean_text(row.emission_source)}",
            "field_name": "独立复算排放量",
            "value": clean_text(row.recalculated_emission_tco2e),
            "unit": "tCO₂e",
            "source_file_name": clean_text(row.factor_source),
            "file_locator": clean_text(row.factor_locator),
            "original_text": (
                f"{clean_text(row.formula)}；企业披露值：{clean_text(row.reported_emission_tco2e)} tCO₂e；"
                f"差异率：{clean_text(row.difference_rate)}；结论：{clean_text(row.conclusion)}"
            ),
            "confirmation_status": "已确认",
            "confirmed_at": clean_text(row.created_at),
        }
        item["retrieval_text"] = _searchable_text(item)
        rows.append(item)

    if not rows:
        return _empty_index()
    return pd.DataFrame(rows, columns=KNOWLEDGE_COLUMNS)


def _query_terms(question: str) -> list[str]:
    normalized = re.sub(r"\s+", "", question.lower())
    terms: list[str] = []
    for standard_name, aliases in QUERY_ALIASES.items():
        if any(alias.replace(" ", "") in normalized for alias in aliases):
            terms.extend((standard_name, *aliases))
    terms.extend(re.findall(r"\d[\d,.]*", question))
    # Preserve a direct Chinese field fragment when the user copied it from a table.
    terms.extend(re.findall(r"[\u4e00-\u9fffA-Za-z]{2,}", question))
    return list(dict.fromkeys(term.lower() for term in terms if term.strip()))


def search_confirmed_knowledge(question: str, knowledge: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    """Rank confirmed facts through transparent keyword/alias overlap."""
    if knowledge.empty or not clean_text(question):
        return knowledge.copy()
    result = knowledge.copy()
    searchable = result["retrieval_text"].map(clean_text).str.lower()
    field_names = result["field_name"].map(clean_text).str.lower().str.replace(" ", "", regex=False)
    compact_question = re.sub(r"[，。？！、：:；;\s]", "", question.lower())
    score = pd.Series(0, index=result.index, dtype="int64")
    for term in _query_terms(question):
        compact_term = term.replace(" ", "")
        score += searchable.str.contains(re.escape(term), regex=True, na=False).astype(int)
        score += field_names.map(lambda field: int(bool(compact_term and compact_term in field))) * 3
    result["retrieval_score"] = score
    return result.loc[result["retrieval_score"].gt(0)].sort_values(
        ["retrieval_score", "confirmed_at"], ascending=[False, False]
    ).head(limit).copy()


def evidence_label(row: pd.Series) -> str:
    locator = clean_text(row.get("file_locator")) or "未标注定位"
    filename = clean_text(row.get("source_file_name")) or "人工确认字段"
    return f"{clean_text(row.get('knowledge_id'))}｜{filename}｜{locator}（已确认）"


def answer_from_confirmed_knowledge(question: str, knowledge: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    """Return a concise answer backed exclusively by confirmed index rows."""
    matched = search_confirmed_knowledge(question, knowledge)
    if matched.empty:
        return (
            "在当前已确认资料库中没有检索到足以支持该问题的证据。"
            "请换用已上传字段的关键词，或先上传并确认对应资料；系统不会用未确认候选项补全答案。",
            matched,
        )

    metric_rows = matched.loc[matched["knowledge_type"].eq("已确认指标")]
    profile_rows = matched.loc[matched["knowledge_type"].eq("已确认企业档案")]
    calculation_rows = matched.loc[matched["knowledge_type"].eq("已确认核算结果")]
    lines: list[str] = []
    for row in metric_rows.itertuples(index=False):
        unit = f" {clean_text(row.unit)}" if clean_text(row.unit) else ""
        lines.append(f"- {clean_text(row.field_name)}：{clean_text(row.value)}{unit}（{clean_text(row.topic)}）")
    for row in profile_rows.itertuples(index=False):
        lines.append(f"- {clean_text(row.field_name)}：{clean_text(row.value)}（企业档案）")
    for row in calculation_rows.itertuples(index=False):
        lines.append(f"- {clean_text(row.topic)} {clean_text(row.field_name)}：{clean_text(row.value)} {clean_text(row.unit)}（独立核算结果）")
    return "根据已确认资料检索到：\n" + "\n".join(lines), matched


def knowledge_preview(knowledge: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "knowledge_id", "knowledge_type", "topic", "field_name", "value", "unit",
        "source_file_name", "file_locator", "confirmation_status", "confirmed_at",
    ]
    return knowledge.reindex(columns=columns).rename(columns={
        "knowledge_id": "证据编号", "knowledge_type": "资料类型", "topic": "主题/信息组",
        "field_name": "字段", "value": "内容或数值", "unit": "单位", "source_file_name": "文件",
        "file_locator": "文件定位", "confirmation_status": "确认状态", "confirmed_at": "确认时间",
    })
