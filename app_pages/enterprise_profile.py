from hashlib import sha256
from pathlib import Path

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

# Keep the report-release essentials in a short, purpose-built editor.  The
# complete profile table remains available below for advanced maintenance, but
# putting these fields first prevents users from having to horizontally scroll
# through internal storage columns just to confirm report-critical facts.
REPORT_FOUNDATION_FIELD_KEYS = [
    "company_name",
    "report_year",
    "reporting_period",
    "reporting_boundary",
    "reporting_standard",
    "esg_governance_structure",
    "stakeholder_engagement",
    "materiality_process",
]
REPORT_FOUNDATION_LABELS = {
    "company_name": "报告主体",
    "report_year": "报告年度",
    "reporting_period": "报告期间",
    "reporting_boundary": "披露边界",
    "reporting_standard": "编制依据",
    "esg_governance_structure": "ESG治理架构",
    "stakeholder_engagement": "利益相关方沟通",
    "materiality_process": "重要性议题识别",
}

records = load_profile_records()
foundation_records = records.loc[records["field_key"].isin(REPORT_FOUNDATION_FIELD_KEYS)].copy()
foundation_records["排序"] = foundation_records["field_key"].map(
    {field_key: index for index, field_key in enumerate(REPORT_FOUNDATION_FIELD_KEYS)}
)
foundation_records = foundation_records.sort_values("排序").drop(columns="排序")
confirmed_foundation = foundation_records.loc[
    foundation_records["confirmation_status"].eq("已确认")
    & foundation_records["value"].str.strip().ne("")
]
missing_foundation = foundation_records.loc[
    ~foundation_records["field_key"].isin(confirmed_foundation["field_key"])
]

st.subheader("0. 正式报告基础信息")
st.caption("这是生成“ESG 正式版候选报告”前必须人工填写并确认的 8 项内容。请只填写已核实的真实信息；系统不会自动生成或推断企业事实。")
foundation_left, foundation_right = st.columns(2)
foundation_left.metric("已确认", f"{len(confirmed_foundation)} / {len(REPORT_FOUNDATION_FIELD_KEYS)}")
foundation_right.metric("仍需补充", f"{len(missing_foundation)} 项")

if missing_foundation.empty:
    st.success("正式报告基础信息已全部确认。后续仍可在下方完整企业档案中修改。")
else:
    missing_labels = "、".join(
        REPORT_FOUNDATION_LABELS.get(field_key, field_key)
        for field_key in missing_foundation["field_key"].tolist()
    )
    st.warning(f"当前还缺少：{missing_labels}。请在下表填写后，将相邻的“确认状态”改为“已确认”，再保存。")

    foundation_editor = st.data_editor(
        foundation_records[["field_key", "field_name", "value", "confirmation_status", "entry_hint"]],
        key="report_foundation_editor",
        hide_index=True,
        disabled=["field_key", "field_name", "entry_hint"],
        column_config={
            "field_key": None,
            "field_name": st.column_config.TextColumn("需填写项目", width="medium", pinned=True),
            "value": st.column_config.TextColumn("填写内容", width="large", required=False),
            "confirmation_status": st.column_config.SelectboxColumn(
                "确认状态（紧邻填写内容）",
                options=["待补充", "待人工确认", "已确认", "不采用"],
                required=True,
                width="medium",
            ),
            "entry_hint": st.column_config.TextColumn("填写提示", width="medium"),
        },
        height=360,
        width="stretch",
    )
    if st.button("保存并确认报告基础信息", key="report_foundation_save", icon=":material/save:", type="primary"):
        try:
            updated_records = records.copy()
            for row in foundation_editor.itertuples(index=False):
                matched = updated_records["field_key"].eq(row.field_key)
                updated_records.loc[matched, ["value", "confirmation_status"]] = [[row.value, row.confirmation_status]]
            path = save_profile_records(updated_records)
            load_profile_records.clear()
            load_confirmed_profile_values.clear()
            # Clear every local reader that can feed the report page, not only
            # the editor's own cached view.
            from project_registry import invalidate_data_caches
            invalidate_data_caches()
            st.session_state["enterprise_profile_notice"] = f"报告基础信息已保存至：{path.name}。"
            st.rerun()
        except Exception as error:
            st.error(f"保存报告基础信息失败：{error}")

st.subheader("1. 上传企业资料并提取候选信息")
uploaded_pdf = st.file_uploader(
    "上传企业资料（单文件最多 10MB）",
    type=["pdf", "docx", "xlsx", "xlsm", "xls", "csv", "txt", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "bmp"],
    max_upload_size=10,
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
    file_extension = Path(uploaded_pdf.name).suffix.lower().lstrip(".") or "未知"
    file_size_mb = len(file_bytes) / (1024 * 1024)
    file_info_a, file_info_b, file_info_c = st.columns(3)
    file_info_a.metric("当前文件", uploaded_pdf.name)
    file_info_b.metric("文件大小", f"{file_size_mb:.2f} MB")
    file_info_c.metric("资料版本", f"SHA-256 {current_hash[:8]}")
    st.caption(f"文件类型：{file_extension.upper()}｜文件内容仅在本机读取和保存。")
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
        from project_registry import invalidate_data_caches
        invalidate_data_caches()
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
