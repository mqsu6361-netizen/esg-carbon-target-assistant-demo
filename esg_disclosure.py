"""Shared ESG disclosure checklist for the local confirmed-data MVP."""

from __future__ import annotations

import re

import pandas as pd

from user_workspace import clean_text


BASE_DISCLOSURE_ITEMS = [
    {"chapter": "企业概况", "code": "BASE-01", "item": "企业名称", "keywords": ("企业全称", "公司名称", "企业名称"), "need": "企业全称", "suggestion": "上传年报、ESG 报告或企业介绍并确认“企业全称”。"},
    {"chapter": "企业概况", "code": "BASE-02", "item": "主营业务与产品", "keywords": ("主营业务", "主要产品", "核心业务"), "need": "主营业务或主要产品", "suggestion": "补充企业介绍、年报或官网资料中的主营业务和主要产品。"},
    {"chapter": "企业概况", "code": "BASE-03", "item": "报告期间与边界", "keywords": ("报告期间", "报告年度", "披露边界", "报告边界", "经营范围"), "need": "报告年度、组织/经营边界", "suggestion": "在企业档案中确认报告期间、组织边界或主要经营范围。"},
    {"chapter": "环境绩效", "code": "ENV-01", "item": "温室气体排放总量", "keywords": ("温室气体排放总量", "碳排放总量", "温室气体排放"), "need": "温室气体排放总量（tCO₂e）", "suggestion": "上传温室气体排放报告或 ESG 报告对应页并确认。"},
    {"chapter": "环境绩效", "code": "ENV-02", "item": "范围一温室气体排放", "keywords": ("范围一", "scope 1", "直接排放"), "need": "Scope 1 排放量及边界", "suggestion": "补充 Scope 1 披露值及天然气等燃料活动数据、因子来源。"},
    {"chapter": "环境绩效", "code": "ENV-03", "item": "范围二温室气体排放", "keywords": ("范围二", "scope 2", "外购电力"), "need": "Scope 2 排放量或外购电力", "suggestion": "补充外购电力活动数据、适用电网排放因子及 Scope 2 披露值。"},
    {"chapter": "环境绩效", "code": "ENV-04", "item": "能源消耗", "keywords": ("能源消耗", "天然气消耗", "外购电力", "综合能源"), "need": "能源总量或主要能源活动数据", "suggestion": "补充能源台账、结算单或 ESG 报告中的能源消耗数据。"},
    {"chapter": "环境绩效", "code": "ENV-05", "item": "水资源与废水", "keywords": ("取水", "水资源", "废水"), "need": "取水量、耗水量或废水排放", "suggestion": "补充水资源/废水指标及其报告期间、单位。"},
    {"chapter": "环境绩效", "code": "ENV-06", "item": "废弃物管理", "keywords": ("废弃物", "固废", "危废", "危险废物"), "need": "一般工业固废或危险废物数据", "suggestion": "补充废弃物产生、处置或资源化利用数据。"},
    {"chapter": "环境绩效", "code": "ENV-07", "item": "大气污染物", "keywords": ("sox", "nox", "颗粒物", "voc", "大气污染物"), "need": "主要大气污染物排放数据", "suggestion": "补充 SOx、NOx、颗粒物、VOC 等适用污染物数据。"},
    {"chapter": "社会绩效", "code": "SOC-01", "item": "员工与雇佣", "keywords": ("员工总人数", "雇员", "员工人数"), "need": "员工总人数或雇佣数据", "suggestion": "补充员工总数、雇佣结构等人力资源数据。"},
    {"chapter": "社会绩效", "code": "SOC-02", "item": "员工培训", "keywords": ("培训覆盖率", "培训总时长", "员工培训"), "need": "培训覆盖率或培训时长", "suggestion": "补充培训覆盖率、总时长及统计口径。"},
    {"chapter": "社会绩效", "code": "SOC-03", "item": "职业健康与安全", "keywords": ("工伤", "损失工作时间", "职业健康", "安全"), "need": "工伤、死亡或损失工时等安全数据", "suggestion": "补充职业健康安全统计数据和计算口径。"},
    {"chapter": "管治与供应链", "code": "GOV-01", "item": "ESG 治理架构", "keywords": ("esg治理", "治理架构", "董事会", "执行部门"), "need": "ESG 治理架构或职责", "suggestion": "上传治理制度、ESG 报告或企业介绍并确认相关字段。"},
    {"chapter": "管治与供应链", "code": "GOV-02", "item": "供应链管理", "keywords": ("供应商", "供应链", "现场评估"), "need": "供应商数量或供应链评估数据", "suggestion": "补充供应商管理、现场评估或供应链 ESG 数据。"},
]

INDUSTRY_DISCLOSURE_ITEMS = {
    "aluminum": [
        {"chapter": "行业环境绩效", "code": "ALU-01", "item": "再生材料与循环利用", "keywords": ("再生铝", "回收铝", "循环利用"), "need": "再生材料使用或资源化利用数据", "suggestion": "补充再生铝使用量、占比或废铝回收利用数据。"},
        {"chapter": "行业环境绩效", "code": "ALU-02", "item": "铝加工产品与工艺", "keywords": ("铝型材", "铝加工", "铝合金"), "need": "主要产品、工艺或生产范围", "suggestion": "补充铝加工主要产品、生产工艺或产能边界。"},
    ],
    "steel_cement": [
        {"chapter": "行业环境绩效", "code": "HCE-01", "item": "燃料与工艺过程排放", "keywords": ("工艺过程", "燃料燃烧", "熟料", "焦炭", "高炉"), "need": "燃料消耗或工艺过程排放数据", "suggestion": "补充燃料消耗、熟料/焦炭等工艺活动数据及排放边界。"},
        {"chapter": "行业环境绩效", "code": "HCE-02", "item": "产品产量与碳强度", "keywords": ("产量", "碳强度", "单位产品"), "need": "产品产量及单位产品排放强度", "suggestion": "补充报告期产量、产品口径和碳排放强度。"},
    ],
    "generic_manufacturing": [
        {"chapter": "行业环境绩效", "code": "MAN-01", "item": "生产活动与资源效率", "keywords": ("产量", "生产", "资源效率", "单位产品"), "need": "生产活动数据或资源效率指标", "suggestion": "补充主要产品产量、单位产品能耗或资源效率数据。"},
    ],
    "generic_esg": [],
}


def disclosure_items_for_industry(industry_code: str) -> list[dict[str, object]]:
    return [*BASE_DISCLOSURE_ITEMS, *INDUSTRY_DISCLOSURE_ITEMS.get(industry_code, [])]


def _compact(value: object) -> str:
    return re.sub(r"\s+", "", clean_text(value).lower())


def report_chapter_for_row(topic: object, field_name: object) -> str:
    """Map confirmed metrics into a stable report chapter."""
    text = _compact(f"{topic} {field_name}")
    if any(token in text for token in ("社会", "员工", "雇员", "培训", "工伤", "职业健康", "安全")):
        return "社会绩效"
    if any(token in text for token in ("管治", "治理", "供应商", "供应链", "商业道德")):
        return "管治与供应链"
    if any(token in text for token in ("环境", "温室气体", "碳", "能源", "天然气", "电力", "取水", "废水", "废弃物", "污染物", "sox", "nox", "voc")):
        return "环境绩效"
    return "其他已确认数据"


def build_disclosure_status(knowledge: pd.DataFrame) -> pd.DataFrame:
    """Assess only whether confirmed local evidence exists for each MVP disclosure item."""
    expected_columns = [
        "chapter", "code", "item", "need", "status", "evidence_count", "evidence_ids",
        "source_files", "report_ready", "suggestion",
    ]
    if knowledge is None:
        knowledge = pd.DataFrame()
    searchable_columns = ["topic", "field_name", "value", "original_text"]
    source_columns = ["knowledge_id", "source_file_name"]
    frame = knowledge.copy()
    for column in searchable_columns + source_columns:
        if column not in frame.columns:
            frame[column] = ""
    searchable = frame[searchable_columns].fillna("").astype(str).agg(" ".join, axis=1).map(_compact)

    rows: list[dict[str, object]] = []
    from project_registry import get_current_project
    for item in disclosure_items_for_industry(get_current_project()["industry_code"]):
        keywords = tuple(_compact(value) for value in item["keywords"])
        mask = pd.Series(False, index=frame.index, dtype="bool")
        for keyword in keywords:
            mask |= searchable.str.contains(re.escape(keyword), regex=True, na=False)
        matched = frame.loc[mask].copy()
        evidence_ids = [clean_text(value) for value in matched["knowledge_id"].tolist() if clean_text(value)]
        source_files = [clean_text(value) for value in matched["source_file_name"].tolist() if clean_text(value)]
        ready = not matched.empty
        rows.append({
            "chapter": item["chapter"],
            "code": item["code"],
            "item": item["item"],
            "need": item["need"],
            "status": "已具备" if ready else "待补充",
            "evidence_count": len(matched),
            "evidence_ids": "、".join(dict.fromkeys(evidence_ids)) or "—",
            "source_files": "、".join(dict.fromkeys(source_files)) or "—",
            "report_ready": "可写入报告" if ready else "暂不写入报告",
            "suggestion": "已匹配到已确认资料；生成报告前仍请核对报告年度、口径和边界。" if ready else item["suggestion"],
        })
    return pd.DataFrame(rows, columns=expected_columns)


def disclosure_display(status: pd.DataFrame) -> pd.DataFrame:
    return status.rename(columns={
        "chapter": "章节", "code": "披露编号", "item": "披露项", "need": "需要的数据",
        "status": "数据状态", "evidence_count": "证据条数", "evidence_ids": "证据编号",
        "source_files": "来源文件", "report_ready": "报告状态", "suggestion": "待补建议",
    })
