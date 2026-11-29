import streamlit as st

from calculation_engine import load_confirmed_calculations
from custom_report_generator import (
    REPORT_TEMPLATE_OPTIONS,
    build_custom_report_preview,
    report_template_description,
    save_custom_report,
    save_release_package,
    selected_data_preview,
)
from knowledge_index import load_confirmed_profile_values_for_index
from report_preflight import build_publication_preflight
from report_content import load_report_content, save_report_content
from report_visuals import scope_emission_data
from user_workspace import CUSTOM_REPORT_OUTPUT_DIR, candidate_label, load_confirmed_records
from project_registry import get_current_project
from demo_security import is_public_demo
from pathlib import Path
from tempfile import TemporaryDirectory


if not st.session_state.get("embed_workspace", False):
    st.header("报告生成")
st.caption("从你已确认入库的资料中选择指标，生成不同类型的可追溯 Word 草稿。")

records = load_confirmed_records()
calculations = load_confirmed_calculations()
profile_values = load_confirmed_profile_values_for_index()
project = get_current_project()
st.session_state.setdefault("workbench_report", None)
report_content = load_report_content()


def report_signature(template: str, selected_records, selected_calculations, profile_values, report_content) -> tuple:
    return (
        template,
        tuple(sorted(selected_records["candidate_id"].astype(str).tolist())),
        tuple(sorted(selected_calculations["calculation_id"].astype(str).tolist())),
        tuple(sorted((str(key), str(value)) for key, value in profile_values.items())),
        tuple(sorted((str(key), str(value)) for key, value in report_content.items())),
    )


def show_report_preview(template: str, selected_records, profile_values, selected_calculations, report_content) -> None:
    preview = build_custom_report_preview(template, selected_records, profile_values, selected_calculations, report_content)
    st.subheader("报告预览")
    st.caption("预览会随当前选择实时更新；它与生成的 Word 使用相同的数据，Word 的最终分页以下载文件为准。")
    with st.container(border=True, height=760):
        st.markdown(f"### {preview['title']}")
        st.info(preview["description"], icon=":material/info:")
        document_status = (
            "发布候选稿｜待人工审阅与批准"
            if preview["report_type"] == "ESG 正式版候选报告"
            else "内部工作草稿"
        )
        st.caption(f"由行业 ESG 与碳目标助手生成｜{project['industry_name']}｜仅使用已确认资料｜{document_status}")
        st.markdown("**报告范围摘要**")
        st.table(preview["summary"])

        if preview["report_type"] == "ESG 正式版候选报告":
            preflight = preview["preflight"]
            st.markdown("**发布前检查**")
            if preflight["ready"]:
                st.success("已通过候选稿最低发布前检查。仍须完成人工审阅、批准及必要的外部合规确认。")
            else:
                st.error(f"当前有 {preflight['blocking_count']} 项阻断问题。系统不会生成正式版候选报告。")
            st.dataframe(preflight["checklist"], hide_index=True, width="stretch")
            with st.expander("查看仍待补充的披露项", expanded=False):
                missing = preflight["missing_disclosure"]
                if missing.empty:
                    st.success("当前 MVP 披露清单均已匹配到已确认资料。")
                else:
                    st.dataframe(missing[["chapter", "item", "need", "suggestion"]].rename(columns={
                        "chapter": "章节", "item": "披露项", "need": "需要的数据", "suggestion": "待补建议",
                    }), hide_index=True, width="stretch")
            st.markdown("**关键绩效与图表预览**")
            if preview["kpis"].empty:
                st.caption("尚无可展示的已确认关键绩效。")
            else:
                st.dataframe(preview["kpis"], hide_index=True, width="stretch")
            scope_data = scope_emission_data(selected_records, selected_calculations)
            if len(scope_data) >= 2:
                st.bar_chart(scope_data, x="范围", y="排放量（tCO₂e）", color="范围")
                st.caption("仅展示同口径、已确认的 Scope 数据；不会合并不同组织边界或推断数据。")
            else:
                st.info("范围排放图需要至少两项同口径、已确认的 Scope 1/2/3 排放数据。")
        elif preview["report_type"] == "完整 ESG 工作草稿":
            st.markdown("**企业基本信息**")
            if preview["profile"].empty:
                st.caption("企业档案暂无已确认字段。")
            else:
                st.table(preview["profile"])
            st.markdown("**ESG 治理与重要性议题**")
            if preview["governance"].empty:
                st.caption("企业档案暂无已确认治理字段。")
            else:
                st.table(preview["governance"])
            st.markdown("**ESG 披露完整度检查**")
            st.caption("待补充项目不会自动写入报告正文。")
            st.dataframe(preview["disclosure"][["章节", "披露项", "数据状态", "报告状态", "证据编号"]], hide_index=True, width="stretch")
        elif preview["report_type"] == "管理层指标简报":
            st.markdown("**待管理层确认的披露缺口**")
            missing = preview["disclosure"].loc[preview["disclosure"]["数据状态"].eq("待补充")]
            if missing.empty:
                st.success("当前清单中未发现待补充项；正式发布前仍应复核边界、年度、单位和口径。")
            else:
                st.dataframe(missing[["章节", "披露项", "待补建议"]], hide_index=True, width="stretch")

        st.markdown("**已选指标**")
        if preview["metrics"].empty:
            st.caption("未选择当前输出类型适用的单项指标。")
        else:
            st.dataframe(preview["metrics"], hide_index=True, width="stretch")

        st.markdown("**已确认独立核算结果**")
        if preview["calculations"].empty:
            st.caption("未选择独立核算结果。")
        else:
            st.dataframe(preview["calculations"], hide_index=True, width="stretch")

        with st.expander("查看来源与证据", expanded=False):
            st.dataframe(preview["source_files"], hide_index=True, width="stretch")
            if preview["evidence"].empty:
                st.caption("没有单项指标证据。")
            else:
                st.dataframe(preview["evidence"], hide_index=True, width="stretch")
            if not preview["calculation_evidence"].empty:
                st.markdown("**核算因子与公式证据**")
                st.dataframe(preview["calculation_evidence"], hide_index=True, width="stretch")

        st.markdown("**使用限制**")
        if preview["report_type"] == "ESG 正式版候选报告":
            st.caption("候选稿用于进入企业审阅与批准流程，不构成审计、鉴证、监管合规或可直接公开发布的最终版本。")
        else:
            st.caption("这是内部工作草稿，不构成审计、鉴证或正式对外 ESG 报告；对外使用前应完成边界、口径、单位、表述和版式复核。")


st.subheader("正式报告叙事与审批资料")
st.caption("演示文字只在本次会话中暂存，请仅填写虚构内容。" if is_public_demo() else "以下内容仅保存在当前项目的本地目录；候选报告会引用已保存的文字。")
with st.form("report_content_form"):
    st.text_area("管理层致辞（可选）", value=report_content["chair_message"], key="report_chair_message", height=130)
    st.text_area("年度可持续发展亮点（可选）", value=report_content["annual_highlights"], key="report_annual_highlights", height=110)
    environment_text, social_text = st.columns(2)
    with environment_text:
        st.text_area("环境实践说明（可选）", value=report_content["environment_narrative"], key="report_environment_narrative", height=120)
    with social_text:
        st.text_area("社会实践说明（可选）", value=report_content["social_narrative"], key="report_social_narrative", height=120)
    governance_text, outlook_text = st.columns(2)
    with governance_text:
        st.text_area("治理实践说明（可选）", value=report_content["governance_narrative"], key="report_governance_narrative", height=120)
    with outlook_text:
        st.text_area("未来展望（可选）", value=report_content["future_outlook"], key="report_future_outlook", height=120)
    st.markdown("**审批责任人**")
    review_a, review_b = st.columns(2)
    with review_a:
        st.text_input("数据提供与来源复核人/部门", value=report_content["data_reviewer"], key="report_data_reviewer")
        st.text_input("ESG内容复核人/部门", value=report_content["esg_reviewer"], key="report_esg_reviewer")
    with review_b:
        st.text_input("环境/财务核算复核人/部门", value=report_content["environment_finance_reviewer"], key="report_environment_finance_reviewer")
        st.text_input("最终批准人/部门", value=report_content["final_approver"], key="report_final_approver")
    approval_status = st.selectbox("当前审批状态", ["草稿", "复核中", "已批准"], index=["草稿", "复核中", "已批准"].index(report_content["approval_status"]), key="report_approval_status")
    approval_note = st.text_area("审批说明（可选）", value=report_content["approval_note"], key="report_approval_note", height=80)
    content_saved = st.form_submit_button("保存叙事与审批资料", icon=":material/save:")
if content_saved:
    save_report_content({
        "chair_message": st.session_state["report_chair_message"],
        "annual_highlights": st.session_state["report_annual_highlights"],
        "environment_narrative": st.session_state["report_environment_narrative"],
        "social_narrative": st.session_state["report_social_narrative"],
        "governance_narrative": st.session_state["report_governance_narrative"],
        "future_outlook": st.session_state["report_future_outlook"],
        "data_reviewer": st.session_state["report_data_reviewer"],
        "esg_reviewer": st.session_state["report_esg_reviewer"],
        "environment_finance_reviewer": st.session_state["report_environment_finance_reviewer"],
        "final_approver": st.session_state["report_final_approver"],
        "approval_status": approval_status,
        "approval_note": approval_note,
    })
    st.success("已暂存到本次会话。" if is_public_demo() else "已保存到当前项目的本地目录。")
    st.rerun()

st.divider()

if records.empty and calculations.empty:
    st.info("尚无已确认指标或核算结果。请先在“上传资料”确认指标，或在“核算分析”保存独立复算结果。")
else:
    metric_a, metric_b = st.columns(2)
    metric_a.metric("可用已确认指标", f"{len(records)} 条")
    metric_b.metric("可用已确认核算结果", f"{len(calculations)} 条")
    if profile_values:
        st.caption(f"本次报告将自动引用 {len(profile_values)} 项已确认企业档案字段。")
    else:
        st.warning("企业档案尚无已确认字段。报告仍可生成，但不会包含企业基本信息、报告边界或 ESG 治理描述。")
    if st.session_state.get("workbench_template") not in REPORT_TEMPLATE_OPTIONS:
        st.session_state.pop("workbench_template", None)
    template = st.selectbox("选择输出类型", REPORT_TEMPLATE_OPTIONS, key="workbench_template")
    st.info(report_template_description(template), icon=":material/description:")
    selected_ids = st.multiselect(
        "选择写入报告的指标",
        options=records["candidate_id"].tolist(),
        format_func=lambda candidate_id: candidate_label(records, candidate_id),
        key="workbench_selected_records",
        placeholder="选择一条或多条已确认指标",
        disabled=records.empty,
    )
    selected = records.loc[records["candidate_id"].isin(selected_ids)].copy()
    selected_calculation_ids = st.multiselect(
        "选择写入报告的独立核算结果",
        options=calculations["calculation_id"].tolist(),
        format_func=lambda calculation_id: (
            f"{calculation_id}｜{calculations.loc[calculations['calculation_id'].eq(calculation_id), 'calculation_name'].iloc[0]}"
            f"｜{calculations.loc[calculations['calculation_id'].eq(calculation_id), 'calculation_status'].iloc[0]}"
        ),
        key="workbench_selected_calculations",
        placeholder="选择一条或多条已确认独立复算结果",
        disabled=calculations.empty,
    )
    selected_calculations = calculations.loc[calculations["calculation_id"].isin(selected_calculation_ids)].copy()
    if selected.empty and selected_calculations.empty:
        st.info("选择指标或核算结果后，将在这里显示报告数据预览。")
    else:
        current_signature = report_signature(template, selected, selected_calculations, profile_values, report_content)
        preflight = build_publication_preflight(selected, profile_values, selected_calculations)
        action_column, preview_column = st.columns([0.42, 0.58], gap="large")
        with action_column:
            st.subheader("生成与下载")
            st.caption("右侧预览确认无误后，再生成 Word。生成操作会把文件保存在“生成文件”目录，随后才可下载。")
            if template == "ESG 正式版候选报告":
                if preflight["ready"]:
                    st.success("候选稿最低发布前检查已通过。生成后仍请按 Word 中的审批页完成业务、ESG、环境/财务与管理层复核。")
                else:
                    st.warning(f"候选稿尚不能生成：{preflight['blocking_count']} 项阻断问题待处理。请查看右侧发布前检查。")
            with st.expander("查看当前选择的数据", expanded=False):
                if not selected.empty:
                    st.dataframe(selected_data_preview(selected), hide_index=True, width="stretch")
                if not selected_calculations.empty:
                    st.dataframe(selected_calculations[["calculation_id", "calculation_name", "recalculated_emission_tco2e", "reported_emission_tco2e", "difference_rate", "calculation_status"]].rename(columns={
                        "calculation_id": "核算编号", "calculation_name": "核算项目", "recalculated_emission_tco2e": "独立复算 tCO₂e",
                        "reported_emission_tco2e": "企业披露值 tCO₂e", "difference_rate": "差异率", "calculation_status": "状态",
                    }), hide_index=True, width="stretch")
            generate_label = "生成 ESG 正式版候选报告" if template == "ESG 正式版候选报告" else "确认预览并生成 Word"
            if st.button(
                generate_label,
                key="workbench_generate",
                icon=":material/description:",
                width="stretch",
                disabled=template == "ESG 正式版候选报告" and not preflight["ready"],
            ):
                with TemporaryDirectory(prefix="esg-report-") as temporary:
                    output = save_custom_report(
                        Path(temporary) if is_public_demo() else CUSTOM_REPORT_OUTPUT_DIR,
                        template, selected, profile_values, selected_calculations, report_content
                    )
                    st.session_state["workbench_report"] = {
                        "filename": output.name,
                        "data": output.read_bytes(),
                        "signature": current_signature,
                    }
                st.success(f"已生成：{output.name}")

            report = st.session_state.get("workbench_report")
            if report and report.get("signature") == current_signature:
                st.download_button(
                    "下载 Word 报告",
                    data=report["data"],
                    file_name=report["filename"],
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key="workbench_download",
                    icon=":material/download:",
                    width="stretch",
                )
                st.caption(f"当前报告文件名：{report['filename']}")
                if template == "ESG 正式版候选报告" and preflight["ready"]:
                    if st.button(
                        "生成发布审批包（ZIP）",
                        key="workbench_release_package",
                        icon=":material/inventory_2:",
                        width="stretch",
                    ):
                        with TemporaryDirectory(prefix="esg-package-") as temporary:
                            package = save_release_package(
                                Path(temporary) if is_public_demo() else CUSTOM_REPORT_OUTPUT_DIR,
                                selected, profile_values, selected_calculations, report_content
                            )
                            st.session_state["workbench_release_package_data"] = {
                                "filename": package.name,
                                "data": package.read_bytes(),
                                "signature": current_signature,
                            }
                        st.success(f"已生成本地发布审批包：{package.name}")
                    release_package = st.session_state.get("workbench_release_package_data")
                    if release_package and release_package.get("signature") == current_signature:
                        st.download_button(
                            "下载发布审批包",
                            data=release_package["data"],
                            file_name=release_package["filename"],
                            mime="application/zip",
                            key="workbench_release_package_download",
                            icon=":material/download:",
                            width="stretch",
                        )
                        st.caption("审批包包含候选报告、管理层简报、环境附件（适用时）、发布前检查、待补项、证据索引与审批记录。")
            elif report:
                st.info("当前资料选择或报告模板已变更。请根据右侧预览重新生成 Word 后再下载。")
        with preview_column:
            show_report_preview(template, selected, profile_values, selected_calculations, report_content)
