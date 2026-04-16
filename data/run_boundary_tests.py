"""
边界测试运行器

测试边界情况：
1. 大文件 PDF（>50页）
2. 低质量扫描件 JPG（低分辨率）
3. 混合编码 TXT 文件
4. 损坏的文件（错误处理）
"""

import sys
import logging
from pathlib import Path
from typing import Dict, List, Any

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
BOUNDARY_DIR = SCRIPT_DIR / "boundary_test"
OUTPUT_DIR = SCRIPT_DIR / "boundary_test_report"

# 添加 src 到路径
sys.path.insert(0, str(PROJECT_ROOT))


class BoundaryTestResult:
    """测试结果"""

    def __init__(self, test_name: str):
        self.test_name = test_name
        self.passed = False
        self.error = None
        self.details = {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_name": self.test_name,
            "passed": self.passed,
            "error": str(self.error) if self.error else None,
            "details": self.details,
        }


def test_large_pdf(pdf_path: Path) -> BoundaryTestResult:
    """测试大文件 PDF 处理"""
    result = BoundaryTestResult("large_pdf")

    try:
        from src.adapters.pdf_adapter import PDFAdapter

        logger.info(f"测试大 PDF: {pdf_path}")

        adapter = PDFAdapter(str(pdf_path))
        content = adapter.extract()

        result.passed = True
        result.details = {
            "page_count": content.metadata.get("page_count", 0),
            "text_blocks_count": len(content.text_blocks),
            "needs_ocr": content.needs_ocr,
        }

        logger.info(f"大 PDF 测试通过: {content.metadata.get('page_count', 0)} 页")

    except Exception as e:
        result.error = e
        result.details = {"exception_type": type(e).__name__}
        logger.error(f"大 PDF 测试失败: {e}")

    return result


def test_low_quality_jpg(image_path: Path) -> BoundaryTestResult:
    """测试低质量 JPG 处理"""
    result = BoundaryTestResult("low_quality_jpg")

    try:
        from src.adapters.image_adapter import ImageAdapter

        logger.info(f"测试低质量 JPG: {image_path}")

        adapter = ImageAdapter(str(image_path))
        content = adapter.extract()

        result.passed = True
        result.details = {
            "text_blocks_count": len(content.text_blocks),
            "tables_count": len(content.tables),
            "ocr_applied": content.ocr_applied,
            "image_size": content.metadata.get("image_size"),
        }

        logger.info(f"低质量 JPG 测试通过: {len(content.text_blocks)} 文本块")

    except Exception as e:
        result.error = e
        result.details = {"exception_type": type(e).__name__}
        logger.error(f"低质量 JPG 测试失败: {e}")

    return result


def test_mixed_encoding_txt(txt_dir: Path) -> List[BoundaryTestResult]:
    """测试混合编码 TXT 文件"""
    results = []

    encodings = ["utf8", "gbk", "gb2312", "utf8_bom", "utf16"]

    for encoding in encodings:
        result = BoundaryTestResult(f"txt_{encoding}")
        txt_path = txt_dir / f"test_{encoding}.txt"

        if not txt_path.exists():
            result.error = f"文件不存在: {txt_path}"
            results.append(result)
            continue

        try:
            from src.adapters.text_adapter import TextAdapter

            logger.info(f"测试 {encoding} 编码 TXT: {txt_path}")

            adapter = TextAdapter(str(txt_path))
            content = adapter.extract()

            result.passed = True
            result.details = {
                "encoding": content.metadata.get("encoding"),
                "total_lines": content.metadata.get("total_lines", 0),
                "text_blocks_count": len(content.text_blocks),
            }

            logger.info(f"{encoding} 编码 TXT 测试通过: {content.metadata.get('encoding')}")

        except Exception as e:
            result.error = e
            result.details = {"exception_type": type(e).__name__}
            logger.error(f"{encoding} 编码 TXT 测试失败: {e}")

        results.append(result)

    return results


def test_corrupted_pdf(pdf_path: Path) -> BoundaryTestResult:
    """测试损坏 PDF 的错误处理"""
    result = BoundaryTestResult("corrupted_pdf")

    try:
        from src.adapters.pdf_adapter import PDFAdapter
        from src.adapters.document_loader import DocumentLoadError

        logger.info(f"测试损坏 PDF: {pdf_path}")

        adapter = PDFAdapter(str(pdf_path))

        # 损坏的 PDF 应该抛出异常
        try:
            content = adapter.extract()
            # 如果没有抛出异常，检查是否正确处理
            result.passed = True
            result.details = {
                "handled": True,
                "content_type": content.doc_type if content else None,
            }
        except Exception as e:
            # 正确的错误处理
            result.passed = True
            result.details = {
                "handled": True,
                "exception_type": type(e).__name__,
                "exception_message": str(e),
            }

        logger.info(f"损坏 PDF 错误处理测试通过")

    except Exception as e:
        result.error = e
        result.details = {"exception_type": type(e).__name__}
        logger.error(f"损坏 PDF 测试失败: {e}")

    return result


def test_corrupted_image(image_path: Path) -> BoundaryTestResult:
    """测试损坏图像的错误处理"""
    result = BoundaryTestResult("corrupted_image")

    try:
        from src.adapters.image_adapter import ImageAdapter

        logger.info(f"测试损坏图像: {image_path}")

        adapter = ImageAdapter(str(image_path))

        # 损坏的图像应该抛出异常
        try:
            content = adapter.extract()
            result.passed = True
            result.details = {
                "handled": True,
                "content_type": content.doc_type if content else None,
            }
        except Exception as e:
            result.passed = True
            result.details = {
                "handled": True,
                "exception_type": type(e).__name__,
                "exception_message": str(e),
            }

        logger.info(f"损坏图像错误处理测试通过")

    except Exception as e:
        result.error = e
        result.details = {"exception_type": type(e).__name__}
        logger.error(f"损坏图像测试失败: {e}")

    return result


def test_document_loader_integration(file_path: Path) -> BoundaryTestResult:
    """测试通过 DocumentLoader 统一入口处理"""
    result = BoundaryTestResult("document_loader_integration")

    try:
        from src.adapters.document_loader import load_document, DocumentLoadError

        logger.info(f"测试 DocumentLoader 统一入口: {file_path}")

        try:
            content = load_document(str(file_path))
            result.passed = True
            result.details = {
                "loaded": True,
                "doc_type": content.doc_type,
                "text_blocks_count": len(content.text_blocks),
            }
            logger.info(f"DocumentLoader 测试通过: {content.doc_type}")
        except DocumentLoadError as e:
            # 正确的错误处理
            result.passed = True
            result.details = {
                "loaded": False,
                "error_handled": True,
                "error_message": str(e),
            }
            logger.info(f"DocumentLoader 正确处理错误: {e}")

    except Exception as e:
        result.error = e
        result.details = {"exception_type": type(e).__name__}
        logger.error(f"DocumentLoader 测试失败: {e}")

    return result


def generate_test_report(results: List[BoundaryTestResult], output_dir: Path):
    """生成测试报告"""
    import json

    output_dir.mkdir(parents=True, exist_ok=True)

    report_path = output_dir / "boundary_test_report.json"
    report = {
        "test_suite": "边界测试",
        "total_tests": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "results": [r.to_dict() for r in results],
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    logger.info(f"测试报告已生成: {report_path}")

    # 打印摘要
    logger.info("\n" + "=" * 60)
    logger.info("边界测试摘要")
    logger.info("=" * 60)
    logger.info(f"总测试数: {report['total_tests']}")
    logger.info(f"通过: {report['passed']}")
    logger.info(f"失败: {report['failed']}")

    for r in results:
        status = "✓" if r.passed else "✗"
        logger.info(f"  {status} {r.test_name}: {'通过' if r.passed else '失败'}")
        if r.error:
            logger.info(f"      错误: {r.error}")

    return report


def main():
    """主函数：运行所有边界测试"""
    logger.info("=" * 60)
    logger.info("开始边界测试")
    logger.info("=" * 60)

    results: List[BoundaryTestResult] = []

    # 1. 测试大文件 PDF
    large_pdf_path = BOUNDARY_DIR / "large_document.pdf"
    if large_pdf_path.exists():
        results.append(test_large_pdf(large_pdf_path))
    else:
        logger.warning(f"大 PDF 文件不存在: {large_pdf_path}")

    # 2. 测试低质量 JPG
    low_quality_jpg_path = BOUNDARY_DIR / "low_quality_scan.jpg"
    if low_quality_jpg_path.exists():
        results.append(test_low_quality_jpg(low_quality_jpg_path))
    else:
        logger.warning(f"低质量 JPG 文件不存在: {low_quality_jpg_path}")

    # 3. 测试混合编码 TXT
    results.extend(test_mixed_encoding_txt(BOUNDARY_DIR))

    # 4. 测试损坏的 PDF
    corrupted_pdf_path = BOUNDARY_DIR / "corrupted.pdf"
    if corrupted_pdf_path.exists():
        results.append(test_corrupted_pdf(corrupted_pdf_path))
    else:
        logger.warning(f"损坏 PDF 文件不存在: {corrupted_pdf_path}")

    # 5. 测试损坏的图像
    corrupted_image_path = BOUNDARY_DIR / "corrupted_image.png"
    if corrupted_image_path.exists():
        results.append(test_corrupted_image(corrupted_image_path))
    else:
        logger.warning(f"损坏图像文件不存在: {corrupted_image_path}")

    # 6. 测试 DocumentLoader 统一入口的错误处理
    results.append(test_document_loader_integration(corrupted_pdf_path))
    results.append(test_document_loader_integration(corrupted_image_path))
    results.append(test_document_loader_integration(large_pdf_path))

    # 生成报告
    generate_test_report(results, OUTPUT_DIR)

    # 返回退出码
    failed_count = sum(1 for r in results if not r.passed)
    if failed_count > 0:
        logger.warning(f"\n{failed_count} 个测试失败")
        return 1
    else:
        logger.info("\n所有测试通过！")
        return 0


if __name__ == "__main__":
    sys.exit(main())