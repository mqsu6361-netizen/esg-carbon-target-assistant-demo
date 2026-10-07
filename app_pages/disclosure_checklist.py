import streamlit as st

from esg_disclosure import build_disclosure_status, disclosure_display
from knowledge_index import knowledge_preview, load_confirmed_knowledge


st.header("ESG 披露清单")
st.caption("以本项目的铝行业 ESG 核心披露项为基准，检查哪些内容已有已确认资料、哪些还需要补齐。它是数据完整度工具，不替代 GRI、交易所或监管机构的正式合规审查。")

knowledge = load_confirmed_knowledge()
checklist = build_disclosure_status(knowledge)
ready_count = int(checklist["status"].eq("已具备").sum())
total_count = len(checklist)
coverage = ready_count / total_count if total_count else 0

metric_one, metric_two, metric_three = st.columns(3)
metric_one.metric("核心披露项", f"{total_count} 项")
metric_two.metric("已有已确认数据", f"{ready_count} 项")
metric_three.metric("数据完整度", f"{coverage:.0%}")
st.progress(coverage, text=f"当前已具备 {ready_count} / {total_count} 项；未具备项不会被系统自动写入报告。")

filter_col, chapter_col = st.columns(2)
status_filter = filter_col.segmented_control(
    "查看范围", options=["全部", "已具备", "待补充"], default="全部", key="disclosure_status_filter"
)
chapters = ["全部章节", *checklist["chapter"].drop_duplicates().tolist()]
chapter_filter = chapter_col.selectbox("按章节筛选", chapters, key="disclosure_chapter_filter")

view = checklist.copy()
if status_filter != "全部":
    view = view.loc[view["status"].eq(status_filter)]
if chapter_filter != "全部章节":
    view = view.loc[view["chapter"].eq(chapter_filter)]

st.subheader("披露数据完整度")
st.dataframe(
    disclosure_display(view),
    hide_index=True,
    width="stretch",
    column_config={"证据条数": st.column_config.NumberColumn("证据条数", format="%d")},
)

st.subheader("按章节查看")
for chapter, rows in checklist.groupby("chapter", sort=False):
    present = int(rows["status"].eq("已具备").sum())
    with st.expander(f"{chapter}：{present}/{len(rows)} 项已具备", expanded=False):
        st.dataframe(disclosure_display(rows), hide_index=True, width="stretch")

st.subheader("下一步建议")
missing = checklist.loc[checklist["status"].eq("待补充")]
if missing.empty:
    st.success("当前 MVP 清单中的每个项目均已匹配到已确认资料。生成正式报告前，仍请人工核对年度、组织边界和统计口径。")
else:
    st.info("建议优先补齐环境绩效中的排放边界、活动数据、排放因子与能源结算证据，再补齐企业档案和治理信息。")
    st.dataframe(
        disclosure_display(missing)[["章节", "披露项", "需要的数据", "待补建议"]],
        hide_index=True,
        width="stretch",
    )

with st.expander("查看系统用于本次检查的已确认资料", expanded=False):
    if knowledge.empty:
        st.caption("暂无已确认资料。")
    else:
        st.dataframe(knowledge_preview(knowledge), hide_index=True, width="stretch")
