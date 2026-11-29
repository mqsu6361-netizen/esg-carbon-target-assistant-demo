"""Local, project-scoped narrative and approval data for ESG candidate reports."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from project_registry import current_project_id
from user_workspace import GENERATED_DIR, clean_text


REPORT_CONTENT_DIR = GENERATED_DIR / "报告编辑"
REPORT_CONTENT_PATH = REPORT_CONTENT_DIR / "report_content.json"

CONTENT_FIELDS = (
    "chair_message",
    "annual_highlights",
    "environment_narrative",
    "social_narrative",
    "governance_narrative",
    "future_outlook",
    "data_reviewer",
    "esg_reviewer",
    "environment_finance_reviewer",
    "final_approver",
    "approval_status",
    "approval_note",
)

DEFAULT_CONTENT = {
    "chair_message": "",
    "annual_highlights": "",
    "environment_narrative": "",
    "social_narrative": "",
    "governance_narrative": "",
    "future_outlook": "",
    "data_reviewer": "",
    "esg_reviewer": "",
    "environment_finance_reviewer": "",
    "final_approver": "",
    "approval_status": "草稿",
    "approval_note": "",
}


def _load_all() -> dict[str, dict[str, str]]:
    if not REPORT_CONTENT_PATH.exists():
        return {}
    try:
        loaded = json.loads(REPORT_CONTENT_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def load_report_content(project_id: str | None = None) -> dict[str, str]:
    from demo_security import is_public_demo
    if is_public_demo():
        import streamlit as st
        return {**DEFAULT_CONTENT, **st.session_state.get("demo_report_content", {})}
    key = project_id or current_project_id()
    stored = _load_all().get(key, {})
    return {field: clean_text(stored.get(field, DEFAULT_CONTENT[field])) for field in CONTENT_FIELDS}


def save_report_content(values: dict[str, object], project_id: str | None = None) -> Path:
    key = project_id or current_project_id()
    cleaned = {field: clean_text(values.get(field, DEFAULT_CONTENT[field])) for field in CONTENT_FIELDS}
    if cleaned["approval_status"] not in {"草稿", "复核中", "已批准"}:
        raise ValueError("审批状态无效。")
    from demo_security import is_public_demo
    if is_public_demo():
        import streamlit as st
        st.session_state["demo_report_content"] = cleaned
        return REPORT_CONTENT_PATH
    all_content = _load_all()
    all_content[key] = {**cleaned, "updated_at": datetime.now().isoformat(timespec="seconds")}
    REPORT_CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_CONTENT_PATH.write_text(json.dumps(all_content, ensure_ascii=False, indent=2), encoding="utf-8")
    return REPORT_CONTENT_PATH


def approval_record_frame(content: dict[str, str]):
    """A simple table that travels with the local release package."""
    import pandas as pd

    return pd.DataFrame([
        ("数据提供与来源复核", clean_text(content.get("data_reviewer", "")), "待签字/日期"),
        ("ESG内容复核", clean_text(content.get("esg_reviewer", "")), "待签字/日期"),
        ("环境/财务核算复核", clean_text(content.get("environment_finance_reviewer", "")), "待签字/日期"),
        ("最终批准", clean_text(content.get("final_approver", "")), "待签字/日期"),
        ("当前审批状态", clean_text(content.get("approval_status", "草稿")), clean_text(content.get("approval_note", ""))),
    ], columns=["审批环节", "责任人/部门", "状态或说明"])
