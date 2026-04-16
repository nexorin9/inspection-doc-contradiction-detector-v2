"""
统一文档提取入口

提供 load_document() 统一接口，自动路由到对应适配器，
并对 needs_ocr 的文档自动触发 OCR 流程。
"""

import logging
import tempfile
from pathlib import Path
from typing import Union, List, Dict, Any, Optional

from .base import DocumentContent, TextBlock, Table, TableCell
from .registry import AdapterRegistry

logger = logging.getLogger(__name__)


class DocumentLoadError(Exception):
    """文档加载异常"""
    pass


class OCREngineError(Exception):
    """OCR 引擎异常"""
    pass


def load_document(
    file_path: str,
    force_ocr: bool = False,
    ocr_language: str = "ch",
) -> DocumentContent:
    """
    加载文档（统一入口）

    自动根据文件扩展名路由到对应适配器，
    对于 needs_ocr 的文档（如扫描件 PDF），自动触发 OCR。

    Args:
        file_path: 文档文件路径
        force_ocr: 是否强制使用 OCR（即使有文字层也做 OCR）
        ocr_language: OCR 语言设置，默认中文 ("ch")

    Returns:
        DocumentContent: 统一格式的文档内容

    Raises:
        DocumentLoadError: 文档加载失败
        OCREngineError: OCR 处理失败
    """
    path = Path(file_path)

    if not path.exists():
        raise DocumentLoadError(f"文件不存在: {file_path}")

    # 确保适配器注册表已初始化
    # 确保适配器注册表已初始化
    AdapterRegistry.initialize()
    if not AdapterRegistry.is_supported(str(path)):
        supported = AdapterRegistry.get_supported_extensions()
        raise DocumentLoadError(
            f"不支持的文件类型: {path.suffix}。"
            f"支持的类型: {', '.join(supported)}"
        )

    logger.info(f"开始加载文档: {path.name}")

    try:
        # 首次提取（文本层）
        doc_content = AdapterRegistry.load_document(str(path))
    except Exception as e:
        logger.error(f"文档提取失败: {e}")
        raise DocumentLoadError(f"文档提取失败: {e}")

    # 处理 needs_ocr 的情况
    if _needs_ocr_processing(doc_content, force_ocr):
        doc_content = _apply_ocr_to_document(doc_content, ocr_language)

    logger.info(
        f"文档加载完成: {path.name}, "
        f"doc_type={doc_content.doc_type}, "
        f"text_blocks={len(doc_content.text_blocks)}, "
        f"tables={len(doc_content.tables)}, "
        f"needs_ocr={doc_content.needs_ocr}, "
        f"ocr_applied={doc_content.ocr_applied}"
    )

    return doc_content


def load_documents_batch(
    file_paths: List[str],
    force_ocr: bool = False,
    ocr_language: str = "ch",
    stop_on_error: bool = False,
    max_workers: int = 1,
) -> List[DocumentContent]:
    """
    批量加载文档（支持并发）

    Args:
        file_paths: 文档文件路径列表
        force_ocr: 是否强制使用 OCR
        ocr_language: OCR 语言设置
        stop_on_error: 遇到错误是否停止
        max_workers: 最大并发数，默认为 1（顺序执行）

    Returns:
        成功加载的文档内容列表
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    results: List[DocumentContent] = []
    errors: List[Dict[str, Any]] = []

    def _load_single(file_path: str) -> tuple:
        """单文档加载任务"""
        try:
            doc = load_document(file_path, force_ocr=force_ocr, ocr_language=ocr_language)
            return (file_path, doc, None)
        except Exception as e:
            logger.error(f"加载文档失败 {file_path}: {e}")
            return (file_path, None, str(e))

    if max_workers <= 1:
        # 顺序执行
        for file_path in file_paths:
            _, doc, error = _load_single(file_path)
            if doc is not None:
                results.append(doc)
            else:
                errors.append({"file_path": file_path, "error": error})
                if stop_on_error:
                    raise DocumentLoadError(
                        f"批量加载中断于: {file_path}", errors=errors
                    )
    else:
        # 并发执行
        logger.info(f"并发加载文档: max_workers={max_workers}")
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_load_single, fp): fp for fp in file_paths
            }
            for future in as_completed(futures):
                file_path, doc, error = future.result()
                if doc is not None:
                    results.append(doc)
                else:
                    errors.append({"file_path": file_path, "error": error})
                    if stop_on_error:
                        # 取消剩余任务
                        for f in futures:
                            f.cancel()
                        raise DocumentLoadError(
                            f"批量加载中断于: {file_path}", errors=errors
                        )

    if errors:
        logger.warning(
            f"批量加载完成，{len(results)} 成功，{len(errors)} 失败"
        )
    else:
        logger.info(f"批量加载完成: {len(results)} 个文档")

    return results


def load_directory(
    directory_path: str,
    recursive: bool = True,
    extensions: Optional[List[str]] = None,
    force_ocr: bool = False,
    ocr_language: str = "ch",
    max_workers: int = 1,
) -> List[DocumentContent]:
    """
    加载目录下的所有支持文档

    Args:
        directory_path: 目录路径
        recursive: 是否递归子目录
        extensions: 只加载指定扩展名（如 ["docx", "pdf"]），None 表示全部
        force_ocr: 是否强制使用 OCR
        ocr_language: OCR 语言设置
        max_workers: 最大并发数，默认为 1（顺序执行）

    Returns:
        文档内容列表
    """
    dir_path = Path(directory_path)

    if not dir_path.is_dir():
        raise DocumentLoadError(f"目录不存在或不是有效目录: {directory_path}")

    # 收集文件
    files_to_load: List[Path] = []
    pattern = "**/*" if recursive else "*"

    for path in dir_path.glob(pattern):
        if path.is_file():
            if extensions is None or path.suffix.lstrip(".").lower() in extensions:
                files_to_load.append(path)

    logger.info(
        f"找到 {len(files_to_load)} 个文件待加载: {dir_path}"
    )

    # 批量加载
    return load_documents_batch(
        [str(p) for p in files_to_load],
        force_ocr=force_ocr,
        ocr_language=ocr_language,
        max_workers=max_workers,
    )


def _needs_ocr_processing(doc_content: DocumentContent, force_ocr: bool) -> bool:
    """
    判断是否需要进行 OCR 处理

    Args:
        doc_content: 文档内容对象
        force_ocr: 是否强制 OCR

    Returns:
        bool: 是否需要 OCR
    """
    if force_ocr:
        return True

    if doc_content.needs_ocr and not doc_content.ocr_applied:
        return True

    return False


def _apply_ocr_to_document(
    doc_content: DocumentContent,
    ocr_language: str = "ch",
) -> DocumentContent:
    """
    对文档应用 OCR 处理

    对于 PDF 扫描件：将每页转为图像后 OCR
    对于已有图像内容但未 OCR 的文档：直接调用 OCR

    Args:
        doc_content: 文档内容对象
        ocr_language: OCR 语言设置

    Returns:
        应用 OCR 后的文档内容
    """
    logger.info(f"开始 OCR 处理: {doc_content.source_path}")

    try:
        # 延迟导入避免循环依赖
        from .image_adapter import ImageAdapter
    except ImportError:
        logger.error("ImageAdapter 导入失败，无法进行 OCR 处理")
        raise OCREngineError("OCR 适配器加载失败")

    source_path = Path(doc_content.source_path)
    ext = source_path.suffix.lower()

    # 对于 PDF，需要将每页转为图像
    if ext == ".pdf":
        return _apply_ocr_to_pdf(doc_content, ocr_language)
    else:
        # 对于图像文件，直接用 ImageAdapter 重新处理
        return _apply_ocr_image(doc_content, ocr_language)


def _apply_ocr_to_pdf(
    doc_content: DocumentContent,
    ocr_language: str,
) -> DocumentContent:
    """
    对 PDF 文档应用 OCR（将每页转为图像）

    Args:
        doc_content: PDF 文档内容
        ocr_language: OCR 语言设置

    Returns:
        OCR 后的文档内容
    """
    try:
        from PyPDF2 import PdfReader
    except ImportError:
        raise OCREngineError("PyPDF2 未安装，无法处理 PDF OCR")

    import numpy as np
    from PIL import Image

    # 尝试初始化 OCR 引擎
    ocr_engine = None
    use_rapid = False

    try:
        from paddleocr import PaddleOCR
        ocr_engine = PaddleOCR(
            use_angle_cls=True,
            lang=ocr_language,
            use_gpu=False,
            show_log=False,
            table=True,
        )
        logger.info("PaddleOCR 引擎初始化成功")
    except ImportError:
        logger.warning("PaddleOCR 初始化失败，将尝试 RapidOCR")

    source_path = Path(doc_content.source_path)

    try:
        reader = PdfReader(str(source_path))
    except Exception as e:
        raise OCREngineError(f"PDF 读取失败: {e}")

    all_text_blocks: List[TextBlock] = []
    all_tables: List[Table] = []

    # 创建临时目录用于存储页面图像
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        for page_num, page in enumerate(reader.pages):
            try:
                # 将页面转为图像
                page_image_path = tmp_path / f"page_{page_num + 1}.png"

                # 尝试使用 PyMuPDF
                try:
                    import fitz  # PyMuPDF
                    pdf_doc = fitz.open(str(source_path))
                    page_obj = pdf_doc[page_num]
                    pix = page_obj.get_pixmap(dpi=200)
                    pix.save(str(page_image_path))
                    pdf_doc.close()
                except ImportError:
                    # 后备：使用 pdf2image
                    try:
                        from pdf2image import convert_from_path
                        images = convert_from_path(
                            str(source_path),
                            dpi=200,
                            first_page=page_num + 1,
                            last_page=page_num + 1
                        )
                        if images:
                            images[0].save(str(page_image_path), "PNG")
                    except ImportError:
                        logger.warning("PDF 转图像失败，跳过此页")
                        continue

                # 对图像进行 OCR
                with Image.open(page_image_path) as img:
                    if img.mode != "RGB":
                        img = img.convert("RGB")
                    img_array = np.array(img)

                # 使用 OCR 引擎提取
                if ocr_engine:
                    result = ocr_engine.ocr(img_array, cls=True)
                    text_blocks, tables = _parse_paddleocr_result(result, page_num + 1)
                else:
                    # 使用 RapidOCR
                    from rapidocr_onnxruntime import RapidOCR
                    rapid_ocr = RapidOCR()
                    result, elapse = rapid_ocr(img_array)
                    text_blocks, tables = _parse_rapidocr_result(result, page_num + 1)

                all_text_blocks.extend(text_blocks)
                all_tables.extend(tables)

                logger.debug(f"第 {page_num + 1} 页 OCR 完成: {len(text_blocks)} 文本块")

            except Exception as e:
                logger.warning(f"第 {page_num + 1} 页 OCR 处理失败: {e}")
                continue

    # 更新文档内容
    doc_content.text_blocks = all_text_blocks
    doc_content.tables = all_tables
    doc_content.needs_ocr = False
    doc_content.ocr_applied = True
    doc_content.metadata["ocr_applied"] = True
    doc_content.metadata["ocr_language"] = ocr_language

    logger.info(
        f"PDF OCR 完成: {len(reader.pages)} 页, "
        f"{len(all_text_blocks)} 文本块, {len(all_tables)} 表格"
    )

    return doc_content


def _apply_ocr_image(
    doc_content: DocumentContent,
    ocr_language: str,
) -> DocumentContent:
    """
    对图像文档应用 OCR

    Args:
        doc_content: 图像文档内容
        ocr_language: OCR 语言设置

    Returns:
        OCR 后的文档内容
    """
    try:
        from .image_adapter import ImageAdapter
    except ImportError:
        raise OCREngineError("ImageAdapter 导入失败")

    source_path = Path(doc_content.source_path)

    # 直接使用 ImageAdapter 重新提取
    adapter = ImageAdapter(str(source_path))
    ocr_result = adapter.extract()

    # 替换内容
    doc_content.text_blocks = ocr_result.text_blocks
    doc_content.tables = ocr_result.tables
    doc_content.needs_ocr = False
    doc_content.ocr_applied = True
    doc_content.metadata["ocr_applied"] = True
    doc_content.metadata["ocr_engine"] = ocr_result.metadata.get("ocr_engine")
    doc_content.metadata["ocr_language"] = ocr_language

    return doc_content


def _parse_paddleocr_result(result, page_num: int = 1) -> tuple:
    """
    解析 PaddleOCR 输出结果

    Args:
        result: PaddleOCR 返回的原始结果
        page_num: 页码

    Returns:
        (text_blocks, tables) 元组
    """
    text_blocks: List[TextBlock] = []
    tables: List[Table] = []

    if result is None or not result:
        return text_blocks, tables

    # PaddleOCR 返回格式: [[页面, [检测结果]], ...]
    for page_idx, page_result in enumerate(result):
        if page_result is None:
            continue

        # 检查是否是表格识别结果
        if isinstance(page_result, dict) and "table" in page_result:
            table_result = page_result["table"]
            if table_result:
                table_cells = []
                for cell_info in table_result:
                    bbox, text = cell_info[0], cell_info[1]
                    row, col = cell_info[2] if len(cell_info) > 2 else (0, 0)
                    table_cells.append(
                        TableCell(
                            row=int(row),
                            col=int(col),
                            text=text,
                            bbox=tuple(bbox) if bbox else None,
                        )
                    )
                if table_cells:
                    max_row = max(c.row for c in table_cells) + 1
                    max_col = max(c.col for c in table_cells) + 1
                    tables.append(
                        Table(rows=max_row, cols=max_col, cells=table_cells)
                    )
        elif isinstance(page_result, list):
            for line_result in page_result:
                if not line_result:
                    continue
                bbox, text_conf = line_result[0], line_result[1]
                text = text_conf[0] if isinstance(text_conf, (list, tuple)) else text_conf
                confidence = (
                    float(text_conf[1]) if isinstance(text_conf, (list, tuple)) and len(text_conf) > 1 else None
                )
                text_blocks.append(
                    TextBlock(
                        text=text,
                        bbox=tuple(bbox) if bbox else None,
                        confidence=confidence,
                        page_num=page_num,
                    )
                )

    return text_blocks, tables


def _parse_rapidocr_result(result, page_num: int = 1) -> tuple:
    """
    解析 RapidOCR 输出结果

    Args:
        result: RapidOCR 返回的原始结果
        page_num: 页码

    Returns:
        (text_blocks, tables) 元组
    """
    text_blocks: List[TextBlock] = []
    tables: List[Table] = []

    if result is None:
        return text_blocks, tables

    # RapidOCR 返回格式: [box, text, confidence]
    for item in result:
        if not item or len(item) < 2:
            continue

        box = item[0] if len(item) > 0 else None
        text = item[1] if len(item) > 1 else ""
        confidence = float(item[2]) if len(item) > 2 and item[2] else None

        if not text or not text.strip():
            continue

        bbox = None
        if box and len(box) == 4:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            bbox = (min(xs), min(ys), max(xs), max(ys))

        text_blocks.append(
            TextBlock(
                text=text,
                bbox=bbox,
                confidence=confidence,
                page_num=page_num,
            )
        )

    return text_blocks, tables
