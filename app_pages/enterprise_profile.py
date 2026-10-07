from hashlib import sha256

import streamlit as st

from profile_repository import (
    PROFILE_WORKBOOK_PATH,
    confirmed_profile_preview,
    extract_profile_candidates,
    load_confirmed_profile_values,
    load_profile_records,
    save_confirmed_profile_candidates,
    save_profile_records,
)
from semantic_extractor import extract_semantic_profile_candidates, merge_profile_candidates
from demo_security import is_public_demo


def mark_all_profile_candidates_confirmed(result_hash: str) -> None:
    result = st.session_state.get("profile_extraction_result")
    if result is None:
        return
    candidates = result["candidates"].copy()
    candidates["confirmation_status"] = "已确认"
    result["candidates"] = candidates
    st.session_state.pop(f"profile_candidate_editor_{result_hash}", None)


if not st.session_state.get("embed_data_ingest", False):
    st.header("企业档案")
st.caption("企业档案与指标数据采用相同流程：上传资料 → 提取候选信息 → 人工核对确认 → 入库 → 报告调用。")
if is_public_demo():
    st.info("公开演示版仅展示内置虚构企业档案，不接受上传或手工修改，避免共享演示环境保存访客资料。")
    demo_records = load_profile_records()
    demo_confirmed = confirmed_profile_preview(demo_records)
    st.metric("可用于报告的已确认字段", f"{len(demo_confirmed)} 项")
    st.dataframe(demo_confirmed, hide_index=True, width="stretch")
    st.stop()
st.session_state.setdefault("profile_extraction_result", None)
st.session_state.setdefault("enterprise_profile_notice", "")

notice = st.session_state.pop("enterprise_profile_notice", "")
if notice:
    st.success(notice)

st.subheader("1. 上传企业资料并提取候选信息")
uploaded_pdf = st.file_uploader(
    "上传企业资料（支持任意文件类型）",
    max_upload_size=50,
    key="profile_upload_pdf",
)
extraction_mode = st.segmented_control(
    "提取方式",
    options=["规则提取", "智能语义映射（推荐）"],
    default="智能语义映射（推荐）",
    key="profile_extraction_mode",
)
st.caption("智能语义映射会识别不同的企业资料表述并对应到档案字段，保留命中依据和文件定位；仅供候选，必须人工确认。")

if uploaded_pdf is None:
    st.info("当前可自动读取：可复制文字或扫描型 PDF、Word（.docx）、Excel（.xlsx/.xlsm/.xls）、CSV、TXT、PPT（.pptx）及常见图片。扫描 PDF 和图片会使用 OCR；首次使用 OCR 时会下载中文模型，耗时较长。旧版 Word（.doc）请先另存为 .docx。")
else:
    file_bytes = uploaded_pdf.getvalue()
    current_hash = sha256(file_bytes).hexdigest()[:16]
    result = st.session_state.get("profile_extraction_result")
    if (
        result is None
        or result["metadata"]["source_file_hash"] != current_hash
        or result["metadata"].get("extraction_mode") != extraction_mode
    ):
        st.info("文件已载入。点击“开始提取企业档案候选信息”后，系统不会立即把信息写入档案。")

    if st.button("开始提取企业档案候选信息", key="profile_start_extract", icon=":material/document_scanner:"):
        try:
            with st.spinner("正在读取文件并提取企业档案候选信息..."):
                candidates, metadata = extract_profile_candidates(file_bytes, uploaded_pdf.name)
                semantic_added_count = 0
                if extraction_mode == "智能语义映射（推荐）":
                    semantic_candidates, _ = extract_semantic_profile_candidates(file_bytes, uploaded_pdf.name)
                    candidates, semantic_added_count = merge_profile_candidates(candidates, semantic_candidates)
                metadata["extraction_mode"] = extraction_mode
                metadata["semantic_added_count"] = semantic_added_count
            st.session_state["profile_extraction_result"] = {"candidates": candidates, "metadata": metadata}
            result = st.session_state["profile_extraction_result"]
            if candidates.empty:
                st.warning("未找到当前可识别的企业档案候选信息。请检查 PDF 是否可复制文字，或使用下方手工补充入口。")
            else:
                st.success(f"已找到 {len(candidates)} 条企业档案候选信息；智能语义映射补充 {semantic_added_count} 条。")
        except Exception as error:
            st.error(f"文件读取失败：{error}")

    result = st.session_state.get("profile_extraction_result")
    if result is not None and result["metadata"]["source_file_hash"] == current_hash:
        metadata = result["metadata"]
        candidates = result["candidates"]
        st.subheader("2. 核对并确认企业档案候选信息")
        st.caption("候选信息不会自动写入企业档案。请核对候选内容、文件定位和原文后再确认；只有“已确认”字段可被报告调用。")
        st.table({
            "文件": metadata["document_name"],
            "文件类型": metadata.get("document_type", "PDF"),
            "可读取单元": metadata["page_count"],
            "含文本单元": metadata["text_page_count"],
            "提取方式": metadata.get("extraction_mode", "规则提取"),
            "语义补充": metadata.get("semantic_added_count", 0),
        })
        if not candidates.empty:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.button(
                    "全部标为已确认",
                    key=f"profile_confirm_all_{current_hash}",
                    icon=":material/done_all:",
                    help="仅修改当前文件候选项的确认状态；请先核对内容、文件定位和原文。",
                    on_click=mark_all_profile_candidates_confirmed,
                    args=(current_hash,),
                )
            st.caption("请逐条核对候选内容。错误或不适用的信息请标记为“不采用”；只有“已确认”字段会进入企业档案。")
            edited_candidates = st.data_editor(
                candidates,
                key=f"profile_candidate_editor_{current_hash}",
                hide_index=True,
                disabled=[
                    "candidate_id", "section", "field_key", "field_name", "source_file_name",
                    "source_file_hash", "extraction_method", "confidence",
                ],
                column_config={
                    "section": st.column_config.TextColumn("信息组", width="medium"),
                    "field_key": st.column_config.TextColumn("字段键", width="medium"),
                    "field_name": st.column_config.TextColumn("字段", width="medium"),
                    "value": st.column_config.TextColumn("候选内容", width="large"),
                    "page": st.column_config.TextColumn("文件定位", width="medium"),
                    "original_text": st.column_config.TextColumn("原文片段", width="large"),
                    "confirmation_status": st.column_config.SelectboxColumn(
                        "确认状态", options=["待人工确认", "已确认", "不采用"], required=True
                    ),
                },
                height=360,
            )
            if st.button("确认入库已确认企业信息", key="profile_confirm_candidates", icon=":material/fact_check:"):
                try:
                    profile_path, source_path, count = save_confirmed_profile_candidates(
                        edited_candidates, file_bytes, uploaded_pdf.name
                    )
                    st.session_state["enterprise_profile_notice"] = (
                        f"已入库 {count} 条企业档案字段。原始资料：{source_path.name}；档案记录：{profile_path.name}。"
                    )
                    st.rerun()
                except Exception as error:
                    st.error(f"确认入库失败：{error}")

st.divider()
st.subheader("3. 已确认企业档案与报告调用预览")
records = load_profile_records()
confirmed = confirmed_profile_preview(records)
left, right = st.columns(2)
left.metric("企业档案字段", f"{len(records)} 项")
right.metric("可用于报告的已确认字段", f"{len(confirmed)} 项")
if confirmed.empty:
    st.info("暂无已确认企业档案字段。请先上传企业资料并确认候选信息。")
else:
    st.dataframe(confirmed, hide_index=True, width="stretch")
    st.caption("实际工作台生成 Word 报告时，会自动引用以上字段。")

st.divider()
st.subheader("4. 手工补充入口")
st.caption("仅在资料中未出现所需字段时使用。手工填写同样需要补充证据并手动确认。")
manual_records = st.data_editor(
    records,
    key="enterprise_profile_editor",
    hide_index=True,
    disabled=["section", "field_key", "field_name", "entry_hint", "source_file_hash", "original_pdf_path", "updated_at"],
    column_config={
        "section": st.column_config.TextColumn("信息组", width="medium"),
        "field_key": st.column_config.TextColumn("字段键", width="medium"),
        "field_name": st.column_config.TextColumn("填写字段", width="medium"),
        "value": st.column_config.TextColumn("当前内容", width="large"),
        "entry_hint": st.column_config.TextColumn("填写提示", width="large"),
        "source_file_name": st.column_config.TextColumn("证据文件", width="medium"),
        "page": st.column_config.TextColumn("文件定位", width="medium"),
        "original_text": st.column_config.TextColumn("原文/说明", width="large"),
        "confirmation_status": st.column_config.SelectboxColumn(
            "确认状态", options=["待补充", "待人工确认", "已确认", "不采用"], required=True
        ),
        "updated_at": st.column_config.TextColumn("最近保存", width="medium"),
    },
    height=410,
)
if st.button("保存手工补充字段", key="enterprise_profile_save", icon=":material/save:"):
    try:
        path = save_profile_records(manual_records)
        load_profile_records.clear()
        load_confirmed_profile_values.clear()
        st.session_state["enterprise_profile_notice"] = f"企业档案已保存至：{path.name}。"
        st.rerun()
    except Exception as error:
        st.error(f"保存失败：{error}")

if PROFILE_WORKBOOK_PATH.exists():
    st.download_button(
        "下载企业基础信息 Excel 模板",
        data=PROFILE_WORKBOOK_PATH.read_bytes(),
        file_name=PROFILE_WORKBOOK_PATH.name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="enterprise_profile_template_download",
        icon=":material/download:",
    )
