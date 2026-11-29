import streamlit as st

from knowledge_index import (
    answer_from_confirmed_knowledge,
    evidence_label,
    knowledge_preview,
    load_confirmed_knowledge,
)


st.header("自由提问")
st.caption("只基于已确认的指标与企业档案回答。每项答案都附文件定位和证据编号；不使用未确认候选项，也不调用外部大模型。")

knowledge = load_confirmed_knowledge()
st.session_state.setdefault("qa_messages", [])

if knowledge.empty:
    st.info("暂无可检索的已确认资料。请先在“上传资料”或“企业档案”页面确认候选信息后再提问。")
else:
    metric_count = int(knowledge["knowledge_type"].eq("已确认指标").sum())
    profile_count = int(knowledge["knowledge_type"].eq("已确认企业档案").sum())
    summary_left, summary_right = st.columns(2)
    summary_left.metric("可检索已确认指标", f"{metric_count} 条")
    summary_right.metric("可检索已确认企业档案", f"{profile_count} 条")

    def clear_qa_history() -> None:
        st.session_state["qa_messages"] = []

    st.button("清空本次对话", key="clear_qa_history", icon=":material/delete_sweep:", on_click=clear_qa_history)
    suggestions = ["企业全称是什么？", "温室气体排放是多少？", "外购电力活动数据是多少？", "ESG治理架构是什么？"]
    for message in st.session_state["qa_messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            evidence = message.get("evidence")
            if isinstance(evidence, list) and evidence:
                st.caption("引用：" + "；".join(evidence))

    question = None
    if not st.session_state["qa_messages"]:
        suggestion = st.pills("可以先问：", suggestions, key="qa_suggestions", label_visibility="collapsed")
        if suggestion:
            question = suggestion
    typed_question = st.chat_input("例如：2023 年员工培训总时长是多少？", key="qa_input", submit_mode="disable")
    if typed_question:
        question = typed_question

    if question:
        st.session_state["qa_messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.status("正在检索已确认资料", type="compact") as status:
                answer, matched = answer_from_confirmed_knowledge(question, knowledge)
                status.update(label="检索完成", state="complete")
            references = [evidence_label(row) for _, row in matched.iterrows()]
            st.markdown(answer)
            if references:
                st.caption("引用：" + "；".join(references))
            if not matched.empty:
                with st.expander("查看本次答案使用的已确认资料", expanded=False):
                    st.dataframe(knowledge_preview(matched), hide_index=True, width="stretch")
                st.caption("报告使用说明：以上资料均为已确认资料，但是否覆盖某个 ESG 披露项仍取决于数据年度、边界和口径；请在“披露清单”中检查完整度。")
                # See the note in data_catalog.py: top-level navigation is
                # registered by app.py, so a stable text prompt is preferable
                # to a path-based link from this embedded page.
                st.caption("如需检查披露完整度，请从顶部导航进入“数据中心”。")
        st.session_state["qa_messages"].append({"role": "assistant", "content": answer, "evidence": references})
