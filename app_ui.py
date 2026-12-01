"""Small, local-only editorial UI treatment for the Streamlit application."""

from __future__ import annotations

import streamlit as st


EDITORIAL_CSS = """
<style>
/* Editorial baseline: white paper, restrained rules, and ink-like headings. */
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {
  background: #FFFFFF;
}
[data-testid="stHeader"] {
  border-bottom: 1px solid #E2E8F0;
}
.block-container {
  max-width: 1280px;
  padding-top: 1.5rem;
  padding-bottom: 3rem;
}
@media (max-width: 768px) {
  .block-container { padding-left: 1rem; padding-right: 1rem; }
}
h1, h2, h3 {
  color: #16243A;
  letter-spacing: -0.015em;
}
h1 {
  font-weight: 700;
}
h2, h3 { margin-top: 0.5rem; }
[data-testid="stTabs"] button {
  font-weight: 600;
}
[data-testid="stCaptionContainer"] {
  color: #64748B;
}
[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: #DCE3EC;
  border-radius: 6px;
  box-shadow: none;
}
[data-testid="stDataFrame"] {
  border-color: #DCE3EC;
}
button[kind="secondary"] {
  border-color: #CBD5E1;
  color: #334155;
  background: #FFFFFF;
}
button[kind="secondary"]:hover {
  border-color: #64748B;
  color: #16243A;
  background: #F8FAFC;
}

/* Different workflow actions use distinct, semantic accents. */
.st-key-upload_start_extract button, .st-key-profile_start_extract button {
  background: #EFF6FF !important;
  border-color: #2563EB !important;
  color: #1D4ED8 !important;
}
.st-key-upload_confirm button, .st-key-profile_confirm_candidates button {
  background: #ECFDF5 !important;
  border-color: #059669 !important;
  color: #047857 !important;
}
.st-key-report_foundation_save button, .st-key-enterprise_profile_save button {
  background: #F5F3FF !important;
  border-color: #7C3AED !important;
  color: #6D28D9 !important;
}
.st-key-workbench_generate button {
  background: #123B5D !important;
  border-color: #123B5D !important;
  color: #FFFFFF !important;
}
.st-key-workbench_release_package button {
  background: #FFF7ED !important;
  border-color: #EA580C !important;
  color: #C2410C !important;
}
.st-key-clear_qa_history button {
  background: #FFF1F2 !important;
  border-color: #E11D48 !important;
  color: #BE123C !important;
}

/* Section switches remain light, while each choice receives its own cue. */
.st-key-workspace_mode button:first-child {
  color: #0F766E;
  border-color: #99F6E4;
}
.st-key-workspace_mode button:last-child {
  color: #5B21B6;
  border-color: #DDD6FE;
}
.st-key-data_ingest_mode button:first-child {
  color: #1D4ED8;
  border-color: #BFDBFE;
}
.st-key-data_ingest_mode button:last-child {
  color: #B45309;
  border-color: #FDE68A;
}
</style>
"""


def apply_editorial_ui() -> None:
    """Apply static, trusted CSS only; no user data is inserted into markup."""
    st.html(EDITORIAL_CSS)
