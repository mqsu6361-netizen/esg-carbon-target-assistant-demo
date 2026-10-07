from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from esg_environment_report import ENVIRONMENT_METRICS, _add_heading, _add_table, _add_text, _run_style


SOURCE_DOCUMENT = "创新集团2023年esg.pdf"
SOURCE_TITLE = "创新新材 2023 环境、社会及管治报告"
GOVERNANCE_PAGE = "报告第15–16页（PDF第10页）"
SOCIAL_PAGE = "报告第91–92页（PDF第48页）"
SUPPLY_CHAIN_PAGE = "报告第93–94页（PDF第49页）"

SOCIAL_METRICS: tuple[dict[str, str], ...] = (
    {"topic": "雇佣与多元化", "indicator": "员工总人数", "value": "10,724", "unit": "人", "source": SOCIAL_PAGE},
    {"topic": "雇佣与多元化", "indicator": "女性员工", "value": "3,363", "unit": "人", "source": SOCIAL_PAGE},
    {"topic": "员工发展", "indicator": "培训覆盖率", "value": "100", "unit": "%", "source": SOCIAL_PAGE},
    {"topic": "员工发展", "indicator": "员工培训总时长", "value": "310,553", "unit": "小时", "source": SOCIAL_PAGE},
    {"topic": "员工发展", "indicator": "研发投入", "value": "51,431.25", "unit": "万元", "source": SOCIAL_PAGE},
    {"topic": "员工发展", "indicator": "研发岗位人员数量", "value": "814", "unit": "人", "source": SOCIAL_PAGE},
    {"topic": "职业健康与安全", "indicator": "因工损失工作时间", "value": "5,710", "unit": "天", "source": SOCIAL_PAGE},
    {"topic": "职业健康与安全", "indicator": "雇员工伤事故次数", "value": "53", "unit": "次", "source": SOCIAL_PAGE},
    {"topic": "职业健康与安全", "indicator": "工伤死亡人数", "value": "0", "unit": "人", "source": SOCIAL_PAGE},
)

GOVERNANCE_METRICS: tuple[dict[str, str], ...] = (
    {"topic": "ESG管治", "indicator": "最高管治机构", "value": "董事会", "unit": "架构", "source": GOVERNANCE_PAGE},
    {"topic": "ESG管治", "indicator": "专门委员会", "value": "战略与ESG委员会", "unit": "架构", "source": GOVERNANCE_PAGE},
    {"topic": "ESG管治", "indicator": "执行协调机构", "value": "ESG工作组", "unit": "架构", "source": GOVERNANCE_PAGE},
    {"topic": "供应链", "indicator": "供应商总数", "value": "2,233", "unit": "个", "source": SUPPLY_CHAIN_PAGE},
    {"topic": "供应链", "indicator": "通过现场评估的供应商", "value": "1,500", "unit": "个", "source": SUPPLY_CHAIN_PAGE},
    {"topic": "商业道德", "indicator": "已审结贪污诉讼案件", "value": "0", "unit": "宗", "source": SUPPLY_CHAIN_PAGE},
    {"topic": "商业道德", "indicator": "已审结利益冲突诉讼案件", "value": "0", "unit": "宗", "source": SUPPLY_CHAIN_PAGE},
)


def esg_full_report_filename() -> str:
    return "创新新材_2023_ESG披露草稿.docx"


def _metric_rows(metrics: tuple[dict[str, str], ...], topic: str | None = None) -> list[list[str]]:
    selected = [item for item in metrics if topic is None or item["topic"] == topic]
    return [[item["indicator"], item["value"], item["unit"], item["source"]] for item in selected]


def build_esg_full_report() -> bytes:
    """Create a source-linked ESG disclosure draft from the supplied 2023 report only."""
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(title.add_run("创新新材 2023 ESG 披露草稿"), bold=True, size=18)
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(16)
    _run_style(subtitle.add_run(f"数据年度：2023｜生成日期：{date.today().isoformat()}"), size=10, color="4B5563")

    _add_text(document, "本草稿用于将已披露的环境、社会与管治信息转化为结构化、可追溯的工作底稿，便于内部复核、预览和后续补证。正文中的每项量化信息均标注原报告页码；未披露或尚未取得支持材料的项目不作推定。")

    _add_heading(document, "1 报告基础与使用范围")
    _add_table(document, ["项目", "内容"], [
        ["报告主体", "创新新材（用户确认“创新集团”为同一报告主体的常用称谓）"],
        ["报告期间", "2023年1月1日至2023年12月31日"],
        ["主要资料", f"{SOURCE_TITLE}（文件名：{SOURCE_DOCUMENT}）"],
        ["编制参照", "原报告说明其参照 GRI 标准编制；本草稿不单独声明符合 GRI。"],
        ["用途", "内部披露整理、证据复核与后续报告生成，不构成审计或鉴证意见。"],
    ])

    _add_heading(document, "2 治理 G")
    _add_text(document, "原报告披露由董事会作为最高管治机构，战略与ESG委员会承担专门职责，ESG工作组协调各子公司执行 ESG 相关事项。")
    _add_table(document, ["指标或机制", "披露内容", "单位", "证据定位"], _metric_rows(GOVERNANCE_METRICS, "ESG管治"))
    _add_heading(document, "供应链与商业道德", level=2)
    _add_table(document, ["指标", "2023年披露值", "单位", "证据定位"], _metric_rows(GOVERNANCE_METRICS, "供应链") + _metric_rows(GOVERNANCE_METRICS, "商业道德"))

    _add_heading(document, "3 环境 E")
    _add_text(document, "环境部分涵盖气候与能源、资源与水、大气污染物、废弃物与循环利用。详细的 E 模块可在本项目中单独生成并复核。")
    for category in ("气候与能源", "资源与水", "大气污染物", "废弃物与循环"):
        _add_heading(document, category, level=2)
        rows = [[item["indicator"], item["value"], item["unit"], item["source"]] for item in ENVIRONMENT_METRICS if item["category"] == category]
        _add_table(document, ["指标", "2023年披露值", "单位", "证据定位"], rows)

    _add_heading(document, "4 社会 S")
    for topic in ("雇佣与多元化", "员工发展", "职业健康与安全"):
        _add_heading(document, topic, level=2)
        _add_table(document, ["指标", "2023年披露值", "单位", "证据定位"], _metric_rows(SOCIAL_METRICS, topic))
    _add_text(document, "原报告还披露：截至2023年底，公司总部及9家子公司完成三级安全标准化验收，通过 ISO 45001 职业健康安全管理体系认证的子公司数量为8家；员工安全培训参与率为100%。证据定位：报告第79–84页（PDF第42–44页）。")

    _add_heading(document, "5 与碳目标助手的衔接")
    _add_text(document, "本项目已对天然气与外购电力建立可解释的活动数据、因子、独立复算和证据追溯案例。ESG报告的全公司排放和能源总量与专项案例可能适用不同组织边界或汇总口径，使用时应保留其原始范围说明，不能相互替代。")

    _add_heading(document, "6 待补与待核验事项")
    _add_table(document, ["主题", "当前状态", "建议下一步"], [
        ["范围三排放", "原报告 GRI 对照未披露数值。", "补充 Scope 3 边界、活动数据、因子和供应商原始凭证。"],
        ["量化目标与进度", "当前草稿仅整理已披露绩效，未形成经验证的中长期目标跟踪表。", "补充减排、能源、水、废弃物目标基线、年度进度和责任部门。"],
        ["社会指标可比性", "只取得2023年数据，部分指标缺少统一口径的历史序列。", "补充2022年及以后同口径 KPI、计算说明和边界。"],
        ["外部鉴证", "原报告 GRI 对照显示外部鉴证未披露。", "如需对外使用，取得独立鉴证范围、声明与底稿。"],
    ])

    _add_heading(document, "7 证据索引")
    _add_table(document, ["证据主题", "文件", "页码定位"], [
        ["ESG 管治架构", SOURCE_DOCUMENT, GOVERNANCE_PAGE],
        ["环境与气候关键绩效", SOURCE_DOCUMENT, "报告第89–90页（PDF第47页）"],
        ["社会关键绩效", SOURCE_DOCUMENT, SOCIAL_PAGE],
        ["供应链与反贪污关键绩效", SOURCE_DOCUMENT, SUPPLY_CHAIN_PAGE],
        ["安全管理实践", SOURCE_DOCUMENT, "报告第79–84页（PDF第42–44页）"],
    ])

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run_style(footer.add_run("铝行业碳目标助手｜ESG 披露模块 v1.0"), size=8.5, color="6B7280")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def save_esg_full_report(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / esg_full_report_filename()
    output_path.write_bytes(build_esg_full_report())
    return output_path
