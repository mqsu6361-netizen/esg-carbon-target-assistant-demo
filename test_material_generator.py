from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


OUTPUT = Path(__file__).resolve().parent / "生成文件" / "测试资料" / "示例铝业2025ESG测试报告.pdf"
GENERIC_MANUFACTURING_OUTPUT = Path(__file__).resolve().parent / "生成文件" / "测试资料" / "示例制造企业2025ESG测试报告.pdf"


def draw_page(
    pdf: canvas.Canvas,
    title: str,
    lines: list[str],
    page_number: int,
    subtitle: str = "虚构测试资料，仅用于铝行业碳目标助手的上传、检索和报告功能测试。",
    footer_label: str = "示例铝业 2025 ESG 测试报告",
) -> None:
    width, height = A4
    pdf.setFont("STSong-Light", 18)
    pdf.drawString(54, height - 58, title)
    pdf.setFont("STSong-Light", 10)
    pdf.drawString(54, height - 80, subtitle)
    pdf.line(54, height - 90, width - 54, height - 90)
    y = height - 122
    pdf.setFont("STSong-Light", 11)
    for line in lines:
        pdf.drawString(58, y, line)
        y -= 25
    pdf.setFont("STSong-Light", 9)
    pdf.drawCentredString(width / 2, 38, f"{footer_label} | 第 {page_number} 页")
    pdf.showPage()


def build_test_pdf(output: Path = OUTPUT) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = canvas.Canvas(str(output), pagesize=A4, pageCompression=1)
    pdf.setTitle("示例铝业2025ESG测试报告")
    pdf.setAuthor("铝行业碳目标助手 测试资料生成器")

    draw_page(pdf, "示例铝业 2025 ESG 测试报告", [
        "报告主体：示例铝业有限公司",
        "报告期间：2025年1月1日至2025年12月31日",
        "本报告所有公司、指标和数值均为虚构测试数据，不得用于实际披露、核算或决策。",
        "用途：测试 PDF 上传、候选数据提取、人工确认、资料检索和报告生成。",
    ], 1)

    draw_page(pdf, "环境 E 关键绩效", [
        "温室气体总排放总量 tCO2e 126500.00",
        "温室气体直接排放量（范围一） tCO2e 74500.00",
        "温室气体间接排放量（范围二） tCO2e 52000.00",
        "能源消耗总量 tce 42580.50",
        "天然气 m3 12500000.00",
        "外购电力 kWh 86500000.00",
        "总取水量 t 530000.00",
        "工业废水达标排放总量 t 12400.00",
        "硫氧化物SOx排放量 t 12.30",
        "氮氧化物NOx排放量 t 85.60",
        "颗粒物排放量 t 18.40",
        "有害废弃物产生总量 t 920.50",
        "一般工业固体废弃物产生总量 t 168000.00",
    ], 2)

    draw_page(pdf, "社会 S 关键绩效", [
        "员工总人数 人 1280",
        "培训覆盖率 % 100",
        "员工培训总时长 小时 38600",
        "因工损失工作时间 天 120",
        "工伤死亡人数 人 0",
        "研发投入总额 万元 8600.00",
        "补充说明：公司开展职业健康安全培训，并对员工培训记录进行年度汇总。",
    ], 3)

    draw_page(pdf, "管治 G 与供应链关键绩效", [
        "供应商总数 个 356",
        "通过现场评估的供应商总数 个 180",
        "报告期内对公司或其雇员提出并已审结的贪污诉讼案件数目 宗 0",
        "ESG管治架构：董事会、战略与ESG委员会、ESG工作组。",
        "补充说明：本页仍为虚构测试数据，仅用于验证系统分类、检索和报告能力。",
    ], 4)
    pdf.save()
    return output


def build_generic_manufacturing_test_pdf(output: Path = GENERIC_MANUFACTURING_OUTPUT) -> Path:
    """Create a fictional document for testing a non-aluminum project workflow."""
    output.parent.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = canvas.Canvas(str(output), pagesize=A4, pageCompression=1)
    pdf.setTitle("示例制造企业2025ESG测试报告")
    pdf.setAuthor("行业 ESG 与碳目标助手 测试资料生成器")

    test_subtitle = "虚构测试资料，仅用于行业 ESG 与碳目标助手的上传、检索和报告功能测试。"
    test_footer = "示例制造企业 2025 ESG 测试报告"
    draw_page(pdf, "示例制造企业 2025 ESG 测试报告", [
        "报告主体：示例智能设备制造有限公司",
        "报告期间：2025年1月1日至2025年12月31日",
        "所属行业：通用制造业",
        "主营业务：工业控制设备和节能型零部件的研发、制造与销售。",
        "本报告所有公司、指标和数值均为虚构测试数据，不得用于实际披露、核算或决策。",
    ], 1, test_subtitle, test_footer)

    draw_page(pdf, "环境 E 关键绩效", [
        "温室气体总排放总量 tCO2e 28600.00",
        "温室气体直接排放量（范围一） tCO2e 8300.00",
        "温室气体间接排放量（范围二） tCO2e 20300.00",
        "能源消耗总量 tce 9860.00",
        "外购电力 kWh 33800000.00",
        "天然气 m3 1850000.00",
        "总取水量 t 126000.00",
        "一般工业固体废弃物产生总量 t 4280.00",
        "危险废物产生总量 t 86.00",
    ], 2, test_subtitle, test_footer)

    draw_page(pdf, "社会 S 与管治 G 关键绩效", [
        "员工总人数 人 620",
        "培训覆盖率 % 98",
        "员工培训总时长 小时 12400",
        "因工损失工作时间 天 18",
        "供应商总数 个 148",
        "通过现场评估的供应商总数 个 75",
        "ESG管治架构：董事会、可持续发展工作小组、业务部门执行团队。",
        "补充说明：本页为虚构测试数据，仅用于验证系统提取、确认、检索和报告能力。",
    ], 3, test_subtitle, test_footer)
    pdf.save()
    return output


if __name__ == "__main__":
    print(build_test_pdf())
    print(build_generic_manufacturing_test_pdf())
