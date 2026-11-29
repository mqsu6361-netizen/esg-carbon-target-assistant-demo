"""Cloud/public entry point. It never reads the local professional workspace."""

import os

os.environ["ESG_APP_MODE"] = "public_demo"

import streamlit as st
from app_ui import apply_editorial_ui

from demo_security import public_demo_notice, require_public_demo_login
from demo_seed import initialize_public_demo_data
from project_registry import get_current_project, initialize_projects


st.set_page_config(page_title="行业 ESG 与碳目标助手 · 公开演示", page_icon=":material/eco:", layout="wide")
apply_editorial_ui()
st.sidebar.caption("访客演示 · 仅含虚构资料")
initialize_projects()
initialize_public_demo_data()
project = get_current_project()

page = st.navigation(
    [
        st.Page("app_pages/workspace.py", title="工作台", icon=":material/dashboard:"),
        st.Page("app_pages/data_ingest.py", title="演示资料", icon=":material/folder_open:"),
        st.Page("app_pages/data_catalog.py", title="数据中心", icon=":material/inventory_2:"),
        st.Page("app_pages/qa.py", title="自由提问", icon=":material/forum:"),
        st.Page("app_pages/builtin_cases.py", title="使用教程", icon=":material/menu_book:"),
        st.Page("app_pages/project_settings.py", title="演示说明", icon=":material/info:"),
    ],
    position="top",
)
st.title("行业 ESG 与碳目标助手 · 公开演示", icon=":material/eco:")
st.caption(f"当前演示项目：{project['project_name']}｜{project['industry_name']}｜仅含虚构资料。")
public_demo_notice()
page.run()
