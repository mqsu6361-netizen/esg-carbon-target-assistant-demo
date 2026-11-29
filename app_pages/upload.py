from hashlib import sha256
from pathlib import Path

import streamlit as st

from pdf_extractor import extract_candidates, save_confirmed_candidates
from semantic_extractor import extract_semantic_candidates, merge_metric_candidates
from demo_security import is_public_demo
from user_workspace import (
    UPLOAD_OUTPUT_DIR,
    list_uploaded_sources,
    load_confirmed_records,
    remove_uploaded_source,
)


def mark_all_candidates_confirmed(result_hash: str) -> None:
    """Mark the current extraction batch as confirmed before the editor reruns."""
    result = st.session_state.get("upload_extraction_result")
    if result is None:
        return

    candidates = result["candidates"].copy()
    candidates["confirmation_status"] = "已确认"
    result["candidates"] = candidates
    # Clear the editor's prior browser edits so its status column is rebuilt
    # from the updated candidate batch on the next rerun.
    st.session_state.pop(f"upload_editor_{result_hash}", None)


def cancel_uploaded_source(source_file_hash: str) -> None:
    """Cancel one selected file before this page's widgets are redrawn."""
    try:
        removed_records, removed_pdfs = remove_uploaded_source(source_file_hash)
        load_confirmed_records.clear()
        st.session_state["upload_manage_notice"] = (
            f"已取消入库：移除了 {removed_records} 条已确认记录"
            f"，并删除 {removed_pdfs} 份对应的原始 PDF。"
        )
        st.session_state.pop("uploaded_source_selector", None)
    except Exception as error:
        st.session_state["upload_manage_error"] = f"取消入库失败：{error}"


if not st.session_state.get("embed_data_ingest", False):
    st.header("上传资料")
st.caption("上传资料后先获得候选数据。请人工核对数值、单位、文件定位和 ESG 主题，再确认入库。系统不会把未确认候选项用于问答或报告。")

st.subheader("已入库文件")
notice = st.session_state.pop("upload_manage_notice", None)
error_message = st.session_state.pop("upload_manage_error", None)
if notice:
    st.success(notice)
if error_message:
    st.error(error_message)

uploaded_sources = list_uploaded_sources()
if is_public_demo():
    st.info("公开演示版已载入虚构的示例制造企业资料。为避免访客资料在共享环境中留存，本版本关闭上传、取消入库和数据修改功能。")
    if uploaded_sources.empty:
        st.caption("内置示例正在初始化，请刷新页面。")
    else:
        st.dataframe(
            uploaded_sources.rename(columns={
                "source_file_name": "文件名", "record_count": "已确认记录数", "last_confirmed_at": "最近确认时间",
            })[["文件名", "已确认记录数", "最近确认时间"]],
            hide_index=True,
            width="stretch",
        )
    st.stop()
if uploaded_sources.empty:
    st.caption("尚无已确认并入库的上传文件。")
else:
    source_view = uploaded_sources.rename(columns={
        "source_file_name": "文件名",
        "record_count": "已确认记录数",
        "last_confirmed_at": "最近确认时间",
        "source_version": "文件版本",
        "original_file_status": "原始文件",
    })[["文件名", "文件版本", "已确认记录数", "最近确认时间", "原始文件"]]
    st.dataframe(source_view, hide_index=True, width="stretch")

    with st.expander("取消某份资料的入库（不可恢复）", icon=":material/delete_forever:"):
        st.warning("此操作会移除该资料产生的已确认指标，并在没有其他记录引用时删除本地原始文件。问答和后续报告将不再使用这些资料。")
        selected_source_hash = st.selectbox(
            "选择要取消入库的文件",
            options=uploaded_sources["source_file_hash"].tolist(),
            format_func=lambda source_hash: (
                f"{uploaded_sources.loc[uploaded_sources['source_file_hash'].eq(source_hash), 'source_file_name'].iloc[0]}"
                f"（{uploaded_sources.loc[uploaded_sources['source_file_hash'].eq(source_hash), 'record_count'].iloc[0]} 条记录）"
            ),
            key="uploaded_source_selector",
        )
        selected_name = uploaded_sources.loc[
            uploaded_sources["source_file_hash"].eq(selected_source_hash), "source_file_name"
        ].iloc[0]
        delete_phrase = st.text_input(
            f"如确认，请输入“删除”以取消“{selected_name}”的入库",
            key=f"uploaded_source_cancel_phrase_{selected_source_hash}",
        )
        st.button(
            "取消入库并删除本地原始文件",
            key=f"uploaded_source_cancel_{selected_source_hash}",
            icon=":material/delete_forever:",
            type="secondary",
            disabled=delete_phrase.strip() != "删除",
            help="取消后，该文件的已确认数据不会再用于问答或生成报告。",
            on_click=cancel_uploaded_source,
            args=(selected_source_hash,),
        )

st.divider()

uploaded_pdf = st.file_uploader(
    "上传 ESG/碳资料（单文件最多 10MB）",
    type=["pdf", "docx", "xlsx", "xlsm", "xls", "csv", "txt", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "bmp"],
    max_upload_size=10,
    key="upload_pdf_file",
)
st.session_state.setdefault("upload_extraction_result", None)

extraction_mode = st.segmented_control(
    "提取方式",
    options=["规则提取", "智能语义映射（推荐）"],
    default="智能语义映射（推荐）",
    key="upload_extraction_mode",
)
st.caption("智能语义映射会以别名、上下文数值和单位补充候选项，并写明映射原因；它不联网，且所有候选项仍须人工确认。")

if uploaded_pdf is None:
    st.info("当前可自动读取：可复制文字或扫描型 PDF、Word（.docx）、Excel（.xlsx/.xlsm/.xls）、CSV、TXT、PPT（.pptx）及常见图片。扫描 PDF 和图片会使用 OCR；首次使用 OCR 时会下载中文模型，耗时较长。旧版 Word（.doc）请先另存为 .docx。")
else:
    file_bytes = uploaded_pdf.getvalue()
    current_hash = sha256(file_bytes).hexdigest()[:16]
    file_extension = Path(uploaded_pdf.name).suffix.lower().lstrip(".") or "未知"
    file_size_mb = len(file_bytes) / (1024 * 1024)
    file_info_a, file_info_b, file_info_c = st.columns(3)
    file_info_a.metric("当前文件", uploaded_pdf.name)
    file_info_b.metric("文件大小", f"{file_size_mb:.2f} MB")
    file_info_c.metric("资料版本", f"SHA-256 {current_hash[:8]}")
    if current_hash in set(uploaded_sources.get("source_file_hash", [])):
        st.warning("该文件版本已存在于当前项目资料库。重复确认会新增相同来源的记录，请先在上方检查是否需要重新入库。")
    st.caption(f"文件类型：{file_extension.upper()}｜文件内容仅在本机读取和保存。")
    result = st.session_state.get("upload_extraction_result")
    if (
        result is None
        or result["metadata"]["source_file_hash"] != current_hash
        or result["metadata"].get("extraction_mode") != extraction_mode
    ):
        st.info("文件已载入。点击“开始提取候选数据”后，系统仍不会立即写入资料库。")
    if st.button("开始提取候选数据", key="upload_start_extract", icon=":material/document_scanner:"):
        try:
            with st.spinner("正在读取文件并提取候选指标..."):
                candidates, metadata = extract_candidates(file_bytes, uploaded_pdf.name)
                semantic_added_count = 0
                if extraction_mode == "智能语义映射（推荐）":
                    semantic_candidates, _ = extract_semantic_candidates(file_bytes, uploaded_pdf.name)
                    candidates, semantic_added_count = merge_metric_candidates(candidates, semantic_candidates)
                metadata["extraction_mode"] = extraction_mode
                metadata["semantic_added_count"] = semantic_added_count
            st.session_state["upload_extraction_result"] = {"candidates": candidates, "metadata": metadata}
            result = st.session_state["upload_extraction_result"]
            if candidates.empty:
                st.warning("未找到当前可识别的候选指标。请检查 PDF 是否可复制文字，或在后续版本使用 OCR。")
            else:
                st.success(f"已找到 {len(candidates)} 条候选数据；智能语义映射补充 {semantic_added_count} 条。")
        except Exception as error:
            st.error(f"文件读取失败：{error}")

    result = st.session_state.get("upload_extraction_result")
    if result is not None and result["metadata"]["source_file_hash"] == current_hash:
        metadata = result["metadata"]
        candidates = result["candidates"]
        st.subheader("核对并确认候选数据")
        st.caption("候选数据不会自动入库。请核对数值、单位、文件定位和 ESG 主题后，选择“已确认”；不适用项请选择“不采用”。")
        st.table({
            "文件": metadata["document_name"], "文件类型": metadata.get("document_type", "PDF"),
            "可读取单元": metadata["page_count"], "含文本单元": metadata["text_page_count"],
            "公司候选": metadata["company"], "年份候选": metadata["year"],
            "提取方式": metadata.get("extraction_mode", "规则提取"), "语义补充": metadata.get("semantic_added_count", 0),
        })
        if not candidates.empty:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.button(
                    "全部标为已确认",
                    key=f"upload_confirm_all_{current_hash}",
                    icon=":material/done_all:",
                    help="仅将当前文件的候选数据统一标为“已确认”；数值、单位、文件定位和主题仍建议先核对。",
                    on_click=mark_all_candidates_confirmed,
                    args=(current_hash,),
                )
            st.caption("一键确认会统一修改当前候选项的“确认状态”；如有异常项，可在下表逐条改为“待人工确认”或“不采用”。")
            edited = st.data_editor(
                candidates,
                key=f"upload_editor_{current_hash}",
                hide_index=True,
                disabled=["candidate_id", "source_file_name", "source_file_hash", "extraction_method", "confidence"],
                column_config={
                    "esg_topic": st.column_config.SelectboxColumn("ESG主题", options=["碳核算", "环境 E", "社会 S", "管治 G", "待分类"], required=True),
                    "confirmation_status": st.column_config.SelectboxColumn("确认状态", options=["待人工确认", "已确认", "不采用"], required=True),
                    "scope": st.column_config.SelectboxColumn("排放范围", options=["Scope 1", "Scope 2", "Scope 3", "Scope 4", "待人工确认"], required=True),
                    "original_text": st.column_config.TextColumn("原文片段", width="large"),
                },
                height=420,
            )
            if st.button("确认入库已确认记录", key="upload_confirm", icon=":material/fact_check:"):
                try:
                    confirmed_path, original_path, count = save_confirmed_candidates(edited, file_bytes, uploaded_pdf.name, UPLOAD_OUTPUT_DIR)
                    load_confirmed_records.clear()
                    st.success(f"已确认并入库 {count} 条记录。原始文件：{original_path.name}；记录文件：{confirmed_path.name}")
                except Exception as error:
                    st.error(f"确认入库失败：{error}")
