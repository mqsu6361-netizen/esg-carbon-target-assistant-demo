import streamlit as st
from demo_security import is_public_demo
from project_registry import get_current_project

if is_public_demo():
    project = get_current_project()
    st.header("使用教程与演示说明")
    st.caption("按当前在线演示版的实际入口体验；所有资料、指标和企业信息均为虚构示例。")

    st.subheader("当前演示范围")
    with st.container(border=True):
        st.markdown(f"**固定项目：**{project['project_name']}｜{project['industry_name']}｜报告年度 {project['report_year']}")
        st.markdown("在线演示版可查看内置资料、检索已确认示例、检查披露完整度、进行自由提问，并预览和下载报告。演示资料页仅供查看，不提供上传、修改企业档案或切换项目。")
        st.info("当前通用制造业模板尚未配置行业核算模型；工作台的「核算分析」会显示说明。若要体验报告，请切换到「报告生成」。")

    st.subheader("按页面体验")
    steps = [
        ("1", "演示资料", "查看内置的虚构指标与企业档案；页面内可切换「ESG/碳指标资料」和「企业档案资料」。"),
        ("2", "数据中心", "查看已确认示例、ESG 披露完整度和待补资料清单。"),
        ("3", "自由提问", "对虚构的已确认资料提问，查看回答及其证据定位；此功能不调用在线 AI。"),
        ("4", "工作台 → 报告生成", "选择报告模板和虚构指标，查看预览，生成并下载 Word 候选稿或 ZIP 审批包。"),
    ]
    for number, title, description in steps:
        with st.container(border=True):
            number_col, text_col = st.columns([0.07, 0.93], vertical_alignment="center")
            number_col.markdown(f"### {number}")
            text_col.markdown(f"**{title}**  \n{description}")

    st.subheader("使用边界")
    st.warning("请勿在公开演示环境输入真实企业资料、个人信息或其他敏感内容。下载的是基于虚构数据生成的内部候选稿，正式使用前仍须核对边界、证据、数据口径并完成业务审核。")
    st.stop()

st.header("使用教程")
st.caption("了解多行业项目从资料输入到可追溯报告的完整工作流，以及当前版本适合做什么、还需要补什么。")

st.subheader("这个助手能做什么")
with st.container(border=True):
    st.markdown(
        """
        这是一个面向多行业 ESG 与碳数据场景的**可核查资料助手**。它不是直接替你编造结论，
        而是把“原始资料—人工确认—核算—证据—报告”连成一条可复核的链条。
        """
    )
    capability_left, capability_right = st.columns(2)
    with capability_left:
        st.markdown("**资料读取与数据确认**")
        st.markdown("- 上传 PDF、Word、Excel、CSV、TXT 或 PPT 等资料。")
        st.markdown("- 提取候选指标、企业基础信息和证据定位。")
        st.markdown("- 只有人工确认后的信息才会进入资料库、问答和报告。")
    with capability_right:
        st.markdown("**分析、追溯与交付**")
        st.markdown("- 对已确认活动数据进行 Scope 1 / Scope 2 独立核算与差异检查。")
        st.markdown("- 围绕已确认资料进行自由提问，并显示依据。")
        st.markdown("- 生成 ESG、环境或碳核查 Word 草稿，保留来源文件与定位。")

st.subheader("推荐使用顺序")
steps = [
    ("1", "项目设置", "新建项目并选择行业模板。不同项目的数据相互隔离；只有铝/有色金属模板已配置可追溯的 Scope 1/2 示例核算。", "项目设置", ":material/tune:"),
    ("2", "资料入库", "上传 ESG 报告、温室气体报告、发票/台账、企业介绍等资料；检查系统提取的候选信息，再逐条或一键确认。", "资料入库", ":material/upload_file:"),
    ("3", "数据中心", "统一查看当前项目的入库文件、指标、企业档案字段、ESG 数据完整度与待补资料。", "数据中心", ":material/inventory_2:"),
    ("4", "工作台、自由提问与报告", "基于当前项目已确认数据进行核算、问答和可追溯报告生成；报告预览满意后再下载 Word 草稿。", "工作台、自由提问", ":material/dashboard:"),
]
for number, title, description, destination, icon in steps:
    with st.container(border=True):
        step_col, content_col, action_col = st.columns([0.12, 0.68, 0.20], vertical_alignment="center")
        step_col.markdown(f"### {number}")
        content_col.markdown(f"**{title}**  \n{description}")
        action_col.caption(f"请从顶部进入“{destination}”", help=icon)

st.subheader("不同资料应该放在哪里")
st.dataframe(
    {
        "资料类型": ["ESG/年度/温室气体报告", "能源台账、采购结算单、检测报告", "排放因子、标准与方法学", "企业介绍、治理制度、官网材料"],
        "建议入口": ["资料入库 → ESG/碳指标资料", "资料入库 → ESG/碳指标资料", "资料入库 → ESG/碳指标资料", "资料入库 → 企业档案资料"],
        "后续用途": ["指标抽取、问答、报告证据", "活动数据、核算与差异分析", "因子来源、单位换算与复算证据", "企业基本信息、治理信息与报告正文"],
    },
    hide_index=True,
    width="stretch",
)

st.subheader("完成正式项目前，建议补齐这些内容")
with st.container(border=True):
    st.markdown("**优先级高：让核算结果可独立验证**")
    st.markdown("- 原始能源结算单或台账、天然气低位热值/气质报告、电力排放因子官方文件。")
    st.markdown("- 明确组织边界、排放边界、报告年度、单位换算路径和因子版本。")
    st.markdown("- 补齐每条核算记录的活动数据、因子、公式、来源定位和人工复核状态。")
    st.markdown("**下一阶段：让它更接近真实 ESG 产品**")
    st.markdown("- 增加 Scope 3、废弃物、用水、污染物、职业健康安全等指标模板。")
    st.markdown("- 为不同报告标准建立披露清单，并加入数据更新日志、审批人与版本记录。")
    st.markdown("- 如需更复杂的跨文档理解，可后续接入 OCR 和受控的大模型检索；仍应保留人工确认环节。")

st.info("当前版本的核心原则：系统可以帮你读取、整理和计算，但任何进入资料库或报告的数据都应有来源，并由人工确认。")
