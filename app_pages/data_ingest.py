"""One clean entry point for metric documents and enterprise-profile documents."""

from pathlib import Path
import runpy

import streamlit as st


st.header("资料入库")
st.caption("上传资料、提取候选信息、人工确认后入库。企业档案与 ESG/碳指标分别管理，使用相同的可追溯流程。")
mode = st.segmented_control(
    "资料类型",
    options=["ESG/碳指标资料", "企业档案资料"],
    default="ESG/碳指标资料",
    key="data_ingest_mode",
)

page_name = "upload.py" if mode == "ESG/碳指标资料" else "enterprise_profile.py"
st.session_state["embed_data_ingest"] = True
try:
    runpy.run_path(str(Path(__file__).resolve().parent / page_name))
finally:
    st.session_state["embed_data_ingest"] = False
