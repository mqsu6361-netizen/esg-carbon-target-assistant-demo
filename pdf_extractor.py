from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from typing import Any

import pandas as pd

from document_reader import read_document_text


CANDIDATE_COLUMNS = [
    "candidate_id", "source_file_name", "source_file_hash", "company", "year", "page",
    "esg_topic", "emission_source", "field_name", "value", "unit", "scope", "original_text",
    "extraction_method", "confidence", "confirmation_status",
]


def clean_text(value: object) -> str:
    return "" if value is None else str(value).strip()


def file_hash(file_bytes: bytes) -> str:
    return sha256(file_bytes).hexdigest()[:16]


def text_excerpt(text: str, start: int, end: int, radius: int = 120) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    return re.sub(r"\s+", " ", text[left:right]).strip()


def infer_scope(excerpt: str, emission_source: str, source_number: int | None = None) -> str:
    normalized = excerpt.lower().replace(" ", "")
    if "scope4" in normalized or "范围4" in normalized or "上游排放" in normalized:
        return "Scope 4"
    if "scope2" in normalized or "范围2" in normalized or emission_source == "外购电力":
        return "Scope 2"
    if "scope1" in normalized or "范围1" in normalized:
        return "Scope 1"
    if emission_source == "天然气":
        # 表格型 PDF 常将 Scope 4 表头与编号 021 及之后的条目分隔很远。
        # 无法可靠读取表头时，宁可留给人工确认，也不能误标为 Scope 1。
        return "Scope 1" if source_number is not None and source_number < 21 else "待人工确认"
    return "待人工确认"


def infer_company(all_text: str) -> str:
    for name in ("创新新材", "创新集团", "山东创源"):
        if name in all_text:
            return name
    return "待人工填写"


def infer_year(all_text: str) -> str:
    years = re.findall(r"20(?:1\d|2\d|3\d)", all_text)
    return years[0] if years else "待人工填写"


def extract_candidates(file_bytes: bytes, document_name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Extract auditable candidate facts from a supported local document."""
    page_texts, reader_metadata = read_document_text(file_bytes, document_name)
    all_text = "\n".join(text for _, text in page_texts)
    document_hash = file_hash(file_bytes)
    company = infer_company(all_text)
    year = infer_year(all_text)
    definitions = [
        # Carbon-accounting candidates remain separate, so that a user can map them into a calculation case.
        ("碳核算", "天然气", "活动数据", r"天然气[^\n。；]{0,120}?([0-9][0-9,]*(?:\.\d+)?)\s*(m³|m3|Nm³|Nm3|立方米)"),
        ("碳核算", "外购电力", "活动数据", r"(?:外购电力|购入电力)[^\n。；]{0,120}?([0-9][0-9,]*(?:\.\d+)?)\s*(kWh|千瓦时)"),
        ("碳核算", "天然气", "报告披露排放量", r"天然气[^\n。；]{0,160}?([0-9][0-9,]*(?:\.\d+)?)\s*(tCO₂e|tCO2e|吨CO₂e|吨CO2e)"),
        ("碳核算", "外购电力", "报告披露排放量", r"(?:外购电力|购入电力)[^\n。；]{0,160}?([0-9][0-9,]*(?:\.\d+)?)\s*(tCO₂e|tCO2e|吨CO₂e|吨CO2e)"),
        # ESG indicators are intentionally extracted as candidates only. The user must confirm the number,
        # unit, page and topic before the item becomes searchable or can be used in a report.
        ("环境 E", "温室气体", "温室气体排放总量", r"温室气体总排放总量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨二氧化碳当量|tCO₂e|tCO2e)"),
        ("环境 E", "温室气体", "范围一温室气体排放", r"(?:范围一|范围1|Scope\s*1)[^\n]{0,40}?([0-9][0-9,]*(?:\.\d+)?)\s*(吨二氧化碳当量|tCO₂e|tCO2e)"),
        ("环境 E", "温室气体", "范围二温室气体排放", r"(?:范围二|范围2|Scope\s*2)[^\n]{0,40}?([0-9][0-9,]*(?:\.\d+)?)\s*(吨二氧化碳当量|tCO₂e|tCO2e)"),
        ("环境 E", "能源", "能源消耗总量", r"能源消耗总量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨标煤|tce)"),
        ("环境 E", "水资源", "总取水量", r"总取水量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("环境 E", "废水", "工业废水达标排放总量", r"工业废水达标排放总量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("环境 E", "大气污染物", "SOx排放量", r"(?:硫氧化物\s*SOx|SOx)排放量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("环境 E", "大气污染物", "NOx排放量", r"(?:氮氧化物\s*NOx|NOx)排放量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("环境 E", "废弃物", "有害废弃物产生总量", r"有害废弃物产生总量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("环境 E", "废弃物", "一般工业固废产生总量", r"一般工业固体废弃物产生总量\s*([0-9][0-9,]*(?:\.\d+)?)\s*(吨|t)"),
        ("社会 S", "雇佣", "员工总人数", r"员工总人数\s*([0-9][0-9,]*(?:\.\d+)?)\s*(人|名)"),
        ("社会 S", "培训", "培训覆盖率", r"培训覆盖率\s*([0-9][0-9,]*(?:\.\d+)?)\s*(%|％)"),
        ("社会 S", "培训", "员工培训总时长", r"员工培训总时长\s*([0-9][0-9,]*(?:\.\d+)?)\s*(小时|h)"),
        ("社会 S", "职业健康与安全", "因工损失工作时间", r"因工损失工作时间\s*([0-9][0-9,]*(?:\.\d+)?)\s*(天|日)"),
        ("社会 S", "职业健康与安全", "工伤死亡人数", r"工伤死亡人数[^\n]{0,30}?([0-9][0-9,]*(?:\.\d+)?)\s*(人|名)"),
        ("社会 S", "研发", "研发投入总额", r"研发投入总额\s*([0-9][0-9,]*(?:\.\d+)?)\s*(万元|元)"),
        ("管治 G", "供应链", "供应商总数", r"供应商总数[^\n]{0,30}?([0-9][0-9,]*(?:\.\d+)?)\s*(个|家)"),
        ("管治 G", "供应链", "通过现场评估的供应商", r"通过现场评估的供应商总数\s*([0-9][0-9,]*(?:\.\d+)?)\s*(个|家)"),
        ("管治 G", "商业道德", "已审结贪污诉讼案件", r"贪污诉讼案件数目\s*([0-9][0-9,]*(?:\.\d+)?)\s*(宗|件)"),
    ]
    # ESG tables commonly put "indicator unit value" on one line. Use a line parser for those
    # tables: the terminal number is the disclosed value and the unit is explicit in this mapping.
    # This avoids accidentally treating footnote numbers as the reported value.
    esg_line_definitions = [
        ("环境 E", "温室气体", "温室气体排放总量", "温室气体总排放总量", "tCO₂e"),
        ("环境 E", "温室气体", "范围一温室气体排放", "温室气体直接排放量", "tCO₂e"),
        ("环境 E", "温室气体", "范围二温室气体排放", "温室气体间接排放量", "tCO₂e"),
        ("环境 E", "能源", "能源消耗总量", "能源消耗总量", "tce"),
        ("环境 E", "能源", "天然气消耗量", "天然气", "m³"),
        ("环境 E", "能源", "外购电力", "外购电力", "kWh"),
        ("环境 E", "水资源", "总取水量", "总取水量", "t"),
        ("环境 E", "废水", "工业废水达标排放总量", "工业废水达标排放总量", "t"),
        ("环境 E", "大气污染物", "SOx排放量", "硫氧化物SOx排放量", "t"),
        ("环境 E", "大气污染物", "NOx排放量", "氮氧化物NOx排放量", "t"),
        ("环境 E", "大气污染物", "颗粒物排放量", "颗粒物排放量", "t"),
        ("环境 E", "废弃物", "有害废弃物产生总量", "有害废弃物产生总量", "t"),
        ("环境 E", "废弃物", "一般工业固废产生总量", "一般工业固体废弃物产生总量", "t"),
        ("社会 S", "雇佣", "员工总人数", "员工总人数", "人"),
        ("社会 S", "培训", "培训覆盖率", "培训覆盖率", "%"),
        ("社会 S", "培训", "员工培训总时长", "员工培训总时长", "小时"),
        ("社会 S", "职业健康与安全", "因工损失工作时间", "因工损失工作时间", "天"),
        ("社会 S", "职业健康与安全", "工伤死亡人数", "工伤死亡人数", "人"),
        ("社会 S", "研发", "研发投入总额", "研发投入总额", "万元"),
        ("管治 G", "供应链", "供应商总数", "供应商总数", "个"),
        ("管治 G", "供应链", "通过现场评估的供应商", "通过现场评估的供应商总数", "个"),
        ("管治 G", "商业道德", "已审结贪污诉讼案件", "贪污诉讼案件数目", "宗"),
    ]
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str, int, str, str]] = set()
    for page_number, text in page_texts:
        for esg_topic, emission_source, field_name, pattern in definitions:
            if esg_topic != "碳核算":
                # ESG table rows are parsed below with exact line labels, avoiding footnote capture.
                continue
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                value = match.group(1).replace(",", "")
                raw_unit = match.group(2).lower()
                unit = {"m3": "m³", "nm3": "Nm³", "kwh": "kWh", "千瓦时": "kWh"}.get(raw_unit, match.group(2))
                excerpt = text_excerpt(text, match.start(), match.end())
                line_start = text.rfind("\n", 0, match.start()) + 1
                line_end = text.find("\n", match.end())
                source_line = text[line_start: line_end if line_end != -1 else len(text)]
                source_number_match = re.match(r"\s*(\d{3})\b", source_line)
                source_number = int(source_number_match.group(1)) if source_number_match else None
                dedupe_key = (emission_source, field_name, page_number, value, unit)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                rows.append({
                    "candidate_id": "",
                    "source_file_name": document_name,
                    "source_file_hash": document_hash,
                    "company": company,
                    "year": year,
                    "page": str(page_number),
                    "esg_topic": esg_topic,
                    "emission_source": emission_source,
                    "field_name": field_name,
                    "value": value,
                    "unit": unit,
                    "scope": infer_scope(excerpt, emission_source, source_number),
                    "original_text": excerpt,
                    "extraction_method": reader_metadata["extraction_method"],
                    "confidence": "中",
                    "confirmation_status": "待人工确认",
                })
        for esg_topic, emission_source, field_name, label, unit in esg_line_definitions:
            for line in text.splitlines():
                compact_line = re.sub(r"\s+", "", line).lstrip("•·-")
                if not compact_line.startswith(label):
                    continue
                value_match = re.search(r"([0-9][0-9,]*(?:\.\d+)?)\s*$", line)
                if value_match is None:
                    continue
                value = value_match.group(1).replace(",", "")
                dedupe_key = (emission_source, field_name, page_number, value, unit)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                rows.append({
                    "candidate_id": "",
                    "source_file_name": document_name,
                    "source_file_hash": document_hash,
                    "company": company,
                    "year": year,
                    "page": str(page_number),
                    "esg_topic": esg_topic,
                    "emission_source": emission_source,
                    "field_name": field_name,
                    "value": value,
                    "unit": unit,
                    "scope": infer_scope(line, emission_source),
                    "original_text": line.strip(),
                    "extraction_method": reader_metadata["extraction_method"],
                    "confidence": "高",
                    "confirmation_status": "待人工确认",
                })
        # Excel/CSV table rows often retain their header labels, e.g.
        # “指标：外购电力 | 数值：1200 | 单位：kWh”.  Treat these as
        # candidates too, while retaining the row location for review.
        for esg_topic, emission_source, field_name, label, default_unit in esg_line_definitions:
            for line in text.splitlines():
                if label not in line:
                    continue
                value_match = re.search(r"(?:数值|value)\s*[:：]\s*([0-9][0-9,]*(?:\.\d+)?)", line, flags=re.IGNORECASE)
                unit_match = re.search(r"(?:单位|unit)\s*[:：]\s*([^|｜\n]+)", line, flags=re.IGNORECASE)
                if value_match is None:
                    continue
                value = value_match.group(1).replace(",", "")
                unit = unit_match.group(1).strip() if unit_match else default_unit
                dedupe_key = (emission_source, field_name, page_number, value, unit)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                rows.append({
                    "candidate_id": "",
                    "source_file_name": document_name,
                    "source_file_hash": document_hash,
                    "company": company,
                    "year": year,
                    "page": str(page_number),
                    "esg_topic": esg_topic,
                    "emission_source": emission_source,
                    "field_name": field_name,
                    "value": value,
                    "unit": unit,
                    "scope": infer_scope(line, emission_source),
                    "original_text": line.strip(),
                    "extraction_method": reader_metadata["extraction_method"],
                    "confidence": "高",
                    "confirmation_status": "待人工确认",
                })
    for index, row in enumerate(rows, start=1):
        row["candidate_id"] = f"UP-{document_hash[:6]}-{index:03d}"
    candidates = pd.DataFrame(rows, columns=CANDIDATE_COLUMNS)
    metadata = {
        "document_name": document_name,
        "source_file_hash": document_hash,
        "page_count": reader_metadata["page_count"],
        "text_page_count": reader_metadata["text_page_count"],
        "document_type": reader_metadata["document_type"],
        "company": company,
        "year": year,
    }
    return candidates, metadata


def save_confirmed_candidates(
    candidates: pd.DataFrame,
    file_bytes: bytes,
    document_name: str,
    output_dir: Path,
) -> tuple[Path, Path, int]:
    """Persist only user-confirmed rows, with the original PDF retained for evidence traceability."""
    required_columns = set(CANDIDATE_COLUMNS)
    missing = required_columns.difference(candidates.columns)
    if missing:
        raise ValueError(f"候选表缺少字段：{'、'.join(sorted(missing))}")
    confirmed = candidates.loc[candidates["confirmation_status"].map(clean_text).eq("已确认")].copy()
    if confirmed.empty:
        raise ValueError("请至少将一条候选记录标记为“已确认”后再入库。")
    output_dir.mkdir(parents=True, exist_ok=True)
    source_dir = output_dir / "原始上传"
    source_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(document_name).suffix.lower() or ".pdf"
    source_hash = clean_text(confirmed.iloc[0]["source_file_hash"])
    source_path = source_dir / f"{source_hash}{suffix}"
    if not source_path.exists():
        source_path.write_bytes(file_bytes)
    confirmed["confirmation_status"] = "已确认"
    confirmed["confirmed_at"] = datetime.now().isoformat(timespec="seconds")
    confirmed["original_pdf_path"] = str(source_path)
    from project_registry import get_current_project
    project = get_current_project()
    confirmed["project_id"] = project["project_id"]
    confirmed["industry_code"] = project["industry_code"]
    confirmed_path = output_dir / "confirmed_extraction_records.csv"
    write_header = not confirmed_path.exists()
    confirmed.to_csv(confirmed_path, mode="a", index=False, header=write_header, encoding="utf-8-sig")
    return confirmed_path, source_path, len(confirmed)
