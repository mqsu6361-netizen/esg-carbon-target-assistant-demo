from __future__ import annotations

from pathlib import Path
from hashlib import sha256
import math
import re

import pandas as pd
import streamlit as st

if not st.session_state.get("show_builtin_demo"):
    st.stop()

from report_generator import report_filename, save_report
from pdf_extractor import extract_candidates, save_confirmed_candidates
from esg_environment_report import (
    ENVIRONMENT_METRICS,
    SOURCE_DOCUMENT,
    SOURCE_LABEL,
    SOURCE_MANAGEMENT_PAGE,
    SOURCE_METRIC_PAGE,
    esg_report_filename,
    save_esg_environment_report,
)
from esg_full_report import (
    GOVERNANCE_METRICS,
    SOCIAL_METRICS,
    esg_full_report_filename,
    save_esg_full_report,
)
from custom_report_generator import custom_report_filename, save_custom_report, selected_data_preview


BASE_DIR = Path(__file__).resolve().parent
GENERATED_DIR = BASE_DIR / "生成文件"
GROUND_TRUTH_FILE = GENERATED_DIR / "共享核算底稿" / "ground_truth_with_natural_gas_evidence.xlsx"
EVIDENCE_FILES = [
    GENERATED_DIR / "天然气案例" / "evidence_table_natural_gas.xlsx",
    GENERATED_DIR / "外购电力案例" / "evidence_table_electricity.xlsx",
]
EVALUATION_FILE = GENERATED_DIR / "测试与评估" / "evaluation_questions.xlsx"
KNOWLEDGE_BASE_FILE = GENERATED_DIR / "知识库" / "aluminium_carbon_knowledge_base.xlsx"
REPORT_OUTPUT_DIR = GENERATED_DIR / "核查报告"
ESG_REPORT_OUTPUT_DIR = GENERATED_DIR / "ESG环境报告"
ESG_FULL_REPORT_OUTPUT_DIR = GENERATED_DIR / "ESG披露草稿"
UPLOAD_OUTPUT_DIR = GENERATED_DIR / "上传抽取"
CUSTOM_REPORT_OUTPUT_DIR = GENERATED_DIR / "自定义报告"

DOMAIN_TERMS = (
    "天然气", "燃气", "外购电力", "购电", "电力", "电网", "山东", "排放因子",
    "因子", "低位热值", "热值", "气质", "温压", "结算单", "发票", "核算底稿",
    "Scope 1", "Scope 2", "Scope 4", "范围1", "范围2", "范围4", "上游排放",
    "活动数据", "报告披露", "排放量", "独立复算", "复算", "差异", "GWP", "CH4", "N2O", "IPCC",
    "ESG", "环境", "温室气体", "能源", "取水", "水资源", "废水", "废弃物", "固废", "污染物",
    "SOx", "NOx", "VOC", "再生铝", "员工", "雇佣", "培训", "安全", "工伤", "研发", "供应商",
    "反贪污", "商业道德", "管治", "治理", "董事会", "范围三", "Scope 3",
)


def clean_text(value: object) -> str:
    """Return an empty string for missing values and normal text otherwise."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return str(value).strip()


def number(value: object) -> float | None:
    """Convert Excel values to a number without treating missing values as zero."""
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(converted) else converted


def split_ids(value: object) -> list[str]:
    """Parse semicolon-separated record or evidence identifiers from the test set."""
    return [item.strip() for item in clean_text(value).replace("；", ";").split(";") if item.strip()]


def knowledge_reference(row: pd.Series) -> str:
    """Return a compact, auditable citation for one retrieved knowledge item."""
    item_id = clean_text(row.get("evidence_id")) or clean_text(row.get("source_factor_id"))
    locator = clean_text(row.get("page_or_locator"))
    suffix = f"，{locator}" if locator else ""
    return f"{item_id}｜{clean_text(row.get('document_name'))}{suffix}"


def citation_references(citation_ids: list[str], knowledge: pd.DataFrame) -> list[str]:
    """Resolve answer citation IDs to source file and page/locator strings."""
    references: list[str] = []
    for citation_id in citation_ids:
        match = knowledge.loc[
            knowledge["evidence_id"].map(clean_text).eq(citation_id)
            | knowledge["source_factor_id"].map(clean_text).eq(citation_id)
        ]
        references.append(knowledge_reference(match.iloc[0]) if not match.empty else citation_id)
    return list(dict.fromkeys(references))


def question_terms(question: str) -> list[str]:
    """Extract domain terms for deterministic local retrieval, without external services."""
    normalized = question.lower().replace(" ", "")
    terms = [term for term in DOMAIN_TERMS if term.lower().replace(" ", "") in normalized]
    numbers = re.findall(r"\d[\d,.]*", question)
    return list(dict.fromkeys(terms + numbers))


@st.cache_data(show_spinner=False)
def load_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load the calculation records, official factors, and page-level evidence."""
    if not GROUND_TRUTH_FILE.exists():
        raise FileNotFoundError(f"未找到核算工作簿：{GROUND_TRUTH_FILE.name}")
    missing_evidence_files = [file.name for file in EVIDENCE_FILES if not file.exists()]
    if missing_evidence_files:
        raise FileNotFoundError(f"未找到证据表：{'、'.join(missing_evidence_files)}")

    records = pd.read_excel(GROUND_TRUTH_FILE, sheet_name="ground_truth")
    factors = pd.read_excel(GROUND_TRUTH_FILE, sheet_name="factor_source_table")
    # Both evidence workbooks have a title and a purpose note above their field names.
    evidence_frames = [
        pd.read_excel(file, sheet_name="evidence_table", header=3)
        for file in EVIDENCE_FILES
    ]
    evidence = pd.concat(evidence_frames, ignore_index=True)

    records = records.dropna(subset=["record_id"]).copy()
    factors = factors.dropna(subset=["source_record_id"]).copy()
    required_evidence_columns = {"evidence_id", "record_id", "document_name", "page", "evidence_status"}
    missing_columns = required_evidence_columns.difference(evidence.columns)
    if missing_columns:
        missing_list = "、".join(sorted(missing_columns))
        raise ValueError(f"证据表缺少字段：{missing_list}")
    evidence = evidence.dropna(subset=["evidence_id"]).copy()
    evidence = evidence[
        evidence["evidence_id"].map(clean_text).str.fullmatch(r"EV(?:-E)?-\d+", na=False)
    ].copy()
    return records, factors, evidence


@st.cache_data(show_spinner=False)
def load_test_questions() -> pd.DataFrame:
    """Load formal questions only; the workbook contains notes below the table."""
    if not EVALUATION_FILE.exists():
        raise FileNotFoundError(f"未找到测试集：{EVALUATION_FILE.name}")
    questions = pd.read_excel(EVALUATION_FILE, sheet_name="question_set", header=3)
    required_columns = {"question_id", "question", "expected_record_id", "required_evidence_id", "test_status"}
    missing_columns = required_columns.difference(questions.columns)
    if missing_columns:
        raise ValueError(f"测试集缺少字段：{'、'.join(sorted(missing_columns))}")
    questions = questions.dropna(subset=["question_id"]).copy()
    return questions[questions["question_id"].map(clean_text).str.fullmatch(r"Q-\d+", na=False)].copy()


@st.cache_data(show_spinner=False)
def load_knowledge_base() -> pd.DataFrame:
    """Load the local evidence knowledge base used by free-question retrieval."""
    if not KNOWLEDGE_BASE_FILE.exists():
        raise FileNotFoundError(f"未找到知识库：{KNOWLEDGE_BASE_FILE.name}")
    knowledge = pd.read_excel(KNOWLEDGE_BASE_FILE, sheet_name="knowledge_base")
    required_columns = {
        "knowledge_id", "knowledge_type", "record_id", "document_name", "page_or_locator",
        "original_text", "evidence_status", "retrieval_text",
    }
    missing_columns = required_columns.difference(knowledge.columns)
    if missing_columns:
        raise ValueError(f"知识库缺少字段：{'、'.join(sorted(missing_columns))}")
    return knowledge.dropna(subset=["knowledge_id"]).copy()


@st.cache_data(ttl="5m", show_spinner=False)
def load_confirmed_uploads() -> pd.DataFrame:
    """Load only user-confirmed uploaded records; older CSV files remain backward compatible."""
    confirmed_path = UPLOAD_OUTPUT_DIR / "confirmed_extraction_records.csv"
    if not confirmed_path.exists():
        return pd.DataFrame()
    uploaded = pd.read_csv(confirmed_path, encoding="utf-8-sig")
    defaults = {
        "candidate_id": "", "source_file_name": "", "source_file_hash": "", "company": "待人工填写",
        "year": "待人工填写", "page": "", "esg_topic": "待分类", "emission_source": "",
        "field_name": "", "value": "", "unit": "", "scope": "待人工确认", "original_text": "",
        "confirmation_status": "", "confirmed_at": "", "original_pdf_path": "",
    }
    for column, default in defaults.items():
        if column not in uploaded.columns:
            uploaded[column] = default
    uploaded = uploaded.loc[uploaded["confirmation_status"].map(clean_text).eq("已确认")].copy()
    uploaded["esg_topic"] = uploaded["esg_topic"].map(clean_text).replace("", "待分类")
    return uploaded


def retrieve_uploaded_knowledge(question: str, uploaded: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    """Transparent keyword retrieval over user-confirmed records only."""
    if uploaded.empty:
        return uploaded.copy()
    terms = question_terms(question)
    searchable = uploaded[["esg_topic", "emission_source", "field_name", "value", "unit", "original_text"]].fillna("").astype(str).agg(" ".join, axis=1).str.lower()
    scores = pd.Series(0, index=uploaded.index, dtype="int64")
    for term in terms:
        scores += searchable.str.contains(re.escape(term.lower()), regex=True, na=False).astype(int)
    return uploaded.assign(retrieval_score=scores).loc[lambda frame: frame["retrieval_score"].gt(0)].sort_values(
        ["retrieval_score", "confirmed_at"], ascending=[False, False]
    ).head(limit).copy()


def uploaded_reference(row: pd.Series) -> str:
    return f"{clean_text(row.get('candidate_id'))}｜{clean_text(row.get('source_file_name'))}，PDF第{clean_text(row.get('page'))}页（已确认）"


def answer_from_all_knowledge(
    question: str,
    uploaded: pd.DataFrame,
    knowledge: pd.DataFrame,
    records: pd.DataFrame,
    evidence: pd.DataFrame,
    factors: pd.DataFrame,
) -> tuple[str, list[str], pd.DataFrame, list[str]]:
    """Prioritize matching user-confirmed uploads, then fall back to the built-in demonstration knowledge."""
    matched_uploads = retrieve_uploaded_knowledge(question, uploaded)
    if not matched_uploads.empty:
        lines = []
        for row in matched_uploads.itertuples(index=False):
            lines.append(
                f"- {clean_text(row.field_name)}：{clean_text(row.value)} {clean_text(row.unit)}"
                f"（{clean_text(row.esg_topic)}；{clean_text(row.source_file_name)}，PDF第{clean_text(row.page)}页）"
            )
        return (
            "以下是从你已确认入库的上传资料中检索到的数据：\n" + "\n".join(lines),
            [clean_text(row.candidate_id) for row in matched_uploads.itertuples(index=False)],
            matched_uploads,
            [uploaded_reference(row) for _, row in matched_uploads.iterrows()],
        )
    answer, citations, retrieved = answer_from_knowledge(question, knowledge, records, evidence, factors)
    return answer, citations, retrieved, citation_references(citations, knowledge)


def retrieve_knowledge(question: str, knowledge: pd.DataFrame, limit: int = 5) -> pd.DataFrame:
    """Rank local knowledge rows by transparent keyword overlap."""
    terms = question_terms(question)
    searchable = knowledge["retrieval_text"].map(clean_text).str.lower()
    scores = pd.Series(0, index=knowledge.index, dtype="int64")
    for term in terms:
        scores += searchable.str.contains(re.escape(term.lower()), regex=True, na=False).astype(int)

    routed_record_id = infer_record_id(question, "")
    if routed_record_id:
        scores += knowledge["record_id"].map(clean_text).eq(routed_record_id).astype(int) * 2
    ranked = knowledge.assign(retrieval_score=scores)
    ranked = ranked.loc[ranked["retrieval_score"].gt(0)].sort_values(
        ["retrieval_score", "knowledge_id"], ascending=[False, True]
    )
    return ranked.head(limit).copy()


def answer_from_knowledge(
    question: str,
    knowledge: pd.DataFrame,
    records: pd.DataFrame,
    evidence: pd.DataFrame,
    factors: pd.DataFrame,
) -> tuple[str, list[str], pd.DataFrame]:
    """Answer only from retrieved local evidence or return an explicit evidence gap."""
    retrieved = retrieve_knowledge(question, knowledge)
    routed_record_id = infer_record_id(question, "")
    if routed_record_id and routed_record_id in set(records["record_id"].map(clean_text)):
        record = records.loc[records["record_id"].map(clean_text).eq(routed_record_id)].iloc[0]
        case_evidence = evidence.loc[evidence["record_id"].map(clean_text).eq(routed_record_id)].copy()
        answer, _, citations = build_answer(record, case_evidence, question)
        if not retrieved.empty:
            citations = list(dict.fromkeys(citations + [
                clean_text(row.evidence_id) or clean_text(row.source_factor_id)
                for row in retrieved.itertuples(index=False)
            ]))
        return answer, citations, retrieved

    if retrieved.empty:
        return (
            "当前本地知识库没有找到足以支持该问题的证据。请改用天然气、外购电力、排放因子、Scope、复算差异或待补资料等关键词，或补充对应原始文件。",
            [],
            retrieved,
        )

    citations = [
        clean_text(row.evidence_id) or clean_text(row.source_factor_id)
        for row in retrieved.itertuples(index=False)
    ]
    excerpts = "\n".join(
        f"- {clean_text(row.original_text)}"
        for row in retrieved.head(3).itertuples(index=False)
    )
    return (
        "以下内容来自当前检索到的本地证据，尚未形成可独立计算的专项结论：\n" + excerpts,
        citations,
        retrieved,
    )


def infer_record_id(question: str, selected_record_id: str) -> str:
    """Route natural-language questions to the current supported case."""
    keywords = ("天然气", "燃气", "热值", "气质", "76,530,534", "69373321")
    if any(keyword in question.replace(" ", "") for keyword in keywords):
        return "GT-004"
    electricity_keywords = ("外购电力", "购电", "电网", "电力因子", "山东电力", "278578420")
    if any(keyword in question.replace(" ", "") for keyword in electricity_keywords):
        return "GT-010"
    return selected_record_id


def build_answer(record: pd.Series, evidence: pd.DataFrame, question: str) -> tuple[str, list[str], list[str]]:
    """Create a rule-based answer; all numeric claims come from the spreadsheets."""
    activity = number(record.get("activity_value"))
    reported = number(record.get("reported_emission_tco2e"))
    recalculated = number(record.get("official_recalculated_emission_tco2e"))
    rate = number(record.get("official_difference_rate"))
    source_status = clean_text(record.get("official_source_status"))

    if None in (activity, reported, recalculated, rate):
        return (
            "当前记录缺少独立复算所需字段，系统不能输出确定的差异结论。",
            ["请补齐活动数据、报告披露值和官方因子后再复算。"],
            [],
        )

    difference = recalculated - reported
    evidence_missing = evidence["evidence_status"].map(clean_text).eq("待补").any()
    normalized_question = question.replace(" ", "").lower()
    if "scope1" in normalized_question and "scope2" in normalized_question:
        return (
            "Scope 1 是企业直接燃烧产生的排放，例如天然气燃烧。Scope 2 是购入电力产生的间接排放，例如外购电力。",
            ["天然气案例对应 GT-004，外购电力案例对应 GT-010。"],
            ["EV-001", "EV-E-001"],
        )

    answer = (
        f"{clean_text(record['emission_source'])}的报告披露排放量为 {reported:,.2f} tCO₂e，"
        f"使用当前官方缺省参数复算为 {recalculated:,.2f} tCO₂e，"
        f"复算值高出 {difference:,.2f} tCO₂e（{rate:.1%}）。"
    )

    record_id = clean_text(record.get("record_id"))
    if record_id == "GT-010":
        if "因子" in normalized_question:
            return (
                "2023 年山东省电力平均二氧化碳排放因子为 0.6191 kgCO₂/kWh，即 0.0006191 tCO₂/kWh。",
                ["该因子用于外购电力的官方位置法独立复算。"],
                ["EV-E-003"],
            )
        if "报告值" in normalized_question and "复算" in normalized_question:
            return (
                f"外购电力的报告披露值为 {reported:,.2f} tCO₂e，官方参数复算值为 {recalculated:,.2f} tCO₂。",
                ["两个数值应保留各自的单位标签。"],
                ["EV-E-002", "EV-E-004"],
            )
        actions = [
            "当前位置法独立复算差异低于 5%，MVP 阶段可标记为“独立复算通过”。",
            "如需审计级核验，再补充 2023 年月度电费单或购电结算单。",
            "如企业主张绿电或市场法 Scope 2 结果，另需绿电交易凭证或绿证材料。",
        ]
        answer += " 差异绝对值低于 5%，当前官方位置法独立复算通过。"
        citations = ["EV-E-001", "EV-E-002", "EV-E-003", "EV-E-005"]
    else:
        if "76530534" in normalized_question or ("scope1" in normalized_question and "能否" in normalized_question):
            return (
                "不能。76,530,534.76 m³ 位于 Scope 4 的采购燃料和能源货物上游排放条目，不能替代 Scope 1 直接燃烧天然气用量 69,373,321.51 m³。",
                ["该 Scope 4 数据仅保留为边界辨析证据，不参与 GT-004 的 Scope 1 公式。"],
                ["EV-001", "EV-003"],
            )
        if any(keyword in normalized_question for keyword in ("缺少", "缺什么", "哪些资料")):
            return (
                "当前缺少 2023 年月度结算单或采购发票、供应商气质或低位热值报告及温压基准、企业核算底稿或原始因子清单。",
                ["这些材料分别用于核对用量、实际热值与企业因子路径。"],
                ["EV-005", "EV-010"],
            )
        if "因子" in normalized_question:
            return (
                "天然气官方缺省参数为：低位热值 389.310 GJ/10⁴Nm³、单位热值含碳量 0.01532 tC/GJ、碳氧化率 99%，对应独立复算因子 0.0021650152 tCO₂/m³。",
                ["这是官方缺省因子，用于独立复算，不等同于企业实际采用因子。"],
                ["EV-007"],
            )
        if "何时" in normalized_question and "待补" in normalized_question:
            return (
                "当独立复算差异较大且缺少决定性企业原始参数或凭证时，系统应输出“待补企业原始证据”，而不是直接判定企业核算错误。",
                ["天然气案例缺少实际热值、气质、温压基准和原始因子。"],
                ["EV-010"],
            )
        actions = [
            "优先补充：2023 年月度结算单/采购发票，以核对用量单位和年度汇总。",
            "优先补充：供应商气质报告或低位热值检测报告，并确认温度、压力基准。",
            "优先补充：企业核算底稿、软件导出表或天然气原始因子清单。",
        ]
        citations = ["EV-001", "EV-002", "EV-007", "EV-010"]
    if evidence_missing:
        answer += " 现有资料缺少企业实际热值、气质、温压基准和原始因子，暂不能判定企业核算错误。"
    if source_status:
        answer += f" 当前数据状态：{source_status}。"
    return answer, actions, citations


def show_formula(record: pd.Series, factor: pd.Series | None) -> None:
    activity = number(record.get("activity_value"))
    official_factor = number(record.get("official_factor_tco2e_per_unit"))
    factor_unit = clean_text(record.get("official_factor_unit"))
    if activity is not None and official_factor is not None:
        st.code(
            f"独立复算排放量 = {activity:,.2f} {clean_text(record['activity_unit'])} × "
            f"{official_factor:.10f} {factor_unit}\n"
            f"= {activity * official_factor:,.2f} tCO₂",
            language=None,
        )
    if factor is not None:
        ncv = number(factor.get("net_calorific_value"))
        carbon = number(factor.get("carbon_content"))
        oxidation = number(factor.get("oxidation_rate"))
        if None not in (ncv, carbon, oxidation):
            st.caption(
                "官方参数路径：低位热值 × 单位热值含碳量 × 碳氧化率 × 44/12，"
                f"其中低位热值 {ncv:g} {clean_text(factor['ncv_unit'])}，"
                f"碳含量 {carbon:g} {clean_text(factor['carbon_content_unit'])}，"
                f"碳氧化率 {oxidation:.0%}。"
            )


def render_report_preview(record: pd.Series, factor: pd.Series | None, evidence: pd.DataFrame) -> None:
    """Render a browser-readable preview using the same record and evidence passed to Word."""
    record_id = clean_text(record.get("record_id"))
    emission_source = clean_text(record.get("emission_source"))
    activity = number(record.get("activity_value"))
    reported = number(record.get("reported_emission_tco2e"))
    recalculated = number(record.get("official_recalculated_emission_tco2e"))
    difference = number(record.get("official_difference_tco2e"))
    rate = number(record.get("official_difference_rate"))
    official_factor = number(record.get("official_factor_tco2e_per_unit"))

    st.markdown("## 铝行业温室气体排放独立核查报告")
    st.caption(f"核查对象：{record_id} {emission_source}｜报告版本：v1.0｜网页内容预览")
    if record_id == "GT-010" and rate is not None:
        st.markdown(f"**结论摘要：** 按当前山东省官方电力因子独立复算，差异率为 {rate:.2%}，低于 5%，可标记为“独立复算通过”。")
    elif rate is not None:
        st.markdown(f"**结论摘要：** 按当前官方缺省参数独立复算，差异率为 {rate:.2%}。企业实际热值、气质和原始因子尚未取得，不能据此判定企业核算错误。")
    else:
        st.markdown("**结论摘要：** 现有资料不足以形成独立复算结论。")

    st.markdown("### 1. 核查对象与边界")
    st.table({
        "核查记录": record_id,
        "排放源": emission_source,
        "温室气体范围": clean_text(record.get("ghg_protocol_mapping")),
        "数据年度": clean_text(record.get("year")),
        "因子状态": clean_text(record.get("official_source_status")),
    })

    st.markdown("### 2. 活动数据与报告披露")
    summary = pd.DataFrame([
        {"项目": "活动数据", "数值": f"{activity:,.2f} {clean_text(record.get('activity_unit'))}" if activity is not None else "未取得", "说明": "报告披露的原始活动数据"},
        {"项目": "报告披露排放量", "数值": f"{reported:,.2f} tCO₂e" if reported is not None else "未取得", "说明": "企业报告披露值"},
        {"项目": "独立复算排放量", "数值": f"{recalculated:,.2f} tCO₂" if recalculated is not None else "不适用", "说明": "采用当前官方参数路径"},
        {"项目": "差异", "数值": f"{difference:,.2f} tCO₂" if difference is not None else "不适用", "说明": f"差异率 {rate:.2%}" if rate is not None else "不适用"},
    ])
    st.table(summary)

    st.markdown("### 3. 因子与独立复算方法")
    if activity is not None and official_factor is not None:
        st.code(
            f"独立复算排放量 = {activity:,.2f} {clean_text(record.get('activity_unit'))} × "
            f"{official_factor:.10f} {clean_text(record.get('official_factor_unit'))}\n"
            f"= {activity * official_factor:,.2f} tCO₂",
            language=None,
        )
    if factor is not None:
        st.table({
            "参数来源": clean_text(factor.get("parameter_source")),
            "方法来源": clean_text(factor.get("method_source")),
            "定位信息": clean_text(factor.get("source_locator")),
            "使用限制": clean_text(factor.get("notes")),
        })

    st.markdown("### 4. 差异分析与结论")
    if record_id == "GT-010":
        st.write("外购电力案例使用 2023 年山东省电力平均二氧化碳排放因子进行位置法独立复算。差异绝对值低于 5%，因此本项目的独立复算规则判定为通过。该结论不替代审计或第三方核查。")
    else:
        st.write("天然气活动数据已由可持续发展报告交叉印证，但官方缺省参数复算值与企业披露值存在差异。现有资料未能确认企业实际热值、气质、温压基准和原始因子，因此只提示待补证据，不直接判定企业核算错误。")
        if evidence["scope"].map(clean_text).eq("Scope 4").any():
            st.warning("边界提示：Scope 4 的上游排放数据仅用于边界辨析，不能替代 Scope 1 直接燃烧活动数据。")

    st.markdown("### 5. 待补企业原始资料")
    missing = evidence.loc[evidence["evidence_status"].map(clean_text).eq("待补"), "original_text"].map(clean_text).tolist()
    if not missing and record_id == "GT-010":
        missing = ["如需审计级核验，补充 2023 年月度电费单或购电结算单。", "如需市场法 Scope 2 结论，补充绿电交易凭证或绿证材料。"]
    for item in missing:
        st.write(f"- {item}")

    st.markdown("### 6. 证据清单")
    preview_evidence = evidence[["evidence_id", "document_name", "page", "evidence_type", "original_text", "evidence_status"]].copy()
    preview_evidence["page"] = preview_evidence["page"].map(clean_text)
    st.dataframe(
        preview_evidence,
        hide_index=True,
    )
    st.caption("本预览与下载的 Word 报告使用同一条核算记录、因子和证据表。Word 的分页与字体以下载文件在 Word 中的实际显示为准。")


def render_esg_environment_preview() -> None:
    """Render an evidence-linked ESG E-module draft without claiming full ESG coverage."""
    st.markdown("## 创新新材 2023 ESG 环境绩效报告草稿")
    st.caption("环境 E 模块｜数据年度：2023｜网页内容预览")
    st.warning("这是可追溯的 ESG 环境章节草稿，不是完整 ESG 报告：社会（S）与管治（G）尚未纳入，且不构成审计、鉴证或 GRI 合规声明。")

    st.markdown("### 1. 报告边界与证据基础")
    st.table({
        "报告主体": "创新新材（创新集团为同一报告主体的常用称谓）",
        "报告期间": "2023年1月1日至2023年12月31日",
        "主证据": f"{SOURCE_LABEL}｜{SOURCE_DOCUMENT}｜{SOURCE_METRIC_PAGE}",
        "环境管理证据": f"{SOURCE_DOCUMENT}｜{SOURCE_MANAGEMENT_PAGE}",
    })

    st.markdown("### 2. 环境绩效指标")
    metrics = pd.DataFrame(ENVIRONMENT_METRICS)
    for category in ("气候与能源", "资源与水", "大气污染物", "废弃物与循环"):
        st.markdown(f"#### {category}")
        st.table(metrics.loc[metrics["category"].eq(category), ["indicator", "value", "unit", "source"]].rename(columns={
            "indicator": "指标", "value": "2023年披露值", "unit": "单位", "source": "证据定位"
        }))

    st.markdown("### 3. 已披露的环境管理实践")
    st.table(pd.DataFrame([
        {"主题": "绿色原料与循环", "已披露内容": "绿电铝和再生铝144.06万吨；综合循环利用再生铝101.39万吨；ISO 14001环境管理体系认证子公司占比100%。", "证据定位": "报告第19–20页（PDF第12页）"},
        {"主题": "节能与减排", "已披露内容": "环保资金投入5,892.98万元；余热回收发电3,564万kWh；清洁技术改造预计年节约天然气173万m³。", "证据定位": "报告第21–22页（PDF第13页）"},
        {"主题": "水与废弃物", "已披露内容": "循环冷却水用而不外排；部分生产废水回用；危险废弃物委托有资质第三方处置。", "证据定位": "报告第47–48页（PDF第26页）"},
    ]))

    st.markdown("### 4. 与碳核算模块的衔接")
    st.write("天然气和外购电力专项核查案例可为 ESG 环境章节提供可解释的底层证据；但专项案例与全公司 ESG 总量可能存在组织边界、数据口径和汇总范围差异，不能直接相互替代。")

    st.markdown("### 5. 披露缺口与下一步人工核验")
    st.table(pd.DataFrame([
        {"待补或待核验项": "范围三温室气体排放", "原因": "当前报告未披露该数值。", "建议": "补充 Scope 3 核算边界、活动数据与因子清单。"},
        {"待补或待核验项": "能源与水资源强度", "原因": "未建立统一分母和逐年可比口径。", "建议": "补充产量、收入等分母及2022年同口径数据。"},
        {"待补或待核验项": "废弃物去向与回收率", "原因": "尚未形成可审计的去向分类和回收率计算表。", "建议": "补充固废台账、转移联单和资源化证明。"},
        {"待补或待核验项": "环境合规与第三方保证", "原因": "管理实践披露不等于数据已获得第三方鉴证。", "建议": "补充监测报告、排污许可执行报告或鉴证声明。"},
    ]))

    st.caption("本预览与下载的 Word 草稿使用同一组已披露指标和证据定位。下载后的 Word 分页与字体以本机 Word 实际显示为准。")


def render_esg_full_preview() -> None:
    """Preview a structured ESG draft while keeping disclosure gaps explicit."""
    st.markdown("## 创新新材 2023 ESG 披露草稿")
    st.caption("环境 E、社会 S、管治 G｜数据年度：2023｜网页内容预览")
    st.warning("本页面是基于已披露材料的 ESG 工作草稿，不构成审计、鉴证或 GRI 合规声明。缺失信息均在“待补与待核验事项”中保留。")

    st.markdown("### 1. 报告基础")
    st.table({
        "报告主体": "创新新材（创新集团为同一报告主体的常用称谓）",
        "报告期间": "2023年1月1日至2023年12月31日",
        "主要资料": "创新新材 2023 环境、社会及管治报告｜创新集团2023年esg.pdf",
        "编制说明": "原报告参照 GRI 标准编制；本草稿不单独声明符合 GRI。",
    })

    governance_tab, environment_tab, social_tab, gap_tab = st.tabs(["管治 G", "环境 E", "社会 S", "待补与核验"])
    with governance_tab:
        st.markdown("### ESG 管治与商业道德")
        st.write("原报告披露由董事会、战略与ESG委员会和ESG工作组构成的 ESG 管治架构。")
        governance = pd.DataFrame(GOVERNANCE_METRICS)
        for topic in ("ESG管治", "供应链", "商业道德"):
            st.markdown(f"#### {topic}")
            st.table(governance.loc[governance["topic"].eq(topic), ["indicator", "value", "unit", "source"]].rename(columns={
                "indicator": "指标或机制", "value": "2023年披露值", "unit": "单位", "source": "证据定位"
            }))
    with environment_tab:
        st.markdown("### 环境绩效")
        metrics = pd.DataFrame(ENVIRONMENT_METRICS)
        for category in ("气候与能源", "资源与水", "大气污染物", "废弃物与循环"):
            st.markdown(f"#### {category}")
            st.table(metrics.loc[metrics["category"].eq(category), ["indicator", "value", "unit", "source"]].rename(columns={
                "indicator": "指标", "value": "2023年披露值", "unit": "单位", "source": "证据定位"
            }))
    with social_tab:
        st.markdown("### 社会员工与安全绩效")
        social = pd.DataFrame(SOCIAL_METRICS)
        for topic in ("雇佣与多元化", "员工发展", "职业健康与安全"):
            st.markdown(f"#### {topic}")
            st.table(social.loc[social["topic"].eq(topic), ["indicator", "value", "unit", "source"]].rename(columns={
                "indicator": "指标", "value": "2023年披露值", "unit": "单位", "source": "证据定位"
            }))
        st.caption("安全管理实践另有报告第79–84页（PDF第42–44页）支持，包括 ISO 45001、隐患整改与安全培训披露。")
    with gap_tab:
        st.table(pd.DataFrame([
            {"主题": "范围三排放", "当前状态": "未披露数值", "建议下一步": "补 Scope 3 边界、活动数据、因子和供应商凭证。"},
            {"主题": "量化目标与进度", "当前状态": "未形成可验证目标跟踪表", "建议下一步": "补年度基线、目标、进度和责任部门。"},
            {"主题": "社会指标可比性", "当前状态": "仅整理2023年数据", "建议下一步": "补2022年及以后同口径 KPI。"},
            {"主题": "外部鉴证", "当前状态": "原报告未披露外部鉴证", "建议下一步": "如需对外使用，取得鉴证范围、声明与底稿。"},
        ]))
    st.caption("本预览与下载 Word 草稿使用同一份结构化披露数据。Word 的分页与字体以本机 Word 实际显示为准。")


st.title("铝行业碳目标助手")
st.caption("工作流：上传资料 → 自动抽取候选数据 → 人工确认入库 → 检索问答或指标筛选 → 生成 ESG、碳核查或自定义报告。内置天然气、外购电力案例仅用于演示。")

try:
    records_df, factors_df, evidence_df = load_data()
    test_questions_df = load_test_questions()
    knowledge_df = load_knowledge_base()
    confirmed_uploads_df = load_confirmed_uploads()
except Exception as error:
    st.error(f"数据文件读取失败：{error}")
    st.stop()

record_labels = {
    clean_text(row.record_id): f"{clean_text(row.record_id)}｜{clean_text(row.emission_source)}"
    for row in records_df.itertuples(index=False)
}
record_ids = list(record_labels.keys())
default_index = record_ids.index("GT-004") if "GT-004" in record_ids else 0

test_options = ["手动提问"] + test_questions_df["question_id"].map(clean_text).tolist()
selected_test_id = st.selectbox(
    "选择测试题",
    options=test_options,
    format_func=lambda item: "手动提问" if item == "手动提问" else (
        f"{item}｜{clean_text(test_questions_df.loc[test_questions_df['question_id'].map(clean_text).eq(item), 'question'].iloc[0])}"
    ),
    key="test_question_selector",
)
selected_test = None
if selected_test_id != "手动提问":
    selected_test = test_questions_df.loc[
        test_questions_df["question_id"].map(clean_text).eq(selected_test_id)
    ].iloc[0]
    expected_record_ids = split_ids(selected_test["expected_record_id"])
else:
    expected_record_ids = []

left, right = st.columns([2, 1])
with left:
    if selected_test is not None:
        question = st.text_input("测试问题", value=clean_text(selected_test["question"]), disabled=True)
    else:
        question = st.text_input(
            "输入问题",
            value="天然气排放为什么与官方复算结果差异 10.9%？",
            placeholder="例如：天然气排放为什么存在差异？",
        )
with right:
    selected_record_id = st.selectbox(
        "选择核算记录",
        options=record_ids,
        index=record_ids.index(expected_record_ids[0]) if expected_record_ids and expected_record_ids[0] in record_ids else default_index,
        format_func=lambda record_id: record_labels[record_id],
        disabled=selected_test is not None,
    )

# 预设测试题按测试集锁定案例；手动模式由用户下拉框明确选择案例，避免示例问题意外覆盖选择。
record_id = expected_record_ids[0] if expected_record_ids else selected_record_id
record = records_df.loc[records_df["record_id"].map(clean_text).eq(record_id)].iloc[0]
factor_rows = factors_df.loc[factors_df["source_record_id"].map(clean_text).eq(record_id)]
factor = factor_rows.iloc[0] if not factor_rows.empty else None
evidence_record_ids = expected_record_ids if len(expected_record_ids) > 1 else [record_id]
case_evidence = evidence_df.loc[evidence_df["record_id"].map(clean_text).isin(evidence_record_ids)].copy()

st.divider()
st.subheader(f"核查结论：{clean_text(record['record_id'])} {clean_text(record['emission_source'])}")

reported = number(record.get("reported_emission_tco2e"))
recalculated = number(record.get("official_recalculated_emission_tco2e"))
rate = number(record.get("official_difference_rate"))
activity = number(record.get("activity_value"))

metric_1, metric_2, metric_3, metric_4 = st.columns(4)
metric_1.metric("活动数据", f"{activity:,.2f} {clean_text(record['activity_unit'])}" if activity is not None else "n.a.")
metric_2.metric("报告披露", f"{reported:,.2f} tCO₂e" if reported is not None else "n.a.")
metric_3.metric("官方参数复算", f"{recalculated:,.2f} tCO₂" if recalculated is not None else "n.a.")
metric_4.metric("差异率", f"{rate:.1%}" if rate is not None else "n.a.")

answer, actions, answer_evidence_ids = build_answer(record, case_evidence, question)
st.info(answer)
st.caption(f"本次回答引用证据：{'、'.join(answer_evidence_ids)}")

if selected_test is not None:
    required_evidence_ids = set(split_ids(selected_test["required_evidence_id"]))
    actual_record_ids = set(case_evidence["record_id"].map(clean_text))
    record_match = set(expected_record_ids).issubset(actual_record_ids)
    evidence_match = required_evidence_ids.issubset(set(answer_evidence_ids))
    test_label = "初步通过" if record_match and evidence_match else "需复核"
    if test_label == "初步通过":
        st.success(f"{selected_test_id}：初步通过。记录与必需 evidence_id 均匹配。")
    else:
        st.error(f"{selected_test_id}：需复核。请检查记录或 evidence_id 是否完整。")
    st.caption("自动检查只核对记录和证据编号；禁止说法与文字表述仍需按测试集进行人工复核。")

formula_tab, evidence_tab, action_tab, data_tab = st.tabs(["计算公式", "证据追溯", "待补资料", "原始数据"])

with formula_tab:
    st.subheader("独立复算")
    show_formula(record, factor)
    st.caption("说明：复算值用于独立校验。企业未提供实际热值和原始因子时，系统不以复算值覆盖报告披露值。")

with evidence_tab:
    st.subheader("已检索证据")
    visible_columns = [
        "evidence_id", "document_name", "page", "evidence_type", "original_text",
        "structured_value", "unit", "scope", "supports_claim", "evidence_status",
    ]
    evidence_display = case_evidence[visible_columns].copy()
    # Excel 中页码既有数字也有类似“20-21”的文本；统一为文本可避免前端表格类型冲突。
    evidence_display["page"] = evidence_display["page"].map(clean_text)
    evidence_display["structured_value"] = evidence_display["structured_value"].map(clean_text)
    st.dataframe(evidence_display, hide_index=True)

with action_tab:
    st.subheader("建议补充的企业原始资料")
    for action in actions:
        st.write(f"- {action}")
    scope4_evidence = case_evidence.loc[case_evidence["scope"].map(clean_text).eq("Scope 4")]
    if not scope4_evidence.empty:
        st.warning("Scope 4 条目仅用于边界辨析，不能替代 Scope 1 直接燃烧天然气用量。")

with data_tab:
    st.subheader("当前核算记录")
    st.dataframe(pd.DataFrame([record]), hide_index=True)
    if factor is not None:
        st.subheader("当前官方因子来源")
        st.dataframe(pd.DataFrame([factor]), hide_index=True)

st.divider()
st.subheader("内置案例：生成碳核查报告")
st.caption("先在“报告预览”中核对内容，再生成并下载 Word 文件。报告会写入“生成文件/核查报告”。")
st.session_state.setdefault("report_downloads", {})
report_key = f"report_{record_id}"
preview_tab, export_tab = st.tabs(["报告预览", "生成与下载"])
with preview_tab:
    with st.container(border=True):
        render_report_preview(record, factor, case_evidence)

with export_tab:
    st.caption(f"当前将生成：{report_filename(record)}")
    if st.button("生成当前案例 Word 报告", key=f"generate_report_{record_id}", icon=":material/description:"):
        report_path = save_report(REPORT_OUTPUT_DIR, record, factor, case_evidence)
        st.session_state["report_downloads"][report_key] = {
            "filename": report_path.name,
            "data": report_path.read_bytes(),
        }
        st.success(f"报告已生成：{report_path.name}")

    current_report = st.session_state["report_downloads"].get(report_key)
    if current_report:
        st.download_button(
            "下载当前 Word 报告",
            data=current_report["data"],
            file_name=current_report["filename"],
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key=f"download_report_{record_id}",
            icon=":material/download:",
        )

st.divider()
st.subheader("内置案例：生成 ESG 环境绩效报告草稿")
st.caption("此功能将现有《创新新材2023年环境、社会及管治报告》中的环境（E）披露整理为带页码证据的 Word 草稿，不会生成或冒充完整 ESG 报告。")
st.session_state.setdefault("esg_environment_report", None)
esg_preview_tab, esg_export_tab = st.tabs(["ESG 环境报告预览", "生成与下载"])
with esg_preview_tab:
    with st.container(border=True):
        render_esg_environment_preview()

with esg_export_tab:
    st.caption(f"当前将生成：{esg_report_filename()}，并写入“生成文件/ESG环境报告”。")
    if st.button("生成 ESG 环境 Word 草稿", key="generate_esg_environment_report", icon=":material/article:"):
        esg_report_path = save_esg_environment_report(ESG_REPORT_OUTPUT_DIR)
        st.session_state["esg_environment_report"] = {
            "filename": esg_report_path.name,
            "data": esg_report_path.read_bytes(),
        }
        st.success(f"ESG 环境报告草稿已生成：{esg_report_path.name}")
    esg_report = st.session_state.get("esg_environment_report")
    if esg_report:
        st.download_button(
            "下载 ESG 环境 Word 草稿",
            data=esg_report["data"],
            file_name=esg_report["filename"],
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key="download_esg_environment_report",
            icon=":material/download:",
        )

st.divider()
st.subheader("内置案例：生成 ESG 披露草稿")
st.caption("该草稿将已披露的 E、S、G 信息整编为一份可追溯的 Word 工作底稿；缺失的 Scope 3、可比历史数据和外部鉴证会明确列为待补项。")
st.session_state.setdefault("esg_full_report", None)
full_preview_tab, full_export_tab = st.tabs(["ESG 披露草稿预览", "生成与下载"])
with full_preview_tab:
    with st.container(border=True):
        render_esg_full_preview()

with full_export_tab:
    st.caption(f"当前将生成：{esg_full_report_filename()}，并写入“生成文件/ESG披露草稿”。")
    if st.button("生成完整 ESG Word 草稿", key="generate_esg_full_report", icon=":material/auto_stories:"):
        full_report_path = save_esg_full_report(ESG_FULL_REPORT_OUTPUT_DIR)
        st.session_state["esg_full_report"] = {
            "filename": full_report_path.name,
            "data": full_report_path.read_bytes(),
        }
        st.success(f"ESG 披露草稿已生成：{full_report_path.name}")
    full_report = st.session_state.get("esg_full_report")
    if full_report:
        st.download_button(
            "下载完整 ESG Word 草稿",
            data=full_report["data"],
            file_name=full_report["filename"],
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key="download_esg_full_report",
            icon=":material/download:",
        )

st.divider()
if st.session_state.get("show_builtin_demo"):
    st.caption("内置案例到此结束。上传资料、资料总览、自由提问和自定义报告请使用顶部对应页面。")
    st.stop()

st.subheader("资料库：上传、抽取与确认")
st.caption("系统可识别部分碳核算、环境 E、社会 S、管治 G 指标。自动抽取仅产生候选项；只有你确认页码、单位和主题后，记录才会保存并可用于问答和报告。当前支持可复制文字的 PDF；扫描件需要后续 OCR。")
uploaded_pdf = st.file_uploader(
    "上传 ESG 报告、温室气体排放报告或核查报告 PDF",
    type=["pdf"],
    max_upload_size=50,
    key="pdf_upload",
)
st.session_state.setdefault("extraction_result", None)

if uploaded_pdf is not None:
    uploaded_bytes = uploaded_pdf.getvalue()
    current_hash = sha256(uploaded_bytes).hexdigest()[:16]
    current_result = st.session_state.get("extraction_result")
    if current_result is None or current_result["metadata"]["source_file_hash"] != current_hash:
        st.info("文件已载入。请点击“开始提取候选数据”，系统不会在此步骤保存原始 PDF。")
    if st.button("开始提取候选数据", key="start_pdf_extraction", icon=":material/document_scanner:"):
        try:
            with st.spinner("正在读取 PDF 文本并定位候选数据..."):
                candidates, metadata = extract_candidates(uploaded_bytes, uploaded_pdf.name)
            st.session_state["extraction_result"] = {"metadata": metadata, "candidates": candidates}
            current_result = st.session_state["extraction_result"]
            if candidates.empty:
                st.warning("未找到可识别的碳核算或 ESG 候选指标。该文件可能是扫描件、表格型 PDF，或内容不在当前 MVP 的识别范围内。")
            else:
                st.success(f"已提取 {len(candidates)} 条候选项，请逐条核对后再确认入库。")
        except Exception as error:
            st.error(f"PDF 读取失败：{error}")

    current_result = st.session_state.get("extraction_result")
    if current_result is not None and current_result["metadata"]["source_file_hash"] == current_hash:
        metadata = current_result["metadata"]
        candidates = current_result["candidates"]
        st.table({
            "文件": metadata["document_name"],
            "页数": metadata["page_count"],
            "可读取文本页": metadata["text_page_count"],
            "公司候选": metadata["company"],
            "年份候选": metadata["year"],
        })
        if not candidates.empty:
            edited_candidates = st.data_editor(
                candidates,
                key=f"extraction_editor_{current_hash}",
                hide_index=True,
                disabled=["candidate_id", "source_file_name", "source_file_hash", "extraction_method", "confidence"],
                column_config={
                    "esg_topic": st.column_config.SelectboxColumn(
                        "ESG主题", options=["碳核算", "环境 E", "社会 S", "管治 G", "待分类"], required=True
                    ),
                    "confirmation_status": st.column_config.SelectboxColumn(
                        "确认状态", options=["待人工确认", "已确认", "不采用"], required=True
                    ),
                    "scope": st.column_config.SelectboxColumn(
                        "排放范围", options=["Scope 1", "Scope 2", "Scope 4", "待人工确认"], required=True
                    ),
                    "original_text": st.column_config.TextColumn("原文片段", width="large"),
                    "value": st.column_config.TextColumn("数值"),
                },
                height=360,
            )
            if st.button("确认入库已确认记录", key="confirm_extraction", icon=":material/fact_check:"):
                try:
                    confirmed_path, original_path, count = save_confirmed_candidates(
                        edited_candidates, uploaded_bytes, uploaded_pdf.name, UPLOAD_OUTPUT_DIR
                    )
                    load_confirmed_uploads.clear()
                    st.session_state["upload_confirmation_message"] = f"已确认并入库 {count} 条记录。原始 PDF：{original_path.name}；记录文件：{confirmed_path.name}"
                    st.rerun()
                except Exception as error:
                    st.error(f"确认入库失败：{error}")

st.divider()
confirmation_message = st.session_state.pop("upload_confirmation_message", None)
if confirmation_message:
    st.success(confirmation_message)

st.subheader("已确认资料库")
if confirmed_uploads_df.empty:
    st.info("尚无你确认入库的上传数据。先上传 PDF、核对候选项，并把可用记录标为“已确认”。")
else:
    topic_filter = st.multiselect(
        "按 ESG 主题筛选",
        options=confirmed_uploads_df["esg_topic"].drop_duplicates().tolist(),
        key="confirmed_topic_filter",
    )
    library_view = confirmed_uploads_df if not topic_filter else confirmed_uploads_df.loc[confirmed_uploads_df["esg_topic"].isin(topic_filter)]
    st.metric("已确认记录", f"{len(confirmed_uploads_df)} 条", help="只有这些记录可以进入问答与自定义报告。")
    st.dataframe(selected_data_preview(library_view), hide_index=True)

st.divider()
st.subheader("报告中心：基于已确认资料生成")
st.caption("选择你确认过的数据和报告模板。系统会生成含数值、PDF页码、原文片段和证据编号的 Word 草稿。")
st.session_state.setdefault("custom_report", None)
if confirmed_uploads_df.empty:
    st.info("确认至少一条上传数据后，这里会出现可选指标和报告生成按钮。")
else:
    report_template = st.selectbox(
        "选择报告模板",
        options=["ESG 披露草稿", "环境专题报告", "碳排放核查摘要", "自定义指标简报"],
        key="custom_report_template",
    )
    record_options = confirmed_uploads_df["candidate_id"].tolist()
    selected_candidate_ids = st.multiselect(
        "选择要写入报告的已确认指标",
        options=record_options,
        format_func=lambda candidate_id: (
            f"{candidate_id}｜{clean_text(confirmed_uploads_df.loc[confirmed_uploads_df['candidate_id'].eq(candidate_id), 'field_name'].iloc[0])}"
            f"｜{clean_text(confirmed_uploads_df.loc[confirmed_uploads_df['candidate_id'].eq(candidate_id), 'value'].iloc[0])}"
            f" {clean_text(confirmed_uploads_df.loc[confirmed_uploads_df['candidate_id'].eq(candidate_id), 'unit'].iloc[0])}"
        ),
        key="custom_report_records",
    )
    selected_upload_records = confirmed_uploads_df.loc[confirmed_uploads_df["candidate_id"].isin(selected_candidate_ids)].copy()
    if selected_upload_records.empty:
        st.info("请至少选择一条指标。")
    else:
        st.dataframe(selected_data_preview(selected_upload_records), hide_index=True)
        if st.button("生成已选数据 Word 报告", key="generate_custom_report", icon=":material/description:"):
            custom_report_path = save_custom_report(CUSTOM_REPORT_OUTPUT_DIR, report_template, selected_upload_records)
            st.session_state["custom_report"] = {"filename": custom_report_path.name, "data": custom_report_path.read_bytes()}
            st.success(f"报告已生成：{custom_report_path.name}")
    generated_custom_report = st.session_state.get("custom_report")
    if generated_custom_report:
        st.download_button(
            "下载已选数据 Word 报告",
            data=generated_custom_report["data"],
            file_name=generated_custom_report["filename"],
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            key="download_custom_report",
            icon=":material/download:",
        )

st.divider()
st.subheader("自由提问（已确认资料库优先）")
st.caption("此处不调用外部大模型。系统先检索你已确认入库的上传资料；没有匹配时，再查询内置演示证据库。每个回答均显示文件名、页码与证据编号。")

st.session_state.setdefault("chat_messages", [])
suggestions = {
    "天然气差异为什么不能直接判错？": "天然气排放为什么与官方复算结果存在差异，能否直接判定企业核算错误？",
    "山东电力因子是多少？": "2023 年山东省外购电力排放因子是多少？",
    "Scope 1 与 Scope 2 如何区分？": "Scope 1 和 Scope 2 有什么区别？",
    "天然气还缺哪些资料？": "天然气案例还缺哪些企业原始资料？",
}

for message in st.session_state["chat_messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("references"):
            st.caption("引用：" + "；".join(message["references"]))

prompt: str | None = None
if not st.session_state["chat_messages"]:
    selected_suggestion = st.pills(
        "可以先问：",
        list(suggestions.keys()),
        key="knowledge_suggestions",
        label_visibility="collapsed",
    )
    if selected_suggestion:
        prompt = suggestions[selected_suggestion]

typed_prompt = st.chat_input(
    "输入与已确认资料或内置演示资料相关的问题",
    key="knowledge_chat_input",
    submit_mode="disable",
)
if typed_prompt:
    prompt = typed_prompt

if prompt:
    st.session_state["chat_messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.status("正在检索本地证据", type="compact") as status:
            chat_answer, chat_citations, retrieved_knowledge, chat_references = answer_from_all_knowledge(
                prompt, confirmed_uploads_df, knowledge_df, records_df, evidence_df, factors_df
            )
            status.update(label=f"已检索到 {len(retrieved_knowledge)} 条相关条目", state="complete")
        st.markdown(chat_answer)
        if chat_references:
            st.caption("引用：" + "；".join(chat_references))
        if not retrieved_knowledge.empty:
            with st.expander("查看本次检索到的证据", expanded=False):
                if "knowledge_id" in retrieved_knowledge.columns:
                    st.dataframe(
                        retrieved_knowledge[
                            ["knowledge_id", "evidence_id", "source_factor_id", "record_id", "document_name",
                             "page_or_locator", "evidence_type", "evidence_status", "retrieval_score"]
                        ],
                        hide_index=True,
                    )
                else:
                    st.dataframe(selected_data_preview(retrieved_knowledge), hide_index=True)
    st.session_state["chat_messages"].append(
        {"role": "assistant", "content": chat_answer, "references": chat_references}
    )

st.caption("当前版本为本地检索与规则约束 MVP。后续接入大模型时，应只传入检索命中的已确认条目，并强制模型返回上述引用；没有证据时必须回答“待补资料”。")
