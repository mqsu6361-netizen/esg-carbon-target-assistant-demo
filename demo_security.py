"""Public-demo safeguards shared by the public Streamlit entry point and pages."""

from __future__ import annotations

import os

import streamlit as st


def is_public_demo() -> bool:
    return os.getenv("ESG_APP_MODE", "local").strip().lower() == "public_demo"


def public_demo_notice() -> None:
    if is_public_demo():
        st.warning(
            "公开演示环境：仅展示虚构的示例制造企业数据。请勿上传真实企业资料、个人信息、"
            "合同、台账或其他敏感内容；所有分析结果均须由具备业务资质的人员人工复核。",
            icon=":material/privacy_tip:",
        )


def require_public_demo_login() -> None:
    """Require real OIDC sign-in only for the cloud/public entry point."""
    if not is_public_demo():
        return
    try:
        configured = "auth" in st.secrets
    except Exception:
        configured = False
    if not configured:
        st.error("公开演示版尚未配置 OIDC 登录。请在部署平台的 Secrets 中按 secrets.example.toml 填写 [auth] 配置。")
        st.stop()
    if not st.user.is_logged_in:
        st.title("行业 ESG 与碳目标助手 · 公开演示")
        st.caption("本演示仅含虚构数据。登录后可体验资料检索、披露检查、问答和报告预览。")
        if st.button("使用已配置的账户登录", icon=":material/login:"):
            st.login("google")
        st.stop()
    with st.sidebar:
        st.caption(f"已登录：{getattr(st.user, 'name', '') or getattr(st.user, 'email', '访客')}")
        if st.button("退出登录", icon=":material/logout:"):
            st.logout()
