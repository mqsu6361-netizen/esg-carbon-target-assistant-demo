"""Evidence-preserving KPI and chart helpers for local ESG reports."""

from __future__ import annotations

from io import BytesIO
import re

import matplotlib.pyplot as plt
import pandas as pd

from user_workspace import clean_text


def _number(value: object) -> float | None:
    text = clean_text(value).replace(",", "")
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text):
        return None
    return float(text)


def _scope_label(*values: object) -> str:
    text = " ".join(clean_text(value).lower() for value in values)
    if any(token in text for token in ("scope 1", "范围一", "范围 1", "直接排放")):
        return "Scope 1"
    if any(token in text for token in ("scope 2", "范围二", "范围 2", "外购电力")):
        return "Scope 2"
    if any(token in text for token in ("scope 3", "范围三", "范围 3")):
        return "Scope 3"
    return ""


def scope_emission_data(records: pd.DataFrame, calculation_results: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return scope values only when they are numeric and comparably expressed."""
    rows: list[dict[str, object]] = []
    records = records.copy() if records is not None else pd.DataFrame()
    for row in records.itertuples(index=False):
        label = _scope_label(getattr(row, "scope", ""), getattr(row, "field_name", ""), getattr(row, "esg_topic", ""))
        unit = clean_text(getattr(row, "unit", ""))
        value = _number(getattr(row, "value", ""))
        if label and value is not None and unit.lower().replace("₂", "2") in {"tco2e", "吨co2e", "吨二氧化碳当量"}:
            rows.append({"范围": label, "排放量（tCO₂e）": value, "来源": "已确认披露指标"})
    calculations = calculation_results.copy() if calculation_results is not None else pd.DataFrame()
    if not calculations.empty:
        for row in calculations.itertuples(index=False):
            label = _scope_label(getattr(row, "scope", ""), getattr(row, "calculation_name", ""))
            value = _number(getattr(row, "recalculated_emission_tco2e", ""))
            if label and value is not None:
                rows.append({"范围": label, "排放量（tCO₂e）": value, "来源": "独立复算"})
    if not rows:
        return pd.DataFrame(columns=["范围", "排放量（tCO₂e）", "来源"])
    frame = pd.DataFrame(rows)
    # Keep the first confirmed disclosure for each scope; use a calculation only
    # if no disclosed value exists. This avoids combining different boundaries.
    frame["优先级"] = frame["来源"].eq("已确认披露指标").map({True: 0, False: 1})
    frame = frame.sort_values(["范围", "优先级"]).drop_duplicates("范围", keep="first")
    order = {"Scope 1": 1, "Scope 2": 2, "Scope 3": 3}
    return frame.assign(_order=frame["范围"].map(order)).sort_values("_order").drop(columns=["优先级", "_order"])


def scope_emission_chart_png(records: pd.DataFrame, calculation_results: pd.DataFrame | None = None) -> BytesIO | None:
    data = scope_emission_data(records, calculation_results)
    if len(data) < 2:
        return None
    figure, axis = plt.subplots(figsize=(6.5, 3.4), dpi=180)
    colors = ["#17324D", "#0F766E", "#B45309"][: len(data)]
    bars = axis.bar(data["范围"], data["排放量（tCO₂e）"], color=colors)
    axis.set_title("GHG emissions by scope", fontsize=12, weight="bold")
    axis.set_ylabel("tCO₂e")
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", alpha=0.18)
    for bar, value in zip(bars, data["排放量（tCO₂e）"]):
        axis.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{value:,.0f}", ha="center", va="bottom", fontsize=8)
    figure.tight_layout()
    output = BytesIO()
    figure.savefig(output, format="png", bbox_inches="tight", facecolor="white")
    plt.close(figure)
    output.seek(0)
    return output


def key_performance_table(records: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    """Create a compact, readable KPI table without mixing values or units."""
    records = records.copy() if records is not None else pd.DataFrame()
    if records.empty:
        return pd.DataFrame(columns=["主题", "指标", "本期数据", "单位"])
    for column in ("esg_topic", "field_name", "value", "unit"):
        if column not in records.columns:
            records[column] = ""
        records[column] = records[column].map(clean_text)
    priority_terms = ("温室气体", "范围一", "范围二", "能源", "取水", "废弃", "员工", "培训", "安全", "供应商", "治理")
    records["_priority"] = records["field_name"].map(
        lambda value: sum(term.lower() in value.lower() for term in priority_terms)
    )
    ordered = records.sort_values(["_priority", "field_name"], ascending=[False, True]).drop_duplicates("field_name")
    return ordered.head(limit)[["esg_topic", "field_name", "value", "unit"]].rename(columns={
        "esg_topic": "主题", "field_name": "指标", "value": "本期数据", "unit": "单位",
    })
