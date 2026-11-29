import pandas as pd
import streamlit as st

from esg_disclosure import build_disclosure_status, disclosure_display
from knowledge_index import knowledge_preview, load_confirmed_knowledge
from project_registry import get_current_project


st.header("数据中心")
st.caption("在同一处查看已确认资料、ESG 披露完整度和待补资料。未确认候选项不会进入统计、问答或报告。")

knowledge = load_confirmed_knowledge()
checklist = build_disclosure_status(knowledge)
project = get_current_project()
ready_count = int(checklist["status"].eq("已具备").sum())
total_count = len(checklist)
coverage = ready_count / total_count if total_count else 0

metric_a, metric_b, metric_c, metric_d = st.columns(4)
metric_a.metric("已确认资料", f"{len(knowledge)} 条")
metric_b.metric("来源文件", f"{knowledge['source_file_name'].replace('', pd.NA).nunique() if not knowledge.empty else 0} 个")
metric_c.metric("资料类型", f"{knowledge['knowledge_type'].nunique() if not knowledge.empty else 0} 类")
metric_d.metric("ESG 数据完整度", f"{coverage:.0%}")

mode = st.segmented_control(
    "查看内容",
    options=["资料总览", "披露完整度", "待补资料清单"],
    default="资料总览",
    key="data_center_mode",
)

if mode == "资料总览":
    if knowledge.empty:
        st.info("资料库为空。请先在“资料入库”确认 ESG/碳指标或企业档案字段。")
    else:
        st.subheader("资料类型与主题分布")
        topic_counts = knowledge.groupby(["knowledge_type", "topic"], dropna=False).size().reset_index(name="记录数").rename(columns={"knowledge_type": "资料类型", "topic": "主题/信息组"})
        st.dataframe(topic_counts, hide_index=True, width="stretch")

        st.subheader("已确认资料来源")
        file_summary = knowledge.groupby(["source_file_name", "knowledge_type"], dropna=False).agg(
            已确认条数=("knowledge_id", "count"),
            最近确认时间=("confirmed_at", "max"),
            内容=("field_name", lambda values: "、".join(pd.Series(values).drop_duplicates().tolist())),
        ).reset_index().rename(columns={"source_file_name": "文件", "knowledge_type": "资料类型"})
        st.dataframe(file_summary, hide_index=True, width="stretch")

        st.subheader("可检索资料明细")
        selected_types = st.multiselect("按资料类型筛选", knowledge["knowledge_type"].drop_duplicates().tolist(), key="catalog_types")
        view = knowledge if not selected_types else knowledge.loc[knowledge["knowledge_type"].isin(selected_types)]
        st.dataframe(knowledge_preview(view), hide_index=True, width="stretch")

elif mode == "披露完整度":
    st.subheader("ESG 披露完整度")
    st.caption(f"这是“{project['industry_name']}”项目模板的 ESG 核心清单，用于检查已确认资料能否支撑报告；不等同于 GRI、交易所或监管机构的正式合规结论。")
    st.progress(coverage, text=f"已具备 {ready_count} / {total_count} 项。只有“已具备”且经人工核对的数据才适合写入报告。")
    filter_col, chapter_col = st.columns(2)
    status_filter = filter_col.segmented_control(
        "查看范围", options=["全部", "已具备", "待补充"], default="全部", key="data_center_status_filter"
    )
    chapters = ["全部章节", *checklist["chapter"].drop_duplicates().tolist()]
    chapter_filter = chapter_col.selectbox("按章节筛选", chapters, key="data_center_chapter_filter")
    view = checklist.copy()
    if status_filter != "全部":
        view = view.loc[view["status"].eq(status_filter)]
    if chapter_filter != "全部章节":
        view = view.loc[view["chapter"].eq(chapter_filter)]
    st.dataframe(
        disclosure_display(view),
        hide_index=True,
        width="stretch",
        column_config={"证据条数": st.column_config.NumberColumn("证据条数", format="%d")},
    )

else:
    st.subheader("待补资料清单")
    missing = checklist.loc[checklist["status"].eq("待补充")]
    if missing.empty:
        st.success("当前 MVP 清单中的全部项目均有已确认资料。生成正式报告前，仍请核对报告年度、组织边界、单位和统计口径。")
    else:
        st.info("优先补齐企业档案中的报告边界和治理信息；对于碳核算，还应补齐活动数据、因子版本、单位换算和原始结算凭证。")
        st.dataframe(
            disclosure_display(missing)[["章节", "披露项", "需要的数据", "待补建议"]],
            hide_index=True,
            width="stretch",
        )
        # The app uses ``st.navigation`` for its top-level pages.  Keeping the
        # guidance as text avoids the page registry error that can occur when a
        # path-based ``page_link`` is rendered from an embedded page.
        st.caption("请从顶部导航进入“资料入库”，补充并确认缺失资料。")
