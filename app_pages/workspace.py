"""One clean entry point for calculation and reporting work."""

from pathlib import Path
import runpy

import streamlit as st


st.header("工作台")
st.caption("在同一入口完成独立核算、差异解释与可追溯报告生成。")
mode = st.segmented_control(
    "工作模式",
    options=["核算分析", "报告生成"],
    default="核算分析",
    key="workspace_mode",
)

page_name = "calculation.py" if mode == "核算分析" else "workbench.py"
st.session_state["embed_workspace"] = True
try:
    runpy.run_path(str(Path(__file__).resolve().parent / page_name))
finally:
    st.session_state["embed_workspace"] = False
