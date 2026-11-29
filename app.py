import streamlit as st

from app_ui import apply_editorial_ui
from desktop_privacy import render_online_ai_consent_panel
from project_registry import get_current_project, initialize_projects, load_projects, set_current_project
from workflow_status import current_project_progress


st.set_page_config(page_title="行业 ESG 与碳目标助手", page_icon=":material/eco:", layout="wide")
apply_editorial_ui()
initialize_projects()

projects = load_projects()
project_ids = projects["project_id"].tolist()
active_project = get_current_project()
selected_project = st.sidebar.selectbox(
    "当前项目",
    options=project_ids,
    index=project_ids.index(active_project["project_id"]),
    format_func=lambda project_id: (
        f"{projects.loc[projects['project_id'].eq(project_id), 'project_name'].iloc[0]}"
        f" · {projects.loc[projects['project_id'].eq(project_id), 'industry_name'].iloc[0]}"
    ),
    key="project_selector",
)
if selected_project != active_project["project_id"]:
    set_current_project(selected_project)
    st.rerun()
render_online_ai_consent_panel()
page = st.navigation(
    [
        st.Page("app_pages/workspace.py", title="工作台", icon=":material/dashboard:"),
        st.Page("app_pages/data_ingest.py", title="资料入库", icon=":material/upload_file:"),
        st.Page("app_pages/data_catalog.py", title="数据中心", icon=":material/inventory_2:"),
        st.Page("app_pages/qa.py", title="自由提问", icon=":material/forum:"),
        st.Page("app_pages/builtin_cases.py", title="使用教程", icon=":material/menu_book:"),
        st.Page("app_pages/project_settings.py", title="项目设置", icon=":material/tune:"),
    ],
    position="top",
)

st.title("行业 ESG 与碳目标助手", icon=":material/eco:")
st.caption(
    f"当前项目：{active_project['project_name']}｜{active_project['industry_name']}｜报告年度："
    f"{active_project['report_year'] or '待填写'}。上传资料、人工确认、核算、问答和报告均仅使用当前项目的数据。"
)

progress = current_project_progress(active_project["calculation_ready"] == "True")
with st.container(border=True):
    st.subheader("当前项目进度", anchor=False)
    step_a, step_b, step_c, step_d = st.columns(4)
    step_a.metric("1. 项目", "已就绪")
    step_b.metric("2. 已确认资料", f"{progress['confirmed_metrics']} 条")
    step_c.metric("3. 企业档案", f"{progress['confirmed_profile_fields']} 项")
    if progress["calculation_ready"]:
        step_d.metric("4. 已确认核算", f"{progress['confirmed_calculations']} 项")
    else:
        step_d.metric("4. 行业核算", "待配置")

    if not progress["confirmed_metrics"] and not progress["confirmed_profile_fields"]:
        st.info("下一步：从顶部导航进入“资料入库”，上传一份资料并人工确认候选信息。")
    elif progress["calculation_ready"] and not progress["confirmed_calculations"]:
        st.info("下一步：资料已可用。可进入“工作台 → 核算分析”进行独立复算，或进入“报告生成”制作草稿。")
    else:
        st.success("当前项目已有可用资料。可在“数据中心”检查待补资料，再从“工作台”生成报告草稿。")
page.run()
