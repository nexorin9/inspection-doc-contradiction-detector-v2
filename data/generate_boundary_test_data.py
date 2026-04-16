"""
生成边界测试数据

为 inspection-doc-contradiction-detector-v2 生成边界测试数据：
1. 大文件 PDF（>50页）
2. 低质量扫描件 JPG（低分辨率）
3. 混合编码 TXT 文件
"""

import logging
import os
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).parent
BOUNDARY_DIR = SCRIPT_DIR / "boundary_test"


def generate_large_pdf(output_path: Path, num_pages: int = 60):
    """生成大文件 PDF（>50页）"""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from reportlab.lib.units import cm
    except ImportError:
        logger.warning("reportlab 未安装，跳过大 PDF 生成")
        return {"error": "reportlab not installed"}

    c = canvas.Canvas(str(output_path), pagesize=A4)
    width, height = A4

    for page_num in range(1, num_pages + 1):
        # 标题
        c.setFont("Helvetica-Bold", 16)
        c.drawString(2*cm, height - 3*cm, f"迎检材料 - 第 {page_num} 页")

        # 内容
        c.setFont("Helvetica", 12)
        y = height - 5*cm
        lines = [
            f"科室：内科",
            f"检查日期：2024-03-01",
            "",
            "质量指标：",
            f"1. 住院死亡率：5.2%",
            f"2. 床位使用率：92.5%",
            f"3. 平均住院天数：7.5天",
            f"4. 院内感染发生率：0.8%",
            "",
            "问题整改情况：",
            "本期检查未发现重大问题，各项指标均符合要求。",
            "继续保持对医疗质量的高度重视。",
            "",
            f"第 {page_num} 页 / 共 {num_pages} 页",
        ]

        for line in lines:
            c.drawString(2*cm, y, line)
            y -= 0.7*cm

            if y < 3*cm:
                break

        c.showPage()

    c.save()
    logger.info(f"生成大 PDF: {output_path} ({num_pages} 页)")
    return {"success": True, "path": str(output_path), "pages": num_pages}


def generate_low_quality_jpg(output_path: Path, dpi: int = 72, quality: int = 50):
    """生成低质量 JPG 扫描件"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.warning("Pillow 未安装，跳过低质量 JPG 生成")
        return {"error": "Pillow not installed"}

    # 低分辨率（模拟手机拍照扫描件）
    width, height = dpi * 8, dpi * 11  # 近似 A4 比例但低 DPI
    img = Image.new("RGB", (width, height), color="white")
    draw = ImageDraw.Draw(img)

    # 尝试使用系统字体
    try:
        font_title = ImageFont.truetype("msyh.ttc", int(dpi * 0.3))
        font_normal = ImageFont.truetype("msyh.ttc", int(dpi * 0.15))
    except:
        font_title = ImageFont.load_default()
        font_normal = ImageFont.load_default()

    y = int(dpi * 0.5)

    # 标题（模拟模糊）
    draw.text((width // 4, y), "内科自查报告", fill="black", font=font_title)
    y += int(dpi * 0.8)

    # 添加模糊噪点
    import random
    random.seed(42)
    for _ in range(width * height // 20):
        x = random.randint(0, width)
        y_pos = random.randint(0, height)
        draw.point((x, y_pos), fill=(random.randint(180, 220),)*3)

    # 添加一些线条（模拟扫描线条）
    for i in range(5):
        draw.line([(0, y_pos + i*20), (width, y_pos + i*20)], fill=(200, 200, 200), width=1)

    # 文字内容
    content_lines = [
        "科室：内科",
        "检查日期：2024-03-01",
        "",
        "住院死亡率：5.2%",
        "床位使用率：92.5%",
        "平均住院天数：7.5天",
    ]

    y = int(dpi * 2)
    for line in content_lines:
        draw.text((int(dpi * 0.5), y), line, fill="black", font=font_normal)
        y += int(dpi * 0.4)

    # 保存为低质量 JPG
    img.save(str(output_path), "JPEG", quality=quality, optimize=False)
    logger.info(f"生成低质量 JPG: {output_path} (DPI: {dpi}, quality: {quality})")
    return {"success": True, "path": str(output_path), "dpi": dpi, "quality": quality}


def generate_mixed_encoding_txt_files(output_dir: Path):
    """生成混合编码 TXT 文件"""
    encodings = {
        "utf8": "utf-8",
        "gbk": "gbk",
        "gb2312": "gb2312",
        "utf8_bom": "utf-8-sig",
        "utf16": "utf-16",
    }

    results = {}

    for name, encoding in encodings.items():
        output_path = output_dir / f"test_{name}.txt"
        content = (
            "内科自查报告\n"
            "============\n"
            "科室：内科\n"
            "日期：2024-03-01\n"
            "\n"
            "质量指标：\n"
            "1. 住院死亡率：5.2%\n"
            "2. 床位使用率：92.5%\n"
            "3. 平均住院天数：7.5天\n"
            "\n"
            "检查结论：\n"
            "本期检查各项指标符合要求，继续保持。\n"
        )

        try:
            with open(output_path, "w", encoding=encoding) as f:
                f.write(content)
            logger.info(f"生成 {encoding} 编码文件: {output_path}")
            results[name] = {"success": True, "path": str(output_path), "encoding": encoding}
        except Exception as e:
            logger.error(f"生成 {encoding} 编码文件失败: {e}")
            results[name] = {"error": str(e)}

    return results


def generate_corrupted_pdf(output_path: Path):
    """生成损坏的 PDF 文件"""
    try:
        with open(output_path, "wb") as f:
            f.write(b"%PDF-1.4\n")
            f.write(b"% corrupted content \n")
            f.write(b"xref\n")
            f.write(b"trailer\n")
        logger.info(f"生成损坏 PDF: {output_path}")
        return {"success": True, "path": str(output_path)}
    except Exception as e:
        logger.error(f"生成损坏 PDF 失败: {e}")
        return {"error": str(e)}


def generate_corrupted_image(output_path: Path):
    """生成损坏的图像文件"""
    try:
        # 写入看似图像但实际损坏的内容
        with open(output_path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")  # PNG 头
            f.write(b"corrupted image data")
        logger.info(f"生成损坏图像: {output_path}")
        return {"success": True, "path": str(output_path)}
    except Exception as e:
        logger.error(f"生成损坏图像失败: {e}")
        return {"error": str(e)}


def main():
    """主函数：生成所有边界测试数据"""
    logger.info("=" * 60)
    logger.info("开始生成边界测试数据")
    logger.info("=" * 60)

    BOUNDARY_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 大文件 PDF
    large_pdf_result = generate_large_pdf(BOUNDARY_DIR / "large_document.pdf", num_pages=60)
    if "error" in large_pdf_result:
        logger.warning(f"大 PDF 生成失败: {large_pdf_result['error']}")

    # 2. 低质量 JPG
    low_quality_jpg_result = generate_low_quality_jpg(
        BOUNDARY_DIR / "low_quality_scan.jpg",
        dpi=72,
        quality=50
    )
    if "error" in low_quality_jpg_result:
        logger.warning(f"低质量 JPG 生成失败: {low_quality_jpg_result['error']}")

    # 3. 混合编码 TXT
    txt_results = generate_mixed_encoding_txt_files(BOUNDARY_DIR)
    for name, result in txt_results.items():
        if "error" in result:
            logger.warning(f"TXT ({name}) 生成失败: {result['error']}")

    # 4. 损坏的文件（用于测试错误处理）
    corrupted_pdf_result = generate_corrupted_pdf(BOUNDARY_DIR / "corrupted.pdf")
    corrupted_img_result = generate_corrupted_image(BOUNDARY_DIR / "corrupted_image.png")

    logger.info("\n" + "=" * 60)
    logger.info("边界测试数据生成完成！")
    logger.info(f"数据目录: {BOUNDARY_DIR}")
    logger.info("=" * 60)

    # 打印目录结构
    logger.info("\n生成的文件：")
    for item in sorted(BOUNDARY_DIR.iterdir()):
        size = item.stat().st_size
        logger.info(f"  📄 {item.name} ({size} bytes)")


if __name__ == "__main__":
    main()