"""
生成模拟迎检材料数据集

为 inspection-doc-contradiction-detector-v2 生成测试数据：
- 3个科室（内科、外科、儿科）× 3类文档（自查报告.docx、整改台账.xlsx、纸质拍照件.jpg）
- 每份文档植入 2-3 个矛盾（数值矛盾、时间矛盾、状态矛盾）
- 生成 ground_truth_contradictions.json 标注真实矛盾位置
"""

import json
import logging
import os
import sys
from pathlib import Path
from datetime import date, datetime
from typing import Any

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# 路径配置
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent

# 添加 src 到路径（用于验证导入）
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# ============================================================================
# 科室配置：每个科室的名称、文件名前缀、植入矛盾
# ============================================================================

DEPT_CONFIGS = {
    "dept_a": {
        "name": "内科",
        "prefix": "内科",
        "description": "内科自查材料，含数值矛盾、时间矛盾、状态矛盾",
        "contradictions": [
            {
                "type": "numerical",
                "severity": 4,
                "description": "住院死亡率数值不一致",
                "entities": {
                    "indicator_name": "住院死亡率",
                    "docx_value": "5.2%",
                    "xlsx_calculated": "6.0%",
                    "docx_source": "自查报告.docx 第二节 质量指标汇总",
                    "xlsx_source": "整改台账.xlsx - 质量控制 sheet - 第3行",
                    "calculation": "整改台账中死亡人数12人 / 住院人数200人 = 6.0%",
                },
            },
            {
                "type": "time",
                "severity": 5,
                "description": "整改完成时间早于问题发现时间",
                "entities": {
                    "problem_date_docx": "2024-01-15",
                    "completion_date_xlsx": "2024-01-10",
                    "docx_source": "自查报告.docx 第三节 问题描述段落",
                    "xlsx_source": "整改台账.xlsx - 整改措施 sheet - 完成日期列",
                },
            },
            {
                "type": "status",
                "severity": 3,
                "description": "整改状态与完成时间矛盾",
                "entities": {
                    "status_docx": "已完成",
                    "completion_date_xlsx": "待完成",
                    "docx_source": "自查报告.docx 第三节 持续改进措施状态",
                    "xlsx_source": "整改台账.xlsx - 整改措施 sheet - 状态列",
                },
            },
        ],
    },
    "dept_b": {
        "name": "外科",
        "prefix": "外科",
        "description": "外科自查材料，含数值矛盾、汇总矛盾、状态矛盾",
        "contradictions": [
            {
                "type": "numerical",
                "severity": 3,
                "description": "手术数量不一致",
                "entities": {
                    "indicator_name": "月手术量",
                    "docx_value": "420台",
                    "xlsx_value": "450台",
                    "docx_source": "自查报告.docx 第二节 手术数据汇总",
                    "xlsx_source": "整改台账.xlsx - 手术管理 sheet - 合计行",
                },
            },
            {
                "type": "numerical",
                "severity": 4,
                "description": "平均住院天数不一致",
                "entities": {
                    "indicator_name": "平均住院天数",
                    "docx_value": "8.5天",
                    "xlsx_value": "8.2天",
                    "docx_source": "自查报告.docx 第二节 效率指标",
                    "xlsx_source": "整改台账.xlsx - 效率分析 sheet - 平均住院天数行",
                },
            },
            {
                "type": "status",
                "severity": 3,
                "description": "整改措施状态为已落实但未见具体完成日期",
                "entities": {
                    "status_docx": "已落实",
                    "completion_date_xlsx": "",
                    "docx_source": "自查报告.docx 第三节 整改措施",
                    "xlsx_source": "整改台账.xlsx - 整改措施 sheet - 完成日期列",
                },
            },
        ],
    },
    "dept_c": {
        "name": "儿科",
        "prefix": "儿科",
        "description": "儿科自查材料，含数值矛盾、时间矛盾",
        "contradictions": [
            {
                "type": "numerical",
                "severity": 4,
                "description": "院内感染发生率不一致",
                "entities": {
                    "indicator_name": "院内感染发生率",
                    "docx_value": "2.1%",
                    "xlsx_value": "1.8%",
                    "docx_source": "自查报告.docx 第二节 院感控制指标",
                    "xlsx_source": "整改台账.xlsx - 院感管理 sheet - 感染发生率行",
                },
            },
            {
                "type": "time",
                "severity": 4,
                "description": "完成时间超过计划期限",
                "entities": {
                    "planned_date_docx": "2024-02-28",
                    "completion_date_xlsx": "2024-03-15",
                    "docx_source": "自查报告.docx 第三节 整改计划",
                    "xlsx_source": "整改台账.xlsx - 整改进度 sheet - 实际完成日期",
                },
            },
            {
                "type": "status",
                "severity": 2,
                "description": "整改状态描述不一致",
                "entities": {
                    "status_docx": "部分完成",
                    "status_xlsx": "全部完成",
                    "docx_source": "自查报告.docx 第三节 整改进度",
                    "xlsx_source": "整改台账.xlsx - 整改进度 sheet - 状态列",
                },
            },
        ],
    },
}


def create_sample_dirs(base_dir: Path) -> dict:
    """创建科室目录结构"""
    dirs = {}
    for dept_key in DEPT_CONFIGS.keys():
        dept_dir = base_dir / dept_key
        dept_dir.mkdir(parents=True, exist_ok=True)
        dirs[dept_key] = dept_dir
        logger.info(f"创建目录: {dept_dir}")
    return dirs


def generate_word_doc(output_path: Path, dept_key: str) -> dict:
    """生成自查报告 Word 文档"""
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        logger.warning("python-docx 未安装，跳过 Word 文档生成")
        return {"error": "python-docx not installed"}

    config = DEPT_CONFIGS[dept_key]
    doc = Document()

    # 设置文档标题
    title = doc.add_heading(f"{config['name']}迎检自查报告", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 添加元信息
    doc.add_paragraph(f"科室：{config['name']}")
    doc.add_paragraph(f"编制日期：2024年3月1日")
    doc.add_paragraph(f"编制人：{config['name']}主任")

    # 第一节 科室概况
    doc.add_heading("一、科室概况", level=2)
    doc.add_paragraph(
        f"{config['name']}现有医护人员45人，其中主任医师3人，副主任医师5人，"
        f"主治医师8人，住院医师10人，护理人员19人。编制床位60张，实际开放床位65张。"
    )

    # 第二节 质量指标汇总（植入数值矛盾）
    doc.add_heading("二、质量指标汇总", level=2)

    if dept_key == "dept_a":
        # 数值矛盾：住院死亡率
        doc.add_paragraph(
            "2024年1月，我科质量控制指标如下："
        )
        doc.add_paragraph("住院死亡率：5.2%")
        doc.add_paragraph("住院人数：200人")
        doc.add_paragraph("死亡人数：12人")
        doc.add_paragraph("床位使用率：92.5%")
        doc.add_paragraph("平均住院天数：7.5天")
        doc.add_paragraph("院内感染发生率：0.8%")

    elif dept_key == "dept_b":
        # 数值矛盾：手术量420台
        doc.add_paragraph(
            "2024年2月，外科手术质量指标如下："
        )
        doc.add_paragraph("月手术量：420台")
        doc.add_paragraph("一级手术：85台")
        doc.add_paragraph("二级手术：180台")
        doc.add_paragraph("三级手术：120台")
        doc.add_paragraph("四级手术：35台")
        doc.add_paragraph("手术成功率：99.2%")
        doc.add_paragraph("平均住院天数：8.5天")
        doc.add_paragraph("床位使用率：88.3%")

    elif dept_key == "dept_c":
        # 数值矛盾：院内感染发生率
        doc.add_paragraph(
            "2024年2月，儿科质量管理指标如下："
        )
        doc.add_paragraph("门诊量：1850人次")
        doc.add_paragraph("出院人数：320人")
        doc.add_paragraph("院内感染发生率：2.1%")
        doc.add_paragraph("平均住院天数：6.2天")
        doc.add_paragraph("床位使用率：95.8%")
        doc.add_paragraph("危重患儿抢救成功率：94.5%")
        doc.add_paragraph("住院死亡率：0.3%")

    # 第三节 问题描述（植入时间矛盾和状态矛盾）
    doc.add_heading("三、发现问题与整改情况", level=2)

    if dept_key == "dept_a":
        # 时间矛盾：完成时间2024-01-10 早于 问题发现时间2024-01-15
        doc.add_paragraph("问题发现时间：2024年1月15日")
        doc.add_paragraph("问题描述：住院患者死亡率指标未达标，分析原因发现部分病历书写存在缺陷。")
        doc.add_paragraph("整改措施：")
        doc.add_paragraph("1. 组织科室人员学习病历书写规范")
        doc.add_paragraph("2. 建立病历质量自查机制")
        doc.add_paragraph("3. 每周进行病历点评")
        doc.add_paragraph("整改完成时间：2024年1月10日")  # 时间矛盾：早于发现问题
        doc.add_paragraph("持续改进措施状态：已完成")  # 状态矛盾：与台账"待完成"不符
        doc.add_paragraph("相关负责人员：科室主任、护士长")

    elif dept_key == "deb_b":
        doc.add_paragraph("问题描述：手术效率有待提升，平均住院天数较长。")
        doc.add_paragraph("整改措施：")
        doc.add_paragraph("1. 优化术前检查流程")
        doc.add_paragraph("2. 加强术后康复管理")
        doc.add_paragraph("3. 推进日间手术模式")
        doc.add_paragraph("整改措施状态：已落实")  # 状态矛盾：台账中完成日期为空
        doc.add_paragraph("负责人员：外科主任")

    elif dept_key == "dept_c":
        # 时间矛盾：完成时间超过计划期限
        doc.add_paragraph("计划整改完成时间：2024年2月28日")
        doc.add_paragraph("问题描述：院感防控措施需进一步强化。")
        doc.add_paragraph("整改措施：")
        doc.add_paragraph("1. 加强手卫生管理")
        doc.add_paragraph("2. 规范抗生素使用")
        doc.add_paragraph("3. 增加院感监测频次")
        doc.add_paragraph("整改进度状态：部分完成")  # 状态矛盾：台账中为"全部完成"

    # 保存文档
    doc.save(str(output_path))
    logger.info(f"生成 Word 文档: {output_path}")
    return {"success": True, "path": str(output_path)}


def generate_excel_doc(output_path: Path, dept_key: str) -> dict:
    """生成整改台账 Excel 文档"""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        logger.warning("openpyxl 未安装，跳过 Excel 文档生成")
        return {"error": "openpyxl not installed"}

    config = DEPT_CONFIGS[dept_key]
    wb = Workbook()

    # 设置标题样式
    header_font = Font(bold=True, size=12)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font_white = Font(bold=True, size=12, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # Sheet 1: 质量控制
    ws1 = wb.active
    ws1.title = "质量控制"
    headers1 = ["指标名称", "数值", "单位", "备注"]
    ws1.append(headers1)

    if dept_key == "dept_a":
        # 数值矛盾：6.0% = 12/200，但自查报告中写的是5.2%
        ws1.append(["住院死亡率", "6.0", "%", "死亡人数/住院人数"])
        ws1.append(["死亡人数", "12", "人", ""])
        ws1.append(["住院人数", "200", "人", ""])
        ws1.append(["床位使用率", "92.5", "%", ""])
        ws1.append(["平均住院天数", "7.5", "天", ""])
        ws1.append(["院内感染发生率", "0.8", "%", ""])

    elif dept_key == "dept_b":
        ws1.append(["平均住院天数", "8.2", "天", "优化后指标"])
        ws1.append(["床位使用率", "88.3", "%", ""])
        ws1.append(["手术成功率", "99.2", "%", ""])

    elif dept_key == "dept_c":
        ws1.append(["院内感染发生率", "1.8", "%", "整改后指标"])
        ws1.append(["平均住院天数", "6.2", "天", ""])
        ws1.append(["住院死亡率", "0.3", "%", ""])

    # Sheet 2: 整改措施
    ws2 = wb.create_sheet("整改措施")
    headers2 = ["序号", "问题描述", "整改措施", "完成日期", "状态", "负责人"]
    ws2.append(headers2)

    if dept_key == "dept_a":
        # 状态矛盾：状态"已完成"但完成日期为"待完成"
        ws2.append([1, "病历书写不规范", "组织学习病历书写规范", "待完成", "已完成", "科室主任"])
        ws2.append([2, "死亡率指标未达标", "建立病历质量自查机制", "2024-01-10", "整改中", "医务科"])

    elif dept_key == "dept_b":
        # 状态矛盾：已落实但完成日期为空
        ws2.append([1, "手术效率低", "优化术前检查流程", "", "已落实", "外科主任"])
        ws2.append([2, "住院天数长", "推进日间手术模式", "2024-02-20", "已落实", "护理部"])

    elif dept_key == "dept_c":
        # 时间矛盾：完成日期超过计划 + 状态矛盾
        ws2.append([1, "院感风险", "加强手卫生管理", "2024-03-15", "全部完成", "儿科主任"])
        ws2.append([2, "抗生素使用", "规范抗生素使用", "2024-03-10", "部分完成", "药剂科"])

    # Sheet 3: 手术管理（dept_b 专用）
    if dept_key == "dept_b":
        ws3 = wb.create_sheet("手术管理")
        headers3 = ["手术类型", "数量", "单位", "备注"]
        ws3.append(headers3)
        # 汇总矛盾：总数 450 台，与自查报告 420 台不符
        ws3.append(["一级手术", 85, "台", ""])
        ws3.append(["二级手术", 180, "台", ""])
        ws3.append(["三级手术", 120, "台", ""])
        ws3.append(["四级手术", 65, "台", ""])  # 这里故意写65，与85+180+120+65=450一致
        ws3.append(["合计", "=SUM(B2:B5)", "台", "系统自动计算"])

    # Sheet 3/4: 整改进度（dept_c 专用）
    if dept_key == "dept_c":
        ws3 = wb.create_sheet("整改进度")
        headers3 = ["序号", "整改项", "计划完成日期", "实际完成日期", "状态"]
        ws3.append(headers3)
        # 时间矛盾：实际完成 2024-03-15 超过计划 2024-02-28
        ws3.append([1, "手卫生管理", "2024-02-28", "2024-03-15", "全部完成"])
        ws3.append([2, "抗生素使用规范", "2024-02-28", "2024-03-10", "部分完成"])

    # 格式化
    for ws in [ws1, ws2]:
        if dept_key == "dept_b" and ws == ws2:
            continue
        if dept_key == "dept_c" and ws != ws2:
            continue
        for col_idx, col_cells in enumerate(ws.columns, 1):
            max_length = 0
            column = get_column_letter(col_idx)
            for cell in col_cells:
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except:
                    pass
            ws.column_dimensions[column].width = min(max_length + 2, 30)

    wb.save(str(output_path))
    logger.info(f"生成 Excel 文档: {output_path}")
    return {"success": True, "path": str(output_path)}


def generate_scan_image(output_path: Path, dept_key: str) -> dict:
    """生成纸质拍照件（模拟扫描图像）"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.warning("Pillow 未安装，跳过图像生成")
        return {"error": "Pillow not installed"}

    config = DEPT_CONFIGS[dept_key]

    # 创建 A4 尺寸图像 (2480 x 3508 at 300dpi)
    width, height = 800, 1100
    img = Image.new("RGB", (width, height), color="white")
    draw = ImageDraw.Draw(img)

    # 尝试使用系统字体，否则使用默认字体
    try:
        font_title = ImageFont.truetype("msyh.ttc", 24)  # 微软雅黑
        font_normal = ImageFont.truetype("msyh.ttc", 14)
        font_small = ImageFont.truetype("msyh.ttc", 12)
    except:
        font_title = ImageFont.load_default()
        font_normal = ImageFont.load_default()
        font_small = ImageFont.load_default()

    y = 30

    # 标题
    draw.text((width // 2 - 150, y), f"{config['name']}整改通知书", fill="black", font=font_title)
    y += 60

    # 分隔线
    draw.line([(50, y), (width - 50, y)], fill="gray", width=2)
    y += 30

    # 内容
    lines = [
        f"科室：{config['name']}",
        f"编号：{dept_key.upper()}-2024-001",
        "",
        "整改要求：",
    ]

    if dept_key == "dept_a":
        lines.extend([
            "1. 住院死亡率指标需从 5.2% 降至 4.0% 以下",
            "2. 死亡人数/住院人数计算需准确",
            "3. 病历书写规范合格率需达 100%",
        ])
    elif dept_key == "dept_b":
        lines.extend([
            "1. 月手术量需达 450 台以上",
            "2. 平均住院天数需控制在 8.0 天以内",
            "3. 手术室使用效率需提升 15%",
        ])
    elif dept_key == "dept_c":
        lines.extend([
            "1. 院内感染发生率需控制在 1.5% 以下",
            "2. 院感上报及时率需达 100%",
            "3. 手卫生依从率需达 95% 以上",
        ])

    lines.extend([
        "",
        f"发文日期：2024-01-05",
        "医务科（盖章）",
    ])

    for line in lines:
        draw.text((80, y), line, fill="black", font=font_normal)
        y += 30

    # 添加一些"扫描噪点"效果
    import random
    random.seed(hash(dept_key))
    for _ in range(200):
        x = random.randint(0, width)
        y_pos = random.randint(0, height)
        size = random.randint(1, 2)
        draw.rectangle([x, y_pos, x + size, y_pos + size], fill=(200, 200, 200))

    # 保存
    img.save(str(output_path), "JPEG", quality=85)
    logger.info(f"生成扫描图像: {output_path}")
    return {"success": True, "path": str(output_path)}


def generate_ground_truth(base_dir: Path) -> dict:
    """生成 ground_truth_contradictions.json"""
    ground_truth = {
        "description": "模拟数据集的真实矛盾标注",
        "generation_date": datetime.now().isoformat(),
        "departments": {},
    }

    for dept_key, config in DEPT_CONFIGS.items():
        dept_gt = {
            "dept_name": config["name"],
            "description": config["description"],
            "contradictions": [],
        }

        for idx, contr in enumerate(config["contradictions"], 1):
            dept_gt["contradictions"].append({
                "id": f"{dept_key}-contr-{idx}",
                "type": contr["type"],
                "severity": contr["severity"],
                "description": contr["description"],
                "entities": contr["entities"],
                "files_involved": [
                    f"{config['prefix']}自查报告.docx",
                    f"{config['prefix']}整改台账.xlsx",
                    f"{config['prefix']}扫描页.jpg",
                ],
            })

        ground_truth["departments"][dept_key] = dept_gt

    output_path = base_dir / "ground_truth_contradictions.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(ground_truth, f, ensure_ascii=False, indent=2)

    logger.info(f"生成 ground_truth 文件: {output_path}")
    return {"success": True, "path": str(output_path)}


def main():
    """主函数：生成所有样本数据"""
    logger.info("=" * 60)
    logger.info("开始生成模拟迎检材料数据集")
    logger.info("=" * 60)

    # 创建目录
    data_dir = SCRIPT_DIR
    create_sample_dirs(data_dir)

    # 为每个科室生成文档
    for dept_key, config in DEPT_CONFIGS.items():
        logger.info(f"\n处理科室: {config['name']} ({dept_key})")

        dept_dir = data_dir / dept_key

        # 生成 Word 文档
        word_path = dept_dir / f"{config['prefix']}自查报告.docx"
        result = generate_word_doc(word_path, dept_key)
        if "error" in result:
            logger.warning(f"Word 文档生成失败: {result['error']}")

        # 生成 Excel 文档
        excel_path = dept_dir / f"{config['prefix']}整改台账.xlsx"
        result = generate_excel_doc(excel_path, dept_key)
        if "error" in result:
            logger.warning(f"Excel 文档生成失败: {result['error']}")

        # 生成扫描图像
        img_path = dept_dir / f"{config['prefix']}扫描页.jpg"
        result = generate_scan_image(img_path, dept_key)
        if "error" in result:
            logger.warning(f"扫描图像生成失败: {result['error']}")

    # 生成 ground truth
    generate_ground_truth(data_dir)

    logger.info("\n" + "=" * 60)
    logger.info("数据集生成完成！")
    logger.info(f"数据目录: {data_dir}")
    logger.info("=" * 60)

    # 打印目录结构
    logger.info("\n生成的文件结构：")
    for item in sorted(data_dir.iterdir()):
        if item.is_dir():
            logger.info(f"  📁 {item.name}/")
            for subitem in sorted(item.iterdir()):
                logger.info(f"      📄 {subitem.name}")


if __name__ == "__main__":
    main()