import pandas as pd
import streamlit as st

from calculation_engine import (
    calculation_result,
    compatible_confirmed_activity_records,
    compatible_confirmed_reported_records,
    evidence_for_scenario,
    load_confirmed_calculations,
    load_verified_scenarios,
    save_confirmed_calculation,
    scenario_label,
)
from user_workspace import clean_text
from project_registry import get_current_project


def activity_label(row: pd.Series) -> str:
    return f"{clean_text(row.candidate_id)}｜{clean_text(row.value)} {clean_text(row.unit)}｜{clean_text(row.source_file_name)}｜{clean_text(row.page)}"


def reported_label(row: pd.Series) -> str:
    return f"{clean_text(row.candidate_id)}｜{clean_text(row.value)} {clean_text(row.unit)}｜{clean_text(row.source_file_name)}｜{clean_text(row.page)}"


if not st.session_state.get("embed_workspace", False):
    st.header("核算分析")
st.caption("选择活动数据与有来源的因子，完成可复核的独立计算。计算结果只有在你确认后才进入问答和报告资料库。")

project = get_current_project()
if project["industry_code"] != "aluminum":
    st.info(
        f"当前项目使用“{project['industry_name']}”模板。{project['calculation_note']}\n\n"
        "为避免把铝行业因子错误套用到其他行业，本页暂不提供铝行业示例复算。"
        "你仍可在资料入库、数据中心、自由提问和报告生成中完成当前项目的 ESG 工作流。"
    )
    saved = load_confirmed_calculations()
    if not saved.empty:
        st.subheader("本项目已确认核算结果")
        st.dataframe(saved, hide_index=True, width="stretch")
    st.stop()

try:
    scenarios = load_verified_scenarios()
except Exception as error:
    st.error(f"核算底稿读取失败：{error}")
    st.stop()

if scenarios.empty:
    st.warning("当前没有具备活动数据、因子和来源定位的可用核算场景。")
    st.stop()

scenario_id = st.selectbox(
    "1. 选择核算场景",
    options=scenarios["record_id"].tolist(),
    format_func=lambda value: scenario_label(scenarios.loc[scenarios["record_id"].eq(value)].iloc[0]),
    key="calculation_scenario",
)
scenario = scenarios.loc[scenarios["record_id"].eq(scenario_id)].iloc[0]
st.table({
    "排放源": scenario["emission_source_record"],
    "核算范围": scenario["ghg_protocol_mapping"],
    "适用活动单位": scenario["activity_unit_record"],
    "因子状态": scenario["verification_status"],
    "因子来源": scenario["parameter_source"],
    "来源定位": scenario["source_locator"],
})

activities = compatible_confirmed_activity_records(scenario["emission_source_record"], scenario["activity_unit_record"])
activity_options = ["使用项目已验证案例活动数据"] + activities["candidate_id"].tolist()
activity_selection = st.selectbox(
    "2. 选择活动数据",
    options=activity_options,
    format_func=lambda option: (
        f"项目案例｜{float(scenario['activity_value']):,.2f} {scenario['activity_unit_record']}｜{scenario['source_document']}｜第{scenario['source_page']}页"
        if option == "使用项目已验证案例活动数据"
        else activity_label(activities.loc[activities["candidate_id"].eq(option)].iloc[0])
    ),
    key="calculation_activity",
)
if activity_selection == "使用项目已验证案例活动数据":
    activity_value = float(scenario["activity_value"])
    activity_origin = "项目已验证案例活动数据"
    activity_evidence = f"{scenario['source_document']}｜第{scenario['source_page']}页"
else:
    selected_activity = activities.loc[activities["candidate_id"].eq(activity_selection)].iloc[0]
    activity_value = float(selected_activity["numeric_value"])
    activity_origin = "用户已确认上传指标"
    activity_evidence = f"{selected_activity['candidate_id']}｜{selected_activity['source_file_name']}｜{selected_activity['page']}"

reported_records = compatible_confirmed_reported_records(scenario["emission_source_record"])
reported_options = ["使用项目已验证案例披露值", "暂不比较企业披露值"] + reported_records["candidate_id"].tolist()
reported_selection = st.selectbox(
    "3. 选择企业披露排放量（可选）",
    options=reported_options,
    format_func=lambda option: (
        f"项目案例｜{float(scenario['reported_emission_tco2e']):,.2f} tCO₂e｜{scenario['source_document']}｜第{scenario['source_page']}页"
        if option == "使用项目已验证案例披露值"
        else "暂不比较企业披露值" if option == "暂不比较企业披露值"
        else reported_label(reported_records.loc[reported_records["candidate_id"].eq(option)].iloc[0])
    ),
    key="calculation_reported",
)
if reported_selection == "使用项目已验证案例披露值":
    reported_value = float(scenario["reported_emission_tco2e"])
    reported_origin = f"项目已验证案例披露值：{scenario['source_document']}｜第{scenario['source_page']}页"
elif reported_selection == "暂不比较企业披露值":
    reported_value = None
    reported_origin = "未选择"
else:
    selected_reported = reported_records.loc[reported_records["candidate_id"].eq(reported_selection)].iloc[0]
    reported_value = float(selected_reported["numeric_value"])
    reported_origin = f"用户已确认上传指标：{selected_reported['candidate_id']}｜{selected_reported['source_file_name']}｜{selected_reported['page']}"

st.subheader("4. 因子与公式")
factor_value = float(scenario["official_factor_tco2e_per_unit_factor"])
st.code(
    f"独立复算排放量 = 活动数据 × 排放因子\n"
    f"= {activity_value:,.6g} {scenario['activity_unit_record']} × {factor_value:.10g} {scenario['factor_unit_factor']}",
    language=None,
)
st.caption(f"因子编号：{scenario['source_factor_id']}｜{scenario['parameter_source']}｜{scenario['source_locator']}")

result = calculation_result(
    scenario, activity_value, activity_origin, activity_evidence, reported_value, reported_origin,
)
st.subheader("5. 复算结果与差异判断")
left, middle, right = st.columns(3)
left.metric("独立复算排放量", f"{float(result['recalculated_emission_tco2e']):,.2f} tCO₂e")
middle.metric("企业披露排放量", "未选择" if reported_value is None else f"{reported_value:,.2f} tCO₂e")
right.metric("差异率", "不适用" if result["difference_rate"] == "" else f"{float(result['difference_rate']):.2%}")
st.info(f"**{result['calculation_status']}**：{result['conclusion']}")

evidence = evidence_for_scenario(scenario_id)
if not evidence.empty:
    st.subheader("6. 证据追溯与待补材料")
    evidence_view = evidence[["evidence_id", "evidence_type", "document_name", "page", "evidence_status", "supports_claim", "original_text"]].rename(columns={
        "evidence_id": "证据编号", "evidence_type": "证据类型", "document_name": "文件",
        "page": "文件定位", "evidence_status": "状态", "supports_claim": "支持结论", "original_text": "原文",
    })
    evidence_view["文件定位"] = evidence_view["文件定位"].map(clean_text)
    st.dataframe(evidence_view, hide_index=True, width="stretch")
if result["missing_evidence"]:
    st.warning("待补企业原始证据：" + result["missing_evidence"])

acknowledged = st.checkbox(
    "我已核对活动数据、因子来源、单位和计算边界；我理解该结果是独立复算，不构成审计或鉴证结论。",
    key=f"calculation_ack_{scenario_id}",
)
if st.button(
    "确认并保存本次核算结果",
    icon=":material/save:",
    disabled=not acknowledged,
    key=f"save_calculation_{scenario_id}",
):
    try:
        path = save_confirmed_calculation(result)
        st.success(f"核算结果已确认并写入：{path.name}。现在可用于自由提问与报告。")
    except Exception as error:
        st.error(f"保存核算结果失败：{error}")

saved = load_confirmed_calculations()
st.divider()
st.subheader("已确认核算结果")
if saved.empty:
    st.caption("尚未保存核算结果。")
else:
    st.dataframe(saved[["calculation_id", "created_at", "calculation_name", "recalculated_emission_tco2e", "reported_emission_tco2e", "difference_rate", "calculation_status"]].rename(columns={
        "calculation_id": "结果编号", "created_at": "确认时间", "calculation_name": "核算项目",
        "recalculated_emission_tco2e": "独立复算 tCO₂e", "reported_emission_tco2e": "披露值 tCO₂e",
        "difference_rate": "差异率", "calculation_status": "状态",
    }), hide_index=True, width="stretch")
