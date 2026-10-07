import streamlit as st

from calculation_engine import load_confirmed_calculations
from custom_report_generator import build_custom_report_preview, custom_report_filename, save_custom_report, selected_data_preview
from knowledge_index import load_confirmed_profile_values_for_index
from user_workspace import CUSTOM_REPORT_OUTPUT_DIR, candidate_label, load_confirmed_records
from project_registry import get_current_project


if not st.session_state.get("embed_workspace", False):
    st.header("报告生成")
st.caption("从你已确认入库的资料中选择指标，生成不同类型的可追溯 Word 草稿。")

records = load_confirmed_records()
calculations = load_confirmed_calculations()
profile_values = load_confirmed_profile_values_for_index()
project = get_current_project()
st.session_state.setdefault("workbench_report", None)


def report_signature(template: str, selected_records, selected_calculations) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    return (
        template,
        tuple(sorted(selected_records["candidate_id"].astype(str).tolist())),
        tuple(sorted(selected_calculations["calculation_id"].astype(str).tolist())),
    )


def show_report_preview(template: str, selected_records, profile_values, selected_calculations) -> None:
    preview = build_custom_report_preview(template, selected_records, profile_values, selected_calculations)
    st.subheader("报告预览")
    st.caption("预览会随当前选择实时更新；它与生成的 Word 使用相同的数据，Word 的最终分页以下载文件为准。")
    with st.container(border=True, height=760):
        st.markdown(f"### {preview['title']}")
        st.caption(f"由行业 ESG 与碳目标助手生成｜{project['industry_name']}｜仅使用已确认资料")
        st.markdown("**1. 报告说明**")
        st.table(preview["summary"])

        st.markdown("**2. 企业基本信息**")
        if preview["profile"].empty:
            st.caption("企业档案暂无已确认字段。")
        else:
            st.table(preview["profile"])

        st.markdown("**3. ESG 治理与重要性议题**")
        if preview["governance"].empty:
            st.caption("企业档案暂无已确认治理字段。")
        else:
            st.table(preview["governance"])

        st.markdown("**4. ESG 披露完整度检查**")
        st.caption("仅基于本次选入报告的已确认资料和企业档案字段；待补充项不会被自动写入报告正文。")
        st.dataframe(
            preview["disclosure"][["章节", "披露项", "数据状态", "报告状态", "证据编号"]],
            hide_index=True,
            width="stretch",
        )

        st.markdown("**5. 已选披露指标**")
        if preview["metrics"].empty:
            st.caption("未选择单项披露指标。")
        else:
            st.dataframe(preview["metrics"], hide_index=True, width="stretch")

        st.markdown("**6. 已确认独立核算结果**")
        if preview["calculations"].empty:
            st.caption("未选择独立核算结果。")
        else:
            st.dataframe(preview["calculations"], hide_index=True, width="stretch")

        with st.expander("7. 查看证据追溯", expanded=False):
            if preview["evidence"].empty:
                st.caption("没有单项指标证据。")
            else:
                st.dataframe(preview["evidence"], hide_index=True, width="stretch")
            if not preview["calculation_evidence"].empty:
                st.markdown("**核算因子与公式证据**")
                st.dataframe(preview["calculation_evidence"], hide_index=True, width="stretch")

        st.markdown("**8. 使用限制**")
        st.caption("本预览是数据整理与披露草稿，不构成审计、鉴证或正式对外 ESG 报告；对外使用前应核对边界、口径、单位和版本。")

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
    template = st.selectbox(
        "选择报告模板",
        ["ESG 披露草稿", "环境专题报告", "碳排放核查摘要", "自定义指标简报"],
        key="workbench_template",
    )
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
        current_signature = report_signature(template, selected, selected_calculations)
        action_column, preview_column = st.columns([0.42, 0.58], gap="large")
        with action_column:
            st.subheader("生成与下载")
            st.caption("右侧预览确认无误后，再生成 Word。生成操作会把文件保存在“生成文件”目录，随后才可下载。")
            with st.expander("查看当前选择的数据", expanded=False):
                if not selected.empty:
                    st.dataframe(selected_data_preview(selected), hide_index=True, width="stretch")
                if not selected_calculations.empty:
                    st.dataframe(selected_calculations[["calculation_id", "calculation_name", "recalculated_emission_tco2e", "reported_emission_tco2e", "difference_rate", "calculation_status"]].rename(columns={
                        "calculation_id": "核算编号", "calculation_name": "核算项目", "recalculated_emission_tco2e": "独立复算 tCO₂e",
                        "reported_emission_tco2e": "企业披露值 tCO₂e", "difference_rate": "差异率", "calculation_status": "状态",
                    }), hide_index=True, width="stretch")
            if st.button("确认预览并生成 Word", key="workbench_generate", icon=":material/description:", width="stretch"):
                output = save_custom_report(CUSTOM_REPORT_OUTPUT_DIR, template, selected, profile_values, selected_calculations)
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
                st.caption(f"当前报告文件名：{custom_report_filename(template)}")
            elif report:
                st.info("当前资料选择或报告模板已变更。请根据右侧预览重新生成 Word 后再下载。")
        with preview_column:
            show_report_preview(template, selected, profile_values, selected_calculations)
