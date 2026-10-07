import streamlit as st

from project_registry import get_current_project, initialize_projects, load_projects, set_current_project


st.set_page_config(page_title="行业 ESG 与碳目标助手", page_icon=":material/eco:", layout="wide")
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
page.run()
