"""Project and industry-template registry for the local ESG assistant."""

from __future__ import annotations

from datetime import datetime
import os
from uuid import uuid4

import pandas as pd
import streamlit as st

from user_workspace import GENERATED_DIR


PROJECT_DIR = GENERATED_DIR / "项目管理"
PROJECTS_PATH = PROJECT_DIR / "projects.csv"

PROJECT_COLUMNS = [
    "project_id", "project_name", "industry_code", "industry_name", "report_year",
    "description", "created_at", "updated_at",
]

INDUSTRY_TEMPLATES = {
    "aluminum": {
        "name": "铝/有色金属",
        "summary": "适用于铝加工、有色金属及其供应链 ESG 与 Scope 1/2 数据场景。",
        "calculation_ready": True,
        "calculation_note": "已配置天然气和外购电力的可追溯 Scope 1/2 示例核算。",
    },
    "generic_manufacturing": {
        "name": "通用制造业",
        "summary": "适用于离散制造、消费品、装备制造等企业的通用 ESG 披露。",
        "calculation_ready": False,
        "calculation_note": "可完成资料入库、披露检查、问答与报告；行业核算模型待配置。",
    },
    "steel_cement": {
        "name": "钢铁/水泥等高耗能行业",
        "summary": "适用于需重点关注燃料、工艺过程排放与产品碳强度的高耗能行业。",
        "calculation_ready": False,
        "calculation_note": "可完成资料入库、披露检查、问答与报告；燃料和工艺过程因子待按行业配置。",
    },
    "generic_esg": {
        "name": "通用 ESG/服务业",
        "summary": "适用于服务业、互联网、金融或尚未确定行业的 ESG 信息整理。",
        "calculation_ready": False,
        "calculation_note": "以企业档案、环境社会管治披露、问答和报告为主；核算模型待按业务边界配置。",
    },
}

LOCAL_DEFAULT_PROJECT = {
    "project_id": "aluminum_demo",
    "project_name": "创新新材 ESG 示例",
    "industry_code": "aluminum",
    "industry_name": INDUSTRY_TEMPLATES["aluminum"]["name"],
    "report_year": "2023",
    "description": "由既有创新新材/创新集团资料迁入的默认项目。",
}

PUBLIC_DEFAULT_PROJECT = {
    "project_id": "public_generic_demo",
    "project_name": "示例制造企业 2025 ESG 项目",
    "industry_code": "generic_manufacturing",
    "industry_name": INDUSTRY_TEMPLATES["generic_manufacturing"]["name"],
    "report_year": "2025",
    "description": "仅含虚构资料的公开演示项目。",
}

DEFAULT_PROJECT = PUBLIC_DEFAULT_PROJECT if os.getenv("ESG_APP_MODE", "local").strip().lower() == "public_demo" else LOCAL_DEFAULT_PROJECT


def _clean(value: object) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def _project_frame() -> pd.DataFrame:
    if not PROJECTS_PATH.exists():
        return pd.DataFrame(columns=PROJECT_COLUMNS)
    frame = pd.read_csv(PROJECTS_PATH, encoding="utf-8-sig", dtype=str).fillna("")
    for column in PROJECT_COLUMNS:
        if column not in frame.columns:
            frame[column] = ""
    return frame.reindex(columns=PROJECT_COLUMNS)


def _save_projects(frame: pd.DataFrame) -> None:
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    frame.reindex(columns=PROJECT_COLUMNS).to_csv(PROJECTS_PATH, index=False, encoding="utf-8-sig")
    load_projects.clear()


def _migrate_legacy_file(path: Path) -> bool:
    """Add project columns to pre-project data without changing any content."""
    if not path.exists():
        return False
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    changed = False
    if "project_id" not in frame.columns:
        frame["project_id"] = DEFAULT_PROJECT["project_id"]
        changed = True
    else:
        missing = frame["project_id"].map(_clean).eq("")
        if missing.any():
            frame.loc[missing, "project_id"] = DEFAULT_PROJECT["project_id"]
            changed = True
    if "industry_code" not in frame.columns:
        frame["industry_code"] = DEFAULT_PROJECT["industry_code"]
        changed = True
    else:
        missing = frame["industry_code"].map(_clean).eq("")
        if missing.any():
            frame.loc[missing, "industry_code"] = DEFAULT_PROJECT["industry_code"]
            changed = True
    if changed:
        frame.to_csv(path, index=False, encoding="utf-8-sig")
    return changed


def initialize_projects() -> None:
    """Create the default project and make existing local records project-aware."""
    projects = _project_frame()
    if projects.empty:
        now = datetime.now().isoformat(timespec="seconds")
        projects = pd.DataFrame([{**DEFAULT_PROJECT, "created_at": now, "updated_at": now}])
        _save_projects(projects)

    files = (
        GENERATED_DIR / "上传抽取" / "confirmed_extraction_records.csv",
        GENERATED_DIR / "核算分析" / "confirmed_calculation_results.csv",
        GENERATED_DIR / "企业档案" / "企业档案记录.csv",
    )
    if any(_migrate_legacy_file(path) for path in files):
        invalidate_data_caches()


@st.cache_data(ttl="5m", show_spinner=False)
def load_projects() -> pd.DataFrame:
    frame = _project_frame()
    if frame.empty:
        return pd.DataFrame([{**DEFAULT_PROJECT, "created_at": "", "updated_at": ""}])
    return frame


def current_project_id() -> str:
    projects = load_projects()
    active = _clean(st.session_state.get("current_project_id"))
    valid = set(projects["project_id"].map(_clean))
    if active not in valid:
        active = DEFAULT_PROJECT["project_id"] if DEFAULT_PROJECT["project_id"] in valid else _clean(projects.iloc[0]["project_id"])
        st.session_state["current_project_id"] = active
    return active


def get_current_project() -> dict[str, str]:
    projects = load_projects()
    project_id = current_project_id()
    matched = projects.loc[projects["project_id"].map(_clean).eq(project_id)]
    row = matched.iloc[0] if not matched.empty else pd.Series(DEFAULT_PROJECT)
    project = {column: _clean(row.get(column, "")) for column in PROJECT_COLUMNS}
    template = INDUSTRY_TEMPLATES.get(project["industry_code"], INDUSTRY_TEMPLATES["generic_esg"])
    project["industry_name"] = template["name"]
    project["calculation_ready"] = str(template["calculation_ready"])
    project["calculation_note"] = template["calculation_note"]
    return project


def set_current_project(project_id: str) -> None:
    if project_id not in set(load_projects()["project_id"].map(_clean)):
        raise ValueError("所选项目不存在。")
    st.session_state["current_project_id"] = project_id
    invalidate_data_caches()


def create_project(project_name: str, industry_code: str, report_year: str, description: str = "") -> dict[str, str]:
    name = _clean(project_name)
    if not name:
        raise ValueError("请填写项目名称。")
    if industry_code not in INDUSTRY_TEMPLATES:
        raise ValueError("请选择有效的行业模板。")
    projects = load_projects().copy()
    now = datetime.now().isoformat(timespec="seconds")
    project = {
        "project_id": f"PRJ-{datetime.now():%Y%m%d}-{uuid4().hex[:6].upper()}",
        "project_name": name,
        "industry_code": industry_code,
        "industry_name": INDUSTRY_TEMPLATES[industry_code]["name"],
        "report_year": _clean(report_year),
        "description": _clean(description),
        "created_at": now,
        "updated_at": now,
    }
    _save_projects(pd.concat([projects, pd.DataFrame([project])], ignore_index=True))
    set_current_project(project["project_id"])
    return project


def invalidate_data_caches() -> None:
    """Clear cached local views after data/project changes."""
    try:
        from user_workspace import load_confirmed_records
        from calculation_engine import load_confirmed_calculations
        from profile_repository import load_confirmed_profile_values, load_profile_records
        from knowledge_index import load_confirmed_knowledge
        for function in (load_confirmed_records, load_confirmed_calculations, load_profile_records, load_confirmed_profile_values, load_confirmed_knowledge):
            function.clear()
    except Exception:
        # Some imports may still be initializing during app startup. They will
        # naturally read the updated files on their first uncached call.
        pass
