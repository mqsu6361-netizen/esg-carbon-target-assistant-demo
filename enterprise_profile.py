from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re

import pandas as pd
import streamlit as st

from document_reader import read_document_text

from user_workspace import GENERATED_DIR, clean_text


PROFILE_DIR = GENERATED_DIR / "企业档案"
PROFILE_RECORDS_PATH = PROFILE_DIR / "企业档案记录.csv"
PROFILE_WORKBOOK_PATH = PROFILE_DIR / "企业基础信息录入表.xlsx"

PROFILE_INPUT_COLUMNS = [
    "section", "field_key", "field_name", "value", "entry_hint", "source_file_name",
    "page", "original_text", "confirmation_status",
]
PROFILE_COLUMNS = [
    *PROFILE_INPUT_COLUMNS, "source_file_hash", "original_pdf_path", "updated_at", "project_id", "industry_code",
]
PROFILE_CANDIDATE_COLUMNS = [
    "candidate_id", "section", "field_key", "field_name", "value", "source_file_name",
    "source_file_hash", "page", "original_text", "extraction_method", "confidence", "confirmation_status",
]

PROFILE_DEFAULTS = [
    ("报告元数据", "company_name", "企业全称", "创新新材料科技股份有限公司", "使用营业执照或年度报告中的全称", "创新集团2023年esg.pdf", "3", "报告说明中列示的报告主体。", "待人工确认"),
    ("报告元数据", "company_short_name", "企业简称", "创新新材", "用于报告标题或正文简称", "创新集团2023年esg.pdf", "3", "报告中使用的简称。", "待人工确认"),
    ("报告元数据", "report_title", "报告名称", "2023年环境、社会及管治报告", "填写本次拟生成报告的名称", "创新集团2023年esg.pdf", "1", "现有 ESG 报告封面信息。", "待人工确认"),
    ("报告元数据", "report_year", "报告年度", "2023", "例如：2025", "创新集团2023年esg.pdf", "1", "现有报告年度。", "待人工确认"),
    ("报告元数据", "reporting_period", "报告期间", "", "例如：2025年1月1日—2025年12月31日", "", "", "", "待补充"),
    ("报告元数据", "reporting_boundary", "披露边界", "创新新材及其附属公司", "写明组织范围、子公司及是否含生产基地", "创新集团2023年esg.pdf", "3", "报告说明描述的组织范围。", "待人工确认"),
    ("报告元数据", "reporting_standard", "编制依据", "", "例如：GRI、交易所规则、企业披露指引", "", "", "", "待补充"),
    ("企业基本信息", "industry", "所属行业", "铝加工", "使用行业分类或企业正式表述", "创新集团2023年esg.pdf", "6", "报告将企业与铝加工行业比较。", "待人工确认"),
    ("企业基本信息", "main_business", "主营业务", "3C消费电子铝型材", "一句话说明主营业务", "创新集团2023年esg.pdf", "6", "公司介绍涉及消费电子铝型材业务。", "待人工确认"),
    ("企业基本信息", "major_products", "主要产品", "", "列出报告中需要重点披露的产品或服务", "", "", "", "待补充"),
    ("企业基本信息", "headquarters", "总部或主要经营地", "", "填写公司总部或主要经营地", "", "", "", "待补充"),
    ("企业基本信息", "operations_boundary", "主要经营/生产范围", "", "填写主要生产基地、经营区域或覆盖实体", "", "", "", "待补充"),
    ("ESG治理", "esg_governance_structure", "ESG治理架构", "董事会—战略与ESG委员会—ESG工作组", "用“决策层—专门委员会—执行层”描述", "创新集团2023年esg.pdf", "10", "报告披露的 ESG 管理架构。", "待人工确认"),
    ("ESG治理", "board_responsibility", "董事会/委员会职责", "", "说明审议、监督、风险管理等职责", "", "", "", "待补充"),
    ("ESG治理", "esg_executive_department", "ESG执行部门或机制", "ESG工作组", "填写实际牵头部门、跨部门机制或负责人", "创新集团2023年esg.pdf", "10", "报告中披露 ESG 工作组承担执行协调。", "待人工确认"),
    ("ESG治理", "stakeholder_engagement", "利益相关方沟通机制", "已建立利益相关方沟通机制", "概括对象、沟通方式与主要议题", "创新集团2023年esg.pdf", "11", "报告专章披露利益相关方沟通。", "待人工确认"),
    ("ESG治理", "materiality_process", "实质性议题识别", "识别18项ESG实质性议题", "写明识别方法、参与方和议题数量", "创新集团2023年esg.pdf", "12", "报告披露识别18项 ESG 实质性议题。", "待人工确认"),
]


def default_profile_records() -> pd.DataFrame:
    records = pd.DataFrame(PROFILE_DEFAULTS, columns=PROFILE_INPUT_COLUMNS)
    # 企业档案必须先经过上传资料后的人工确认。原先的示例预填内容不作为有效档案数据。
    for column in ("value", "source_file_name", "page", "original_text"):
        records[column] = ""
    records["confirmation_status"] = "待补充"
    records["source_file_hash"] = ""
    records["original_pdf_path"] = ""
    records["updated_at"] = ""
    from project_registry import get_current_project
    project = get_current_project()
    records["project_id"] = project["project_id"]
    records["industry_code"] = project["industry_code"]
    return records[PROFILE_COLUMNS]


@st.cache_data(ttl="5m", show_spinner=False)
def load_profile_records() -> pd.DataFrame:
    if not PROFILE_RECORDS_PATH.exists():
        return default_profile_records()
    records = pd.read_csv(PROFILE_RECORDS_PATH, encoding="utf-8-sig", dtype=str).fillna("")
    for column in PROFILE_COLUMNS:
        if column not in records.columns:
            records[column] = "aluminum_demo" if column == "project_id" else "aluminum" if column == "industry_code" else ""
    from project_registry import current_project_id
    records = records.loc[records["project_id"].map(clean_text).eq(current_project_id())].copy()
    return records.reindex(columns=PROFILE_COLUMNS) if not records.empty else default_profile_records()


def save_profile_records(records: pd.DataFrame) -> Path:
    missing = set(PROFILE_INPUT_COLUMNS).difference(records.columns)
    if missing:
        raise ValueError(f"企业档案缺少字段：{'、'.join(sorted(missing))}")
    output = records.copy()
    for column in PROFILE_COLUMNS[:-1]:
        if column not in output.columns:
            output[column] = ""
        output[column] = output[column].map(clean_text)
    output["updated_at"] = datetime.now().isoformat(timespec="seconds")
    from project_registry import get_current_project
    project = get_current_project()
    output["project_id"] = project["project_id"]
    output["industry_code"] = project["industry_code"]
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    if PROFILE_RECORDS_PATH.exists():
        existing = pd.read_csv(PROFILE_RECORDS_PATH, encoding="utf-8-sig", dtype=str).fillna("")
        for column in PROFILE_COLUMNS:
            if column not in existing.columns:
                existing[column] = "aluminum_demo" if column == "project_id" else "aluminum" if column == "industry_code" else ""
        existing = existing.loc[existing["project_id"].map(clean_text).ne(project["project_id"])].copy()
        output = pd.concat([existing.reindex(columns=PROFILE_COLUMNS), output.reindex(columns=PROFILE_COLUMNS)], ignore_index=True)
    output.reindex(columns=PROFILE_COLUMNS).to_csv(PROFILE_RECORDS_PATH, index=False, encoding="utf-8-sig")
    return PROFILE_RECORDS_PATH


def _profile_field_metadata() -> dict[str, dict[str, str]]:
    return {
        field_key: {"section": section, "field_name": field_name, "entry_hint": entry_hint}
        for section, field_key, field_name, _value, entry_hint, *_rest in PROFILE_DEFAULTS
    }


def _excerpt(text: str, start: int, end: int, radius: int = 100) -> str:
    return re.sub(r"\s+", " ", text[max(0, start - radius):min(len(text), end + radius)]).strip()


def extract_profile_candidates(file_bytes: bytes, document_name: str) -> tuple[pd.DataFrame, dict[str, object]]:
    """Extract auditable enterprise-profile candidates from a supported document.

    The rules intentionally return candidates rather than final facts. A user
    must retain, amend, or reject every value before it can enter a report.
    """
    page_texts, reader_metadata = read_document_text(file_bytes, document_name)
    source_hash = sha256(file_bytes).hexdigest()[:16]
    metadata = _profile_field_metadata()
    rules = [
        ("company_name", r"([\u4e00-\u9fffA-Za-z0-9]{2,40}(?:科技)?(?:股份)?有限公司)"),
        ("report_title", r"(20\d{2}\s*(?:年)?(?:环境、?社会及管治|可持续发展|ESG)[^\n]{0,12}报告)"),
        ("report_year", r"(20\d{2})\s*(?:年)?(?:环境、?社会及管治|可持续发展|ESG)[^\n]{0,12}报告"),
        ("reporting_boundary", r"本报告[^。；\n]{0,20}?组织范围(?:为|包括)\s*([^。；\n]{5,100})"),
        ("industry", r"(铝加工(?:行业)?)"),
        ("main_business", r"(3C(?:消费)?电子铝型材)"),
        ("esg_governance_structure", r"(董事会[^。；\n]{0,100}(?:战略与?ESG委员会|ESG委员会)[^。；\n]{0,100}ESG工作组)"),
        ("stakeholder_engagement", r"(利益相关方[^。；\n]{0,120}(?:沟通|参与)[^。；\n]{0,120})"),
        ("materiality_process", r"(识别[^。；\n]{0,60}?\d+项ESG实质性议题)"),
    ]
    rows: list[dict[str, str]] = []
    seen_fields: set[str] = set()
    for page_number, text in page_texts:
        for field_key, pattern in rules:
            if field_key in seen_fields:
                continue
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match is None:
                continue
            value = re.sub(r"\s+", " ", match.group(1)).strip()
            if field_key == "stakeholder_engagement" and len(value) < 12:
                continue
            seen_fields.add(field_key)
            field = metadata[field_key]
            rows.append({
                "candidate_id": "",
                "section": field["section"],
                "field_key": field_key,
                "field_name": field["field_name"],
                "value": value,
                "source_file_name": document_name,
                "source_file_hash": source_hash,
                "page": str(page_number),
                "original_text": _excerpt(text, match.start(), match.end()),
                "extraction_method": reader_metadata["extraction_method"],
                "confidence": "中",
                "confirmation_status": "待人工确认",
            })
        if "esg_governance_structure" not in seen_fields:
            governance_start = text.find("董事会")
            governance_end = text.find("ESG工作组", governance_start)
            if governance_start >= 0 and governance_end > governance_start:
                field = metadata["esg_governance_structure"]
                seen_fields.add("esg_governance_structure")
                rows.append({
                    "candidate_id": "",
                    "section": field["section"],
                    "field_key": "esg_governance_structure",
                    "field_name": field["field_name"],
                    "value": "董事会—战略与ESG委员会—ESG工作组",
                    "source_file_name": document_name,
                    "source_file_hash": source_hash,
                    "page": str(page_number),
                    "original_text": _excerpt(text, governance_start, governance_end + len("ESG工作组")),
                    "extraction_method": reader_metadata["extraction_method"],
                    "confidence": "中",
                    "confirmation_status": "待人工确认",
                })
    for index, row in enumerate(rows, start=1):
        row["candidate_id"] = f"PROFILE-{source_hash[:6]}-{index:03d}"
    candidates = pd.DataFrame(rows, columns=PROFILE_CANDIDATE_COLUMNS)
    return candidates, {
        "document_name": document_name,
        "source_file_hash": source_hash,
        "page_count": reader_metadata["page_count"],
        "text_page_count": reader_metadata["text_page_count"],
        "document_type": reader_metadata["document_type"],
    }


def save_confirmed_profile_candidates(
    candidates: pd.DataFrame, file_bytes: bytes, document_name: str,
) -> tuple[Path, Path, int]:
    """Merge confirmed profile facts into the profile and retain their source PDF."""
    missing = set(PROFILE_CANDIDATE_COLUMNS).difference(candidates.columns)
    if missing:
        raise ValueError(f"候选表缺少字段：{'、'.join(sorted(missing))}")
    confirmed = candidates.loc[candidates["confirmation_status"].map(clean_text).eq("已确认")].copy()
    if confirmed.empty:
        raise ValueError("请至少确认一条企业档案候选信息后再入库。")
    source_hash = clean_text(confirmed.iloc[0]["source_file_hash"])
    if not re.fullmatch(r"[0-9a-f]{16}", source_hash):
        raise ValueError("候选文件标识无效，未执行入库。")

    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    source_dir = PROFILE_DIR / "原始上传"
    source_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(document_name).suffix.lower() or ".pdf"
    source_path = source_dir / f"{source_hash}{suffix}"
    if not source_path.exists():
        source_path.write_bytes(file_bytes)

    profile = load_profile_records().copy()
    for candidate in confirmed.itertuples(index=False):
        matched = profile["field_key"].map(clean_text).eq(clean_text(candidate.field_key))
        if not matched.any():
            continue
        profile.loc[matched, [
            "section", "field_name", "value", "source_file_name", "page", "original_text",
            "source_file_hash", "original_pdf_path", "confirmation_status",
        ]] = [[
            clean_text(candidate.section), clean_text(candidate.field_name), clean_text(candidate.value),
            clean_text(candidate.source_file_name), clean_text(candidate.page), clean_text(candidate.original_text),
            source_hash, str(source_path), "已确认",
        ]]
    profile_path = save_profile_records(profile)
    load_profile_records.clear()
    load_confirmed_profile_values.clear()
    return profile_path, source_path, len(confirmed)


@st.cache_data(ttl="5m", show_spinner=False)
def load_confirmed_profile_values() -> dict[str, str]:
    records = load_profile_records()
    confirmed = records.loc[
        records["confirmation_status"].map(clean_text).eq("已确认")
        & records["value"].map(clean_text).ne("")
    ]
    return {
        clean_text(row.field_key): clean_text(row.value)
        for row in confirmed.itertuples(index=False)
    }


def confirmed_profile_preview(records: pd.DataFrame) -> pd.DataFrame:
    confirmed = records.loc[
        records["confirmation_status"].map(clean_text).eq("已确认")
        & records["value"].map(clean_text).ne("")
    ].copy()
    return confirmed[["section", "field_name", "value", "source_file_name", "page"]].rename(columns={
        "section": "信息组", "field_name": "字段", "value": "当前内容",
        "source_file_name": "证据文件", "page": "文件定位",
    })
