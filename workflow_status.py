"""Small, local-only workflow summary for the Streamlit entry points."""

from __future__ import annotations

import pandas as pd

from calculation_engine import load_confirmed_calculations
from enterprise_profile import load_profile_records
from user_workspace import clean_text, load_confirmed_records


def current_project_progress(calculation_ready: bool) -> dict[str, int | bool]:
    """Return counts for the active project without reading original file contents."""
    records = load_confirmed_records()
    profile_records = load_profile_records()
    confirmed_profile = profile_records.loc[
        profile_records["confirmation_status"].map(clean_text).eq("已确认")
        & profile_records["value"].map(clean_text).ne("")
    ]
    calculations = load_confirmed_calculations()
    return {
        "confirmed_metrics": int(len(records)),
        "confirmed_profile_fields": int(len(confirmed_profile)),
        "confirmed_calculations": int(len(calculations)),
        "calculation_ready": calculation_ready,
    }
