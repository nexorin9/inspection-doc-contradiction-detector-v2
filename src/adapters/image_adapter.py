"""
图像/扫描件 OCR 适配器

使用 PaddleOCR 处理图像和扫描件，支持多语言识别和表格结构还原。
支持纸质拍照件自动方向校正和倾斜角检测。
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image, ImageOps
import numpy as np

from .base import BaseAdapter, DocumentContent, TextBlock, Table, TableCell

logger = logging.getLogger(__name__)


# EXIF 方向值到旋转角度的映射
EXIF_ORIENTATION_MAP = {
    2: 0,      # 左右翻转
    3: 180,    # 旋转180度
    4: 0,      # 上下翻转
    5: 0,      # 先左右翻转，再旋转270度
    6: 270,    # 旋转270度
    7: 0,      # 先左右翻转，再旋转90度
    8: 90,     # 旋转90度
}


class ImageAdapter(BaseAdapter):
    """
    图像/扫描件 OCR 适配器

    使用 PaddleOCR 提取图像中的文字和表格结构。
    """

    supported_extensions = ["jpg", "jpeg", "png", "bmp", "tiff"]

    def __init__(self, file_path: str):
        """
        初始化图像适配器

        Args:
            file_path: 图像文件路径
        """
        super().__init__(file_path)
        self._ocr_engine = None

    def _get_ocr_engine(self):
        """
        懒加载 OCR 引擎

        Returns:
            PaddleOCR 引擎实例
        """
        if self._ocr_engine is None:
            try:
                from paddleocr import PaddleOCR

                self._ocr_engine = PaddleOCR(
                    use_angle_cls=True,
                    lang="ch",
                    use_gpu=False,
                    show_log=False,
                    table=True,  # 启用表格识别
                )
                logger.info("PaddleOCR 引擎初始化成功")
            except ImportError:
                logger.warning("PaddleOCR 未安装，尝试使用 RapidOCR")
                try:
                    from rapidocr_onnxruntime import RapidOCR

                    self._ocr_engine = RapidOCR()
                    self._ocr_engine._backend = "rapidocr"
                    logger.info("RapidOCR 引擎初始化成功")
                except ImportError:
                    logger.error("未找到可用的 OCR 引擎（PaddleOCR 或 RapidOCR）")
                    raise ImportError(
                        "请安装 PaddleOCR 或 RapidOCR: pip install paddleocr rapidocr_onnxruntime"
                    )
        return self._ocr_engine

    def _get_exif_orientation(self, img: Image.Image) -> Optional[int]:
        """
        获取图像的 EXIF 方向信息

        Args:
            img: PIL Image 对象

        Returns:
            EXIF 方向值，如果没有则返回 None
        """
        try:
            exif = img.getexif()
            if exif:
                return exif.get(0x0112)  # EXIF Tag 0x0112 = Orientation
        except Exception:
            pass
        return None

    def _correct_exif_orientation(self, img: Image.Image) -> Tuple[Image.Image, bool]:
        """
        根据 EXIF 方向信息自动校正图像方向

        Args:
            img: PIL Image 对象

        Returns:
            (校正后的图像, 是否进行了校正)
        """
        orientation = self._get_exif_orientation(img)
        if not orientation or orientation == 1:
            return img, False

        # 根据方向值旋转图像
        rotation_degrees = EXIF_ORIENTATION_MAP.get(orientation, 0)
        if rotation_degrees == 0:
            # 处理需要翻转的情况
            if orientation == 2:
                img = ImageOps.mirror(img)
            elif orientation == 4:
                img = ImageOps.flip(img)
            elif orientation == 5:
                img = ImageOps.mirror(img)
                img = img.rotate(270, expand=True)
            elif orientation == 7:
                img = ImageOps.mirror(img)
                img = img.rotate(90, expand=True)
            else:
                return img, False
            return img, True
        else:
            img = img.rotate(rotation_degrees, expand=True)
            return img, True

    def _detect_skew_angle(self, img_array: np.ndarray) -> float:
        """
        使用霍夫变换检测图像倾斜角度

        Args:
            img_array: 图像 numpy 数组（RGB）

        Returns:
            倾斜角度（度），0 表示无明显倾斜
        """
        try:
            import cv2

            # 转换为灰度图
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)

            # 使用 Canny 边缘检测
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)

            # 使用霍夫变换检测直线
            lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

            if lines is None or len(lines) == 0:
                return 0.0

            # 计算所有检测到的直线的角度
            angles = []
            for line in lines[:100]:  # 最多取100条直线
                rho, theta = line[0]
                # 将 theta 转换为角度（0-180度）
                angle = (theta * 180 / np.pi) - 90  # 转换为相对于水平线的角度
                angles.append(angle)

            # 使用中位数来减少噪声影响
            if angles:
                median_angle = np.median(angles)
                # 如果角度接近0或90，返回0（认为是水平的）
                if abs(median_angle) < 0.5 or abs(median_angle) > 89.5:
                    return 0.0
                return float(median_angle)

            return 0.0
        except ImportError:
            logger.warning("OpenCV 未安装，跳过倾斜角检测")
            return 0.0
        except Exception as e:
            logger.warning(f"倾斜角检测失败: {e}")
            return 0.0

    def _rotate_image(self, img: Image.Image, angle: float) -> Image.Image:
        """
        旋转图像指定角度

        Args:
            img: PIL Image 对象
            angle: 旋转角度（度），正值为逆时针

        Returns:
            旋转后的图像
        """
        # 使用 BICUBIC 插值，expand=True 防止裁剪
        return img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=(255, 255, 255))

    def preprocess_image(self, img: Image.Image) -> Tuple[Image.Image, Dict[str, Any]]:
        """
        图像预处理：方向校正和倾斜检测

        Args:
            img: PIL Image 对象

        Returns:
            (预处理后的图像, 预处理元信息)
        """
        meta = {
            "exif_corrected": False,
            "exif_orientation": None,
            "skew_detected": False,
            "skew_angle": 0.0,
            "total_rotation": 0.0,
        }

        # Step 1: EXIF 方向校正
        img, exif_corrected = self._correct_exif_orientation(img)
        if exif_corrected:
            orientation = self._get_exif_orientation(img)
            meta["exif_corrected"] = True
            meta["exif_orientation"] = orientation
            logger.info(f"EXIF 方向校正完成，原始方向值: {orientation}")

        # Step 2: 倾斜角检测（仅在 EXIF 未校正时需要）
        if not exif_corrected:
            img_array = np.array(img)
            skew_angle = self._detect_skew_angle(img_array)

            # 仅当倾斜角度超过阈值时才进行校正（阈值1度）
            if abs(skew_angle) > 1.0:
                meta["skew_detected"] = True
                meta["skew_angle"] = skew_angle
                # 倾斜校正：旋转负角度（顺时针旋转以抵消逆时针倾斜）
                img = self._rotate_image(img, -skew_angle)
                meta["total_rotation"] = -skew_angle
                logger.info(f"检测到倾斜角 {skew_angle:.2f} 度，已自动校正")
            else:
                meta["skew_angle"] = skew_angle

        return img, meta

    def extract(self) -> DocumentContent:
        """
        提取图像中的文字和表格

        Returns:
            DocumentContent: 统一格式的文档内容
        """
        logger.info(f"开始 OCR 处理: {self.file_path}")

        # 验证图像文件
        try:
            with Image.open(self.file_path) as img:
                img.verify()
        except Exception as e:
            logger.error(f"图像文件损坏或格式不支持: {e}")
            raise ValueError(f"无法读取图像文件: {self.file_path}")

        # 重新打开用于 OCR
        with Image.open(self.file_path) as img:
            # 转换为 RGB（处理 RGBA 等模式）
            if img.mode != "RGB":
                img = img.convert("RGB")

            # 预处理：方向校正和倾斜检测
            img, preprocess_meta = self.preprocess_image(img)
            img_array = np.array(img)

        ocr_engine = self._get_ocr_engine()

        # 根据 OCR 引擎类型调用对应方法
        if hasattr(ocr_engine, "_backend") and ocr_engine._backend == "rapidocr":
            result, elapse = ocr_engine(img_array)
            text_blocks, tables = self._parse_rapidocr_result(result)
        else:
            result = ocr_engine.ocr(img_array, cls=True)
            text_blocks, tables = self._parse_paddleocr_result(result)

        # 构建 DocumentContent
        doc_content = DocumentContent(
            doc_type="image",
            source_path=str(self.file_path),
            text_blocks=text_blocks,
            tables=tables,
            metadata={
                "image_size": img_array.shape[:2] if hasattr(img_array, "shape") else None,
                "ocr_engine": (
                    "rapidocr"
                    if hasattr(ocr_engine, "_backend") and ocr_engine._backend == "rapidocr"
                    else "paddleocr"
                ),
                "preprocess": preprocess_meta,
            },
            needs_ocr=False,
            ocr_applied=True,
        )

        logger.info(
            f"OCR 完成: {len(text_blocks)} 个文本块, {len(tables)} 个表格"
        )
        return doc_content

    def _parse_paddleocr_result(self, result) -> tuple:
        """
        解析 PaddleOCR 输出结果

        Args:
            result: PaddleOCR 返回的原始结果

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
                # 表格结果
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
                        # 计算表格维度
                        max_row = max(c.row for c in table_cells) + 1
                        max_col = max(c.col for c in table_cells) + 1
                        tables.append(
                            Table(
                                rows=max_row,
                                cols=max_col,
                                cells=table_cells,
                            )
                        )
            elif isinstance(page_result, list):
                # 普通文本结果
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
                            page_num=page_idx + 1,
                        )
                    )

        return text_blocks, tables

    def _parse_rapidocr_result(self, result) -> tuple:
        """
        解析 RapidOCR 输出结果

        Args:
            result: RapidOCR 返回的原始结果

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

            # 跳过空文本
            if not text or not text.strip():
                continue

            # 转换为边界框格式 (x0, y0, x1, y1)
            bbox = None
            if box and len(box) == 4:
                # RapidOCR 的 box 是 4 个点 [(x1,y1), (x2,y2), (x3,y3), (x4,y4)]
                # 转换为 (x0, y0, x1, y1)
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                bbox = (min(xs), min(ys), max(xs), max(ys))

            text_blocks.append(
                TextBlock(
                    text=text,
                    bbox=bbox,
                    confidence=confidence,
                )
            )

        return text_blocks, tables

    def extract_with_layout(self) -> Dict[str, Any]:
        """
        提取图像并保留布局信息（实验性）

        Returns:
            包含布局信息的字典
        """
        ocr_engine = self._get_ocr_engine()

        with Image.open(self.file_path) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")
            img_array = np.array(img)

        if hasattr(ocr_engine, "_backend") and ocr_engine._backend == "rapidocr":
            result, elapse = ocr_engine(img_array)
            blocks = []
            if result:
                for item in result:
                    blocks.append(
                        {
                            "bbox": item[0],
                            "text": item[1],
                            "confidence": item[2],
                        }
                    )
            return {"blocks": blocks, "layout": "linear"}
        else:
            result = ocr_engine.ocr(img_array, cls=True)
            return {"result": result, "layout": "paddleocr"}


# 延迟导入，避免循环依赖
from .registry import AdapterRegistry
AdapterRegistry.register("jpg", ImageAdapter)
AdapterRegistry.register("jpeg", ImageAdapter)
AdapterRegistry.register("png", ImageAdapter)
AdapterRegistry.register("bmp", ImageAdapter)
AdapterRegistry.register("tiff", ImageAdapter)
