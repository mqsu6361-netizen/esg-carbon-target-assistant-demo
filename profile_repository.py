"""Stable import name for enterprise-profile storage and extraction logic.

The Streamlit page is also named ``enterprise_profile.py``.  Loading this
module through an explicit file path prevents Python from confusing the page
script with the root-level data module when pages are embedded or tested.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


_SOURCE_PATH = Path(__file__).resolve().with_name("enterprise_profile.py")
_SPEC = importlib.util.spec_from_file_location("_enterprise_profile_storage", _SOURCE_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError("无法加载企业档案数据模块。")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

PROFILE_WORKBOOK_PATH = _MODULE.PROFILE_WORKBOOK_PATH
confirmed_profile_preview = _MODULE.confirmed_profile_preview
extract_profile_candidates = _MODULE.extract_profile_candidates
load_confirmed_profile_values = _MODULE.load_confirmed_profile_values
load_profile_records = _MODULE.load_profile_records
save_confirmed_profile_candidates = _MODULE.save_confirmed_profile_candidates
save_profile_records = _MODULE.save_profile_records
