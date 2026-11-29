"""Seed a separate, fictional dataset for the public demo environment."""

from __future__ import annotations

from pathlib import Path

from demo_security import is_public_demo
from profile_repository import load_profile_records, save_profile_records, load_confirmed_profile_values
from pdf_extractor import extract_candidates, save_confirmed_candidates
from test_material_generator import build_generic_manufacturing_test_pdf
from user_workspace import UPLOAD_OUTPUT_DIR, load_confirmed_records


def initialize_public_demo_data() -> None:
    """Create only fictional records in the separate public-demo data directory."""
    if not is_public_demo():
        return
    if not load_confirmed_records().empty and all(
        key in load_confirmed_profile_values()
        for key in ("reporting_standard", "stakeholder_engagement", "materiality_process")
    ):
        return
    output = Path(UPLOAD_OUTPUT_DIR).parent / "内置示例" / "示例制造企业2025ESG测试报告.pdf"
    pdf_path = build_generic_manufacturing_test_pdf(output)
    file_bytes = pdf_path.read_bytes()
    candidates, _metadata = extract_candidates(file_bytes, pdf_path.name)
    if candidates.empty:
        raise RuntimeError("公开演示资料未能提取候选指标，未写入演示资料库。")
    candidates["company"] = "示例智能设备制造有限公司"
    candidates["year"] = "2025"
    candidates["confirmation_status"] = "已确认"
    save_confirmed_candidates(candidates, file_bytes, pdf_path.name, UPLOAD_OUTPUT_DIR)
    load_confirmed_records.clear()

    profile = load_profile_records().copy()
    values = {
        "company_name": "示例智能设备制造有限公司",
        "company_short_name": "示例制造企业",
        "report_title": "2025 年环境、社会及管治报告（演示稿）",
        "report_year": "2025",
        "reporting_period": "2025 年 1 月 1 日至 2025 年 12 月 31 日",
        "reporting_boundary": "示例智能设备制造有限公司（虚构演示边界）",
        "industry": "通用制造业",
        "main_business": "工业控制设备和节能型零部件的研发、制造与销售",
        "esg_governance_structure": "董事会—可持续发展工作小组—业务部门执行团队",
        "reporting_standard": "虚构演示内部披露口径，仅供功能测试，不声明符合外部报告标准。",
        "stakeholder_engagement": "虚构案例：通过员工座谈、客户反馈和供应商沟通收集意见。",
        "materiality_process": "虚构案例：结合制造业特点和相关方意见，识别能源、排放、职业安全与商业道德议题。",
    }
    for field_key, value in values.items():
        mask = profile["field_key"].eq(field_key)
        profile.loc[mask, "value"] = value
        profile.loc[mask, "source_file_name"] = pdf_path.name
        profile.loc[mask, "page"] = "PDF第1页"
        profile.loc[mask, "original_text"] = "公开演示内置虚构资料。"
        profile.loc[mask, "confirmation_status"] = "已确认"
    save_profile_records(profile)
    load_profile_records.clear()
    load_confirmed_profile_values.clear()
