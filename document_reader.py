"""Local readers for the file types supported by the evidence workflow.

The readers only extract text and table cells. They never infer final facts or
write to the evidence library; that remains a separate user-confirmation step.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader
from PIL import Image


SUPPORTED_TEXT_SUFFIXES = {
    ".pdf", ".docx", ".xlsx", ".xlsm", ".xls", ".csv", ".txt", ".pptx",
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp",
}
@lru_cache(maxsize=1)
def _ocr_engine():
    """Load the local Chinese OCR model only when an image needs it."""
    try:
        from rapidocr import RapidOCR
    except ImportError as error:
        raise RuntimeError("OCR 组件未安装。请在项目虚拟环境安装 rapidocr 与 onnxruntime。") from error
    # RapidOCR packages a CPU-friendly ONNX version of the Chinese OCR models,
    # which avoids the Windows Paddle runtime incompatibility seen in this app.
    return RapidOCR()


def _ocr_pil_image(image: Image.Image) -> str:
    """Recognize one image and return text in top-to-bottom OCR order."""
    import numpy as np

    result = _ocr_engine()(np.asarray(image.convert("RGB")))
    texts = getattr(result, "txts", ())
    if not texts:
        return ""
    return "\n".join(text.strip() for text in texts if text and text.strip())


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _row_text(values: tuple[object, ...], headers: list[str] | None = None) -> str:
    cells = [_cell_text(value) for value in values]
    if headers:
        pairs = [
            f"{headers[index]}：{value}"
            for index, value in enumerate(cells)
            if value and index < len(headers) and headers[index]
        ]
        if pairs:
            return " | ".join(pairs)
    return " | ".join(value for value in cells if value)


def _looks_like_header(values: tuple[object, ...]) -> bool:
    joined = " ".join(_cell_text(value).lower() for value in values)
    header_terms = ("指标", "数值", "单位", "字段", "名称", "value", "field", "company", "year", "scope")
    return any(term in joined for term in header_terms)


def _read_pdf(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    reader = PdfReader(BytesIO(file_bytes))
    units = [(f"PDF第{index + 1}页", (page.extract_text() or "").strip()) for index, page in enumerate(reader.pages)]
    blank_pages = [index for index, (_, text) in enumerate(units) if not text]
    if blank_pages:
        try:
            import pymupdf

            pdf = pymupdf.open(stream=file_bytes, filetype="pdf")
            for index in blank_pages:
                page = pdf.load_page(index)
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                units[index] = (f"PDF第{index + 1}页（OCR）", _ocr_pil_image(image))
            pdf.close()
        except Exception as error:
            raise RuntimeError(f"扫描 PDF 的 OCR 读取失败：{error}") from error
    method = "混合提取：PDF 可复制文本 + OCR" if blank_pages else "规则提取：PDF 可复制文本"
    return units, {"document_type": "PDF", "extraction_method": method}


def _read_image(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    try:
        image = Image.open(BytesIO(file_bytes))
        text = _ocr_pil_image(image)
    except Exception as error:
        raise RuntimeError(f"图片 OCR 读取失败：{error}") from error
    return [("图片 OCR", text)], {"document_type": "图片", "extraction_method": "OCR：图片文字识别"}


def _read_docx(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    document = Document(BytesIO(file_bytes))
    units: list[tuple[str, str]] = []
    for index, paragraph in enumerate(document.paragraphs, start=1):
        text = paragraph.text.strip()
        if text:
            units.append((f"Word正文第{index}段", text))
    for table_index, table in enumerate(document.tables, start=1):
        rows = [tuple(cell.text.strip() for cell in row.cells) for row in table.rows]
        headers = [_cell_text(value) for value in rows[0]] if rows and _looks_like_header(rows[0]) else None
        start = 2 if headers else 1
        for row_index, row in enumerate(rows[start - 1 :], start=start):
            text = _row_text(row, headers)
            if text:
                units.append((f"Word表格{table_index}第{row_index}行", text))
    return units, {"document_type": "Word", "extraction_method": "规则提取：Word 正文或表格"}


def _read_workbook(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    workbook = load_workbook(BytesIO(file_bytes), read_only=True, data_only=False)
    units: list[tuple[str, str]] = []
    for sheet in workbook.worksheets:
        rows = list(sheet.iter_rows(values_only=True))
        first_nonempty = next((row for row in rows if any(_cell_text(value) for value in row)), None)
        headers = [_cell_text(value) for value in first_nonempty] if first_nonempty and _looks_like_header(first_nonempty) else None
        header_index = rows.index(first_nonempty) if headers else -1
        for row_index, row in enumerate(rows, start=1):
            if row_index - 1 == header_index:
                continue
            text = _row_text(row, headers)
            if text:
                units.append((f"工作表“{sheet.title}”第{row_index}行", text))
    return units, {"document_type": "Excel", "extraction_method": "规则提取：Excel 工作表或表格"}


def _read_xls(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    try:
        import xlrd

        workbook = xlrd.open_workbook(file_contents=file_bytes)
    except Exception as error:
        raise RuntimeError(f"旧版 Excel 读取失败：{error}") from error
    units: list[tuple[str, str]] = []
    for sheet in workbook.sheets():
        rows = [tuple(sheet.row_values(index)) for index in range(sheet.nrows)]
        first_nonempty = next((row for row in rows if any(_cell_text(value) for value in row)), None)
        headers = [_cell_text(value) for value in first_nonempty] if first_nonempty and _looks_like_header(first_nonempty) else None
        header_index = rows.index(first_nonempty) if headers else -1
        for row_index, row in enumerate(rows, start=1):
            if row_index - 1 == header_index:
                continue
            text = _row_text(row, headers)
            if text:
                units.append((f"旧版工作表“{sheet.name}”第{row_index}行", text))
    return units, {"document_type": "旧版 Excel", "extraction_method": "规则提取：旧版 Excel 工作表或表格"}


def _read_pptx(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    try:
        from pptx import Presentation

        presentation = Presentation(BytesIO(file_bytes))
    except Exception as error:
        raise RuntimeError(f"PPT 读取失败：{error}") from error
    units: list[tuple[str, str]] = []
    for slide_index, slide in enumerate(presentation.slides, start=1):
        texts: list[str] = []
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False) and shape.text.strip():
                texts.append(shape.text.strip())
            if getattr(shape, "has_table", False):
                table = shape.table
                rows = [tuple(cell.text.strip() for cell in row.cells) for row in table.rows]
                headers = [_cell_text(value) for value in rows[0]] if rows and _looks_like_header(rows[0]) else None
                start = 2 if headers else 1
                texts.extend(_row_text(row, headers) for row in rows[start - 1 :] if _row_text(row, headers))
        if texts:
            units.append((f"PPT第{slide_index}页", "\n".join(texts)))
    return units, {"document_type": "PPT", "extraction_method": "规则提取：PPT 文本或表格"}


def _read_csv(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    decoded = None
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            decoded = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise ValueError("CSV 编码无法识别，请另存为 UTF-8 或 GB18030 后再上传。")
    rows = list(csv.reader(StringIO(decoded)))
    first_nonempty = next((tuple(row) for row in rows if any(_cell_text(value) for value in row)), None)
    headers = [_cell_text(value) for value in first_nonempty] if first_nonempty and _looks_like_header(first_nonempty) else None
    header_index = rows.index(list(first_nonempty)) if headers else -1
    units = []
    for row_index, row in enumerate(rows, start=1):
        if row_index - 1 == header_index:
            continue
        text = _row_text(tuple(row), headers)
        if text:
            units.append((f"CSV第{row_index}行", text))
    return units, {"document_type": "CSV", "extraction_method": "规则提取：CSV 表格"}


def _read_txt(file_bytes: bytes) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            text = ""
    if not text:
        raise ValueError("TXT 编码无法识别，请另存为 UTF-8 或 GB18030 后再上传。")
    units = [(f"TXT第{index}行", line.strip()) for index, line in enumerate(text.splitlines(), start=1) if line.strip()]
    return units, {"document_type": "文本", "extraction_method": "规则提取：TXT 文本"}


def read_document_text(file_bytes: bytes, document_name: str) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    """Return locatable text units for supported local file formats."""
    suffix = Path(document_name).suffix.lower()
    readers = {
        ".pdf": _read_pdf,
        ".docx": _read_docx,
        ".xlsx": _read_workbook,
        ".xlsm": _read_workbook,
        ".xls": _read_xls,
        ".csv": _read_csv,
        ".txt": _read_txt,
        ".pptx": _read_pptx,
        ".png": _read_image,
        ".jpg": _read_image,
        ".jpeg": _read_image,
        ".bmp": _read_image,
        ".tif": _read_image,
        ".tiff": _read_image,
        ".webp": _read_image,
    }
    reader = readers.get(suffix)
    if reader is None:
        supported = "、".join(sorted(SUPPORTED_TEXT_SUFFIXES))
        raise ValueError(f"暂不支持“{suffix or '无扩展名'}”的自动读取。当前可自动读取：{supported}；旧版 Word（.doc）请先另存为 .docx。")
    units, metadata = reader(file_bytes)
    return units, {
        **metadata,
        "page_count": len(units),
        "text_page_count": sum(bool(text.strip()) for _, text in units),
    }
