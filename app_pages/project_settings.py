import streamlit as st

from project_registry import INDUSTRY_TEMPLATES, create_project, get_current_project, load_projects, set_current_project
from demo_security import is_public_demo


st.header("项目设置")
st.caption("项目是数据隔离单位。切换项目后，资料、企业档案、核算、问答、数据中心与报告都会仅显示该项目的数据。")

current = get_current_project()
st.subheader("当前项目")
left, middle, right = st.columns(3)
left.metric("项目名称", current["project_name"])
middle.metric("行业模板", current["industry_name"])
right.metric("报告年度", current["report_year"] or "待填写")
st.info(current["calculation_note"])

if is_public_demo():
    st.info("公开演示版固定使用虚构的通用制造业项目，已关闭新建项目与项目切换，避免不同访客的数据相互影响。")
    st.subheader("行业模板说明")
    st.dataframe([
        {"行业类型": template["name"], "适用范围": template["summary"], "当前核算能力": template["calculation_note"]}
        for template in INDUSTRY_TEMPLATES.values()
    ], hide_index=True, width="stretch")
    st.stop()

st.subheader("切换项目")
projects = load_projects()
project_ids = projects["project_id"].tolist()
selected = st.selectbox(
    "选择项目",
    project_ids,
    index=project_ids.index(current["project_id"]),
    format_func=lambda project_id: (
        f"{projects.loc[projects['project_id'].eq(project_id), 'project_name'].iloc[0]}"
        f"｜{projects.loc[projects['project_id'].eq(project_id), 'industry_name'].iloc[0]}"
    ),
    key="project_settings_selector",
)
if st.button("切换到所选项目", icon=":material/swap_horiz:", disabled=selected == current["project_id"]):
    set_current_project(selected)
    st.success("已切换项目。")
    st.rerun()

st.subheader("新建项目")
with st.form("create_project_form", clear_on_submit=True):
    name = st.text_input("项目名称", placeholder="例如：某某制造 2025 ESG 披露项目")
    industry_code = st.selectbox(
        "行业类型",
        list(INDUSTRY_TEMPLATES),
        format_func=lambda code: INDUSTRY_TEMPLATES[code]["name"],
    )
    year = st.text_input("报告年度", value="2025")
    description = st.text_area("项目说明（可选）", placeholder="例如：项目边界、拟生成的报告类型或数据来源说明")
    submitted = st.form_submit_button("创建并进入新项目", icon=":material/add:")
if submitted:
    try:
        project = create_project(name, industry_code, year, description)
        st.success(f"已创建并切换到“{project['project_name']}”。现在可开始上传该项目的资料。")
        st.rerun()
    except Exception as error:
        st.error(f"创建项目失败：{error}")

st.subheader("行业模板说明")
template_rows = []
for code, template in INDUSTRY_TEMPLATES.items():
    template_rows.append({
        "行业类型": template["name"],
        "适用范围": template["summary"],
        "当前核算能力": template["calculation_note"],
    })
st.dataframe(template_rows, hide_index=True, width="stretch")
