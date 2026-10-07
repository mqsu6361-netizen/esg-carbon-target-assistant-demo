"""Verified-factor calculation workflow for Scope 1 natural gas and Scope 2 electricity."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from uuid import uuid4

import pandas as pd

from user_workspace import GENERATED_DIR, clean_text, load_confirmed_records


GROUND_TRUTH_PATH = GENERATED_DIR / "共享核算底稿" / "ground_truth_with_natural_gas_evidence.xlsx"
EVIDENCE_PATHS = (
    GENERATED_DIR / "天然气案例" / "evidence_table_natural_gas.xlsx",
    GENERATED_DIR / "外购电力案例" / "evidence_table_electricity.xlsx",
)
CALCULATION_DIR = GENERATED_DIR / "核算分析"
CALCULATION_RESULTS_PATH = CALCULATION_DIR / "confirmed_calculation_results.csv"

RESULT_COLUMNS = [
    "calculation_id", "created_at", "scenario_id", "calculation_name", "emission_source", "scope",
    "activity_value", "activity_unit", "activity_origin", "activity_evidence", "factor_id", "factor_value",
    "factor_unit", "factor_source", "factor_locator", "formula", "recalculated_emission_tco2e",
    "reported_emission_tco2e", "reported_origin", "difference_tco2e", "difference_rate", "calculation_status",
    "conclusion", "missing_evidence", "evidence_ids", "confirmation_status",
    "project_id", "industry_code",
]


def as_number(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(number) else number


def _read_evidence() -> pd.DataFrame:
    frames = [pd.read_excel(path, sheet_name="evidence_table", header=3) for path in EVIDENCE_PATHS if path.exists()]
    if not frames:
        return pd.DataFrame()
    evidence = pd.concat(frames, ignore_index=True).fillna("")
    return evidence.loc[evidence["evidence_id"].map(clean_text).str.fullmatch(r"EV(?:-E)?-\d+", na=False)].copy()


def load_verified_scenarios() -> pd.DataFrame:
    """Load only the two project scenarios with usable, source-linked factors."""
    if not GROUND_TRUTH_PATH.exists():
        raise FileNotFoundError(f"未找到核算底稿：{GROUND_TRUTH_PATH.name}")
    records = pd.read_excel(GROUND_TRUTH_PATH, sheet_name="ground_truth").fillna("")
    factors = pd.read_excel(GROUND_TRUTH_PATH, sheet_name="factor_source_table").fillna("")
    records = records.loc[records["record_id"].isin(["GT-004", "GT-010"])].copy()
    factors = factors.loc[factors["source_record_id"].isin(["GT-004", "GT-010"])].copy()
    merged = records.merge(
        factors,
        left_on="record_id",
        right_on="source_record_id",
        suffixes=("_record", "_factor"),
        how="inner",
    )
    merged = merged.loc[merged["official_factor_tco2e_per_unit_factor"].map(as_number).notna()].copy()
    return merged


def scenario_label(row: pd.Series) -> str:
    return f"{clean_text(row['record_id'])}｜{clean_text(row['emission_source_record'])}｜{clean_text(row['ghg_protocol_mapping'])}"


def compatible_confirmed_activity_records(emission_source: str, activity_unit: str) -> pd.DataFrame:
    """Return confirmed uploaded activity data compatible with a scenario."""
    records = load_confirmed_records()
    if records.empty:
        return records
    normalized_source = clean_text(emission_source)
    normalized_unit = clean_text(activity_unit).lower().replace("³", "3")
    source_match = records["emission_source"].map(clean_text).eq(normalized_source)
    activity_match = records["field_name"].map(clean_text).str.contains("活动数据|消耗量|用量", regex=True, na=False)
    unit_match = records["unit"].map(clean_text).str.lower().str.replace("³", "3", regex=False).eq(normalized_unit)
    result = records.loc[source_match & activity_match & unit_match].copy()
    result["numeric_value"] = result["value"].map(as_number)
    return result.loc[result["numeric_value"].notna()].copy()


def compatible_confirmed_reported_records(emission_source: str) -> pd.DataFrame:
    records = load_confirmed_records()
    if records.empty:
        return records
    source_match = records["emission_source"].map(clean_text).eq(clean_text(emission_source))
    report_match = records["field_name"].map(clean_text).str.contains("报告披露排放|排放量", regex=True, na=False)
    result = records.loc[source_match & report_match].copy()
    result["numeric_value"] = result["value"].map(as_number)
    return result.loc[result["numeric_value"].notna()].copy()


def evidence_for_scenario(record_id: str) -> pd.DataFrame:
    evidence = _read_evidence()
    if evidence.empty:
        return evidence
    return evidence.loc[evidence["record_id"].map(clean_text).eq(clean_text(record_id))].copy()


def calculation_result(
    scenario: pd.Series,
    activity_value: float,
    activity_origin: str,
    activity_evidence: str,
    reported_emission: float | None,
    reported_origin: str,
) -> dict[str, object]:
    """Calculate a result and apply the conservative 5% evidence-aware conclusion rule."""
    factor = as_number(scenario.get("official_factor_tco2e_per_unit_factor"))
    if factor is None:
        raise ValueError("所选因子没有可用于计算的数值。")
    recalculated = activity_value * factor
    difference = None if reported_emission is None else recalculated - reported_emission
    difference_rate = None if reported_emission in (None, 0) else difference / reported_emission
    evidence = evidence_for_scenario(clean_text(scenario["record_id"]))
    missing = evidence.loc[evidence["evidence_status"].map(clean_text).eq("待补"), "original_text"].map(clean_text).tolist() if not evidence.empty else []

    if reported_emission is None:
        status = "待补企业披露值"
        conclusion = "已完成独立复算；尚未选择企业披露排放量，因此暂不能进行差异判断。"
    elif difference_rate is not None and abs(difference_rate) <= 0.05:
        status = "独立复算通过"
        conclusion = "独立复算与企业披露值的差异率不高于 5%。该结论仅说明当前活动数据、因子与边界下的复算结果可比，不构成审计或鉴证结论。"
    elif missing:
        status = "待补企业原始证据"
        conclusion = "独立复算差异超过 5%，且当前仍缺少影响企业实际口径的原始证据；系统不据此判定企业核算错误。"
    else:
        status = "差异待核验"
        conclusion = "独立复算差异超过 5%，请核对活动数据、单位换算、组织边界与企业实际因子。"

    source_name = clean_text(scenario.get("parameter_source"))
    locator = clean_text(scenario.get("source_locator"))
    record_id = clean_text(scenario["record_id"])
    evidence_ids = evidence["evidence_id"].map(clean_text).tolist() if not evidence.empty else []
    return {
        "scenario_id": record_id,
        "calculation_name": f"{clean_text(scenario['emission_source_record'])}独立复算",
        "emission_source": clean_text(scenario["emission_source_record"]),
        "scope": clean_text(scenario["ghg_protocol_mapping"]),
        "activity_value": activity_value,
        "activity_unit": clean_text(scenario["activity_unit_record"]),
        "activity_origin": activity_origin,
        "activity_evidence": activity_evidence,
        "factor_id": clean_text(scenario["source_factor_id"]),
        "factor_value": factor,
        "factor_unit": clean_text(scenario["factor_unit_factor"]),
        "factor_source": source_name,
        "factor_locator": locator,
        "formula": f"活动数据 × 排放因子 = {activity_value:,.6g} {clean_text(scenario['activity_unit_record'])} × {factor:.10g} {clean_text(scenario['factor_unit_factor'])}",
        "recalculated_emission_tco2e": recalculated,
        "reported_emission_tco2e": reported_emission if reported_emission is not None else "",
        "reported_origin": reported_origin,
        "difference_tco2e": difference if difference is not None else "",
        "difference_rate": difference_rate if difference_rate is not None else "",
        "calculation_status": status,
        "conclusion": conclusion,
        "missing_evidence": "；".join(missing),
        "evidence_ids": "；".join(evidence_ids),
    }


def save_confirmed_calculation(result: dict[str, object]) -> Path:
    """Persist a human-acknowledged independent calculation for Q&A and reports."""
    CALCULATION_DIR.mkdir(parents=True, exist_ok=True)
    row = {column: "" for column in RESULT_COLUMNS}
    row.update(result)
    row["calculation_id"] = f"CALC-{datetime.now():%Y%m%d%H%M%S}-{uuid4().hex[:5].upper()}"
    row["created_at"] = datetime.now().isoformat(timespec="seconds")
    row["confirmation_status"] = "已确认"
    from project_registry import get_current_project
    project = get_current_project()
    row["project_id"] = project["project_id"]
    row["industry_code"] = project["industry_code"]
    frame = pd.DataFrame([row], columns=RESULT_COLUMNS)
    frame.to_csv(
        CALCULATION_RESULTS_PATH,
        mode="a",
        index=False,
        header=not CALCULATION_RESULTS_PATH.exists(),
        encoding="utf-8-sig",
    )
    return CALCULATION_RESULTS_PATH


def load_confirmed_calculations() -> pd.DataFrame:
    if not CALCULATION_RESULTS_PATH.exists():
        return pd.DataFrame(columns=RESULT_COLUMNS)
    results = pd.read_csv(CALCULATION_RESULTS_PATH, encoding="utf-8-sig").fillna("")
    for column in RESULT_COLUMNS:
        if column not in results.columns:
            results[column] = ""
    from project_registry import current_project_id
    return results.loc[
        results["confirmation_status"].map(clean_text).eq("已确认")
        & results["project_id"].map(clean_text).eq(current_project_id())
    ].reindex(columns=RESULT_COLUMNS).copy()
