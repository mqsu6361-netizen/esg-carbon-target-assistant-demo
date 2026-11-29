from __future__ import annotations

from pathlib import Path
import re
import os

import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
APP_MODE = os.getenv("ESG_APP_MODE", "local").strip().lower()
PUBLIC_DEMO_MODE = APP_MODE == "public_demo"


def _workspace_dir() -> Path:
    """Return the storage root for the explicitly selected deployment mode.

    A private production instance is deliberately single-tenant: deployment
    configuration fixes one tenant ID before this module is imported. This
    prevents different customers from sharing a local data directory.
    """
    if PUBLIC_DEMO_MODE:
        return BASE_DIR / "公开演示数据"
    if APP_MODE == "private_production":
        tenant_id = os.getenv("ESG_TENANT_ID", "").strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", tenant_id):
            raise RuntimeError("私有部署缺少有效的 ESG_TENANT_ID，应用已停止以保护数据。")
        return BASE_DIR / "私有生产数据" / tenant_id
    return BASE_DIR / "生成文件"


GENERATED_DIR = _workspace_dir()
UPLOAD_OUTPUT_DIR = GENERATED_DIR / "上传抽取"
CUSTOM_REPORT_OUTPUT_DIR = GENERATED_DIR / "自定义报告"

REQUIRED_COLUMNS = {
    "candidate_id": "", "source_file_name": "", "source_file_hash": "", "company": "待人工填写",
    "year": "待人工填写", "page": "", "esg_topic": "待分类", "emission_source": "",
    "field_name": "", "value": "", "unit": "", "scope": "待人工确认", "original_text": "",
    "confirmation_status": "", "confirmed_at": "", "original_pdf_path": "",
    "project_id": "aluminum_demo", "industry_code": "aluminum",
}
SEARCH_TERMS = (
    "温室气体", "范围一", "范围二", "范围三", "scope 1", "scope 2", "scope 3", "能源", "天然气", "电力",
    "取水", "水资源", "废水", "废弃物", "固废", "SOx", "NOx", "VOC", "再生铝", "员工", "雇佣",
    "培训", "安全", "工伤", "研发", "供应商", "贪污", "商业道德", "管治", "治理", "董事会",
)


def clean_text(value: object) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


@st.cache_data(ttl="5m", show_spinner=False)
def load_confirmed_records() -> pd.DataFrame:
    """Read only rows the user explicitly confirmed, including legacy files without ESG topics."""
    path = UPLOAD_OUTPUT_DIR / "confirmed_extraction_records.csv"
    if not path.exists():
        return pd.DataFrame(columns=list(REQUIRED_COLUMNS))
    records = pd.read_csv(path, encoding="utf-8-sig")
    for column, default in REQUIRED_COLUMNS.items():
        if column not in records.columns:
            records[column] = default
    from project_registry import current_project_id
    records = records.loc[records["project_id"].map(clean_text).eq(current_project_id())].copy()
    records = records.loc[records["confirmation_status"].map(clean_text).eq("已确认")].copy()
    records["esg_topic"] = records["esg_topic"].map(clean_text).replace("", "待分类")
    return records


def list_uploaded_sources() -> pd.DataFrame:
    """Summarize files that still have confirmed records in the local library."""
    path = UPLOAD_OUTPUT_DIR / "confirmed_extraction_records.csv"
    columns = [
        "source_file_hash", "source_file_name", "record_count", "last_confirmed_at",
        "original_pdf_path", "source_version", "original_file_status",
    ]
    if not path.exists():
        return pd.DataFrame(columns=columns)

    records = pd.read_csv(path, encoding="utf-8-sig")
    for column, default in REQUIRED_COLUMNS.items():
        if column not in records.columns:
            records[column] = default
    from project_registry import current_project_id
    records = records.loc[records["project_id"].map(clean_text).eq(current_project_id())].copy()
    records = records.loc[records["confirmation_status"].map(clean_text).eq("已确认")].copy()
    if records.empty:
        return pd.DataFrame(columns=columns)

    summary = (
        records.groupby(["source_file_hash", "source_file_name", "original_pdf_path"], dropna=False)
        .agg(record_count=("candidate_id", "size"), last_confirmed_at=("confirmed_at", "max"))
        .reset_index()
    )
    summary["source_version"] = summary["source_file_hash"].map(lambda value: f"SHA-256 {clean_text(value)[:8]}")
    summary["original_file_status"] = summary["original_pdf_path"].map(
        lambda value: "已保留" if clean_text(value) and Path(clean_text(value)).is_file() else "记录保留，原文件缺失"
    )
    return summary.reindex(columns=columns).sort_values("last_confirmed_at", ascending=False)


def remove_uploaded_source(source_file_hash: str) -> tuple[int, int]:
    """Remove one user-selected source file and all of its confirmed records.

    The original PDF is removed only when no remaining record references that
    same local evidence path. The source hash is validated to avoid accepting
    an arbitrary filesystem path from the UI.
    """
    if not re.fullmatch(r"[0-9a-f]{16}", clean_text(source_file_hash)):
        raise ValueError("无效的资料标识，未执行取消操作。")

    records_path = UPLOAD_OUTPUT_DIR / "confirmed_extraction_records.csv"
    if not records_path.exists():
        raise FileNotFoundError("当前没有可取消入库的资料。")
    records = pd.read_csv(records_path, encoding="utf-8-sig")
    if "source_file_hash" not in records.columns:
        raise ValueError("资料库记录缺少文件标识，无法安全取消入库。")

    from project_registry import current_project_id
    if "project_id" not in records.columns:
        records["project_id"] = "aluminum_demo"
    selected = records.loc[
        records["source_file_hash"].map(clean_text).eq(source_file_hash)
        & records["project_id"].map(clean_text).eq(current_project_id())
    ].copy()
    if selected.empty:
        raise ValueError("未找到所选文件对应的入库记录。")
    remaining = records.loc[~records.index.isin(selected.index)].copy()

    # Replace the CSV first; a failed write leaves the evidence PDF untouched.
    temporary_path = records_path.with_suffix(".tmp")
    remaining.to_csv(temporary_path, index=False, encoding="utf-8-sig")
    temporary_path.replace(records_path)

    source_dir = (UPLOAD_OUTPUT_DIR / "原始上传").resolve()
    remaining_paths = {
        str(Path(clean_text(value)).resolve())
        for value in remaining.get("original_pdf_path", pd.Series(dtype="object"))
        if clean_text(value)
    }
    removed_pdf_count = 0
    for value in selected.get("original_pdf_path", pd.Series(dtype="object")).drop_duplicates():
        raw_path = clean_text(value)
        if not raw_path:
            continue
        candidate_path = Path(raw_path).resolve()
        try:
            candidate_path.relative_to(source_dir)
        except ValueError:
            continue
        if str(candidate_path) not in remaining_paths and candidate_path.is_file():
            candidate_path.unlink()
            removed_pdf_count += 1

    return len(selected), removed_pdf_count


def preview_records(records: pd.DataFrame) -> pd.DataFrame:
    columns = ["candidate_id", "esg_topic", "emission_source", "field_name", "value", "unit", "source_file_name", "page", "confirmed_at"]
    view = records.reindex(columns=columns).copy()
    return view.rename(columns={
        "candidate_id": "证据编号", "esg_topic": "主题", "emission_source": "子主题", "field_name": "指标",
        "value": "数值", "unit": "单位", "source_file_name": "文件", "page": "文件定位", "confirmed_at": "确认时间",
    })


def candidate_label(records: pd.DataFrame, candidate_id: str) -> str:
    row = records.loc[records["candidate_id"].map(clean_text).eq(candidate_id)].iloc[0]
    return f"{candidate_id}｜{clean_text(row.field_name)}｜{clean_text(row.value)} {clean_text(row.unit)}｜{clean_text(row.source_file_name)}"


def _question_terms(question: str) -> list[str]:
    normalized = question.lower()
    terms = [term for term in SEARCH_TERMS if term in normalized]
    terms.extend(re.findall(r"\d[\d,.]*", question))
    return list(dict.fromkeys(terms))


def search_confirmed_records(question: str, records: pd.DataFrame, limit: int = 8) -> pd.DataFrame:
    if records.empty:
        return records.copy()
    records = records.copy()
    if "confirmed_at" not in records.columns:
        records["confirmed_at"] = ""
    terms = _question_terms(question)
    searchable = records[["esg_topic", "emission_source", "field_name", "value", "unit", "original_text"]].fillna("").astype(str).agg(" ".join, axis=1).str.lower()
    scores = pd.Series(0, index=records.index, dtype="int64")
    for term in terms:
        scores += searchable.str.contains(re.escape(term), regex=True, na=False).astype(int)
    # If a user types a field-name fragment not covered by domain terms, retain the transparent substring match.
    compact_question = re.sub(r"[，。？！、\s]", "", question.lower())
    scores += records["field_name"].map(clean_text).str.lower().str.replace(" ", "", regex=False).map(
        lambda field: int(bool(field and field in compact_question))
    ) * 3
    return records.assign(retrieval_score=scores).loc[lambda frame: frame["retrieval_score"].gt(0)].sort_values(
        ["retrieval_score", "confirmed_at"], ascending=[False, False]
    ).head(limit).copy()


def reference_for_row(row: pd.Series) -> str:
    return f"{clean_text(row.get('candidate_id'))}｜{clean_text(row.get('source_file_name'))}，PDF第{clean_text(row.get('page'))}页（已确认）"
