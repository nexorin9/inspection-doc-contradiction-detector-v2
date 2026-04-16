#!/usr/bin/env python3
"""
矛盾检测评估脚本
计算 Precision/Recall/F1，生成评估报告
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any
from dataclasses import dataclass, field
from collections import defaultdict


@dataclass
class ContradictionMatch:
    """匹配结果"""
    ground_truth_id: str
    detected_id: str
    match_type: str  # 'exact', 'partial', 'missed', 'false_positive'
    score: float = 0.0
    details: str = ""


@dataclass
class EvaluationMetrics:
    """评估指标"""
    total_ground_truth: int = 0
    total_detected: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    matches: List[ContradictionMatch] = field(default_factory=list)
    type_metrics: Dict[str, Dict[str, float]] = field(default_factory=dict)
    severity_metrics: Dict[int, Dict[str, float]] = field(default_factory=dict)


def load_json(filepath: str) -> Dict:
    """加载 JSON 文件"""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def extract_ground_truth(gt_data: Dict) -> List[Dict]:
    """提取真实矛盾列表"""
    contradictions = []
    departments = gt_data.get('departments', {})

    for dept_id, dept_info in departments.items():
        dept_name = dept_info.get('dept_name', dept_id)
        for contr in dept_info.get('contradictions', []):
            contr_copy = contr.copy()
            contr_copy['department_id'] = dept_id
            contr_copy['department_name'] = dept_name
            contradictions.append(contr_copy)

    return contradictions


def extract_detected_contradictions(report_data: Dict) -> List[Dict]:
    """从报告提取检测到的矛盾"""
    contradictions = []

    # 从 contradictions.items 提取
    items = report_data.get('contradictions', {}).get('items', [])
    for item in items:
        contr = item.get('contradiction', {})
        if contr:
            contr_copy = contr.copy()
            contr_copy['priority_score'] = item.get('priority_score', 0)
            contr_copy['rank'] = item.get('rank', 0)
            contradictions.append(contr_copy)

    return contradictions


def compute_text_similarity(text1: str, text2: str) -> float:
    """计算文本相似度（简单字符重叠率）"""
    if not text1 or not text2:
        return 0.0

    set1 = set(text1.lower())
    set2 = set(text2.lower())

    intersection = len(set1 & set2)
    union = len(set1 | set2)

    return intersection / union if union > 0 else 0.0


def match_contradictions(
    gt_list: List[Dict],
    detected_list: List[Dict]
) -> Tuple[List[ContradictionMatch], Dict, Dict]:
    """
    匹配真实矛盾与检测到的矛盾
    返回: (匹配结果, 按类型统计, 按严重程度统计)
    """
    matches = []
    type_metrics = defaultdict(lambda: {'tp': 0, 'fp': 0, 'fn': 0})
    severity_metrics = defaultdict(lambda: {'tp': 0, 'fp': 0, 'fn': 0})

    # 建立真实矛盾的集合
    matched_gt = set()
    matched_detected = set()

    # 首先进行精确匹配（基于类型和描述相似度）
    for gt in gt_list:
        gt_type = gt.get('type', '')
        gt_severity = gt.get('severity', 0)
        gt_desc = gt.get('description', '').lower()
        gt_id = gt.get('id', '')

        best_match = None
        best_score = 0.0

        for idx, det in enumerate(detected_list):
            if idx in matched_detected:
                continue

            det_type = det.get('type', '')
            det_severity = det.get('severity', 0)
            det_desc = det.get('description', '').lower()

            # 计算匹配分数
            score = 0.0

            # 类型匹配
            if gt_type == det_type:
                score += 0.4

            # 严重程度匹配
            if abs(gt_severity - det_severity) <= 1:
                score += 0.3 * (1 - abs(gt_severity - det_severity) / 5)

            # 描述相似度
            desc_sim = compute_text_similarity(gt_desc, det_desc)
            score += 0.3 * desc_sim

            if score > best_score:
                best_score = score
                best_match = (idx, det)

        if best_match and best_score >= 0.5:
            idx, det = best_match
            matched_gt.add(gt_id)
            matched_detected.add(idx)

            if best_score >= 0.8:
                match_type = 'exact'
            else:
                match_type = 'partial'

            matches.append(ContradictionMatch(
                ground_truth_id=gt_id,
                detected_id=det.get('entity_ids', ['unknown'])[0] if det.get('entity_ids') else 'unknown',
                match_type=match_type,
                score=best_score,
                details=f"类型:{gt_type}→{det.get('type','')}, 严重度:{gt_severity}→{det.get('severity','')}, 相似度:{best_score:.2f}"
            ))

    # 标记未匹配的真实矛盾（False Negative）
    for gt in gt_list:
        gt_id = gt.get('id', '')
        if gt_id not in matched_gt:
            matches.append(ContradictionMatch(
                ground_truth_id=gt_id,
                detected_id='',
                match_type='missed',
                score=0.0,
                details=f"未检测到: {gt.get('description', '')}"
            ))

    # 标记误报（False Positive）
    for idx, det in enumerate(detected_list):
        if idx not in matched_detected:
            matches.append(ContradictionMatch(
                ground_truth_id='',
                detected_id=det.get('entity_ids', ['unknown'])[0] if det.get('entity_ids') else 'unknown',
                match_type='false_positive',
                score=0.0,
                details=f"误报: {det.get('description', '')}"
            ))

    # 计算按类型统计
    for gt in gt_list:
        gt_type = gt.get('type', '')
        gt_id = gt.get('id', '')
        if gt_id in matched_gt:
            type_metrics[gt_type]['tp'] += 1
        else:
            type_metrics[gt_type]['fn'] += 1

    for idx, det in enumerate(detected_list):
        det_type = det.get('type', '')
        if idx in matched_detected:
            type_metrics[det_type]['tp'] += 1
        else:
            type_metrics[det_type]['fp'] += 1

    # 计算按严重程度统计
    for gt in gt_list:
        gt_severity = gt.get('severity', 0)
        gt_id = gt.get('id', '')
        if gt_id in matched_gt:
            severity_metrics[gt_severity]['tp'] += 1
        else:
            severity_metrics[gt_severity]['fn'] += 1

    for idx, det in enumerate(detected_list):
        det_severity = det.get('severity', 0)
        if idx in matched_detected:
            severity_metrics[det_severity]['tp'] += 1
        else:
            severity_metrics[det_severity]['fp'] += 1

    return matches, dict(type_metrics), dict(severity_metrics)


def calculate_metrics(matches: List[ContradictionMatch]) -> EvaluationMetrics:
    """计算评估指标"""
    metrics = EvaluationMetrics()

    # 统计
    tp = sum(1 for m in matches if m.match_type in ('exact', 'partial'))
    fp = sum(1 for m in matches if m.match_type == 'false_positive')
    fn = sum(1 for m in matches if m.match_type == 'missed')

    metrics.true_positives = tp
    metrics.false_positives = fp
    metrics.false_negatives = fn
    metrics.matches = matches

    # 计算精确率和召回率
    metrics.precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    metrics.recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    metrics.f1 = 2 * metrics.precision * metrics.recall / (metrics.precision + metrics.recall) if (metrics.precision + metrics.recall) > 0 else 0.0

    return metrics


def generate_evaluation_report(
    metrics: EvaluationMetrics,
    gt_list: List[Dict],
    detected_list: List[Dict],
    type_metrics: Dict,
    severity_metrics: Dict
) -> str:
    """生成评估报告"""
    report_lines = []
    report_lines.append("# 矛盾检测评估报告")
    report_lines.append("")
    report_lines.append("## 总体指标")
    report_lines.append("")
    report_lines.append(f"| 指标 | 数值 |")
    report_lines.append(f"|------|------|")
    report_lines.append(f"| 真实矛盾总数 | {len(gt_list)} |")
    report_lines.append(f"| 检测到矛盾总数 | {len(detected_list)} |")
    report_lines.append(f"| 真正例 (TP) | {metrics.true_positives} |")
    report_lines.append(f"| 误报 (FP) | {metrics.false_positives} |")
    report_lines.append(f"| 漏报 (FN) | {metrics.false_negatives} |")
    report_lines.append(f"| **Precision** | **{metrics.precision:.4f}** |")
    report_lines.append(f"| **Recall** | **{metrics.recall:.4f}** |")
    report_lines.append(f"| **F1 Score** | **{metrics.f1:.4f}** |")
    report_lines.append("")

    # 按类型分析
    report_lines.append("## 按矛盾类型分析")
    report_lines.append("")
    report_lines.append("| 类型 | Precision | Recall | F1 |")
    report_lines.append("|------|-----------|--------|----|")
    for ctype, stats in sorted(type_metrics.items()):
        tp = stats.get('tp', 0)
        fp = stats.get('fp', 0)
        fn = stats.get('fn', 0)
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        report_lines.append(f"| {ctype} | {p:.4f} | {r:.4f} | {f:.4f} |")
    report_lines.append("")

    # 按严重程度分析
    report_lines.append("## 按严重程度分析")
    report_lines.append("")
    report_lines.append("| 严重程度 | Precision | Recall | F1 |")
    report_lines.append("|----------|-----------|--------|----|")
    for sev in sorted(severity_metrics.keys()):
        stats = severity_metrics[sev]
        tp = stats.get('tp', 0)
        fp = stats.get('fp', 0)
        fn = stats.get('fn', 0)
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        report_lines.append(f"| {sev}级 | {p:.4f} | {r:.4f} | {f:.4f} |")
    report_lines.append("")

    # 详细匹配结果
    report_lines.append("## 详细匹配结果")
    report_lines.append("")

    # 正确检测
    correct = [m for m in metrics.matches if m.match_type in ('exact', 'partial')]
    if correct:
        report_lines.append("### 正确检测")
        for m in correct:
            report_lines.append(f"- **{m.ground_truth_id}** → {m.match_type} (匹配分数:{m.score:.2f})")
            report_lines.append(f"  {m.details}")
        report_lines.append("")

    # 漏报
    missed = [m for m in metrics.matches if m.match_type == 'missed']
    if missed:
        report_lines.append("### 漏报 (False Negatives)")
        for m in missed:
            report_lines.append(f"- **{m.ground_truth_id}**")
            report_lines.append(f"  {m.details}")
        report_lines.append("")

    # 误报
    false_pos = [m for m in metrics.matches if m.match_type == 'false_positive']
    if false_pos:
        report_lines.append("### 误报 (False Positives)")
        for m in false_pos:
            report_lines.append(f"- {m.detected_id}")
            report_lines.append(f"  {m.details}")
        report_lines.append("")

    # 分析与建议
    report_lines.append("## 分析与改进建议")
    report_lines.append("")
    if metrics.recall < 0.5:
        report_lines.append("- **召回率偏低**：系统存在较多漏报，建议检查规则引擎的检测范围和阈值设置")
    if metrics.precision < 0.5:
        report_lines.append("- **精确率偏低**：系统存在较多误报，建议提高矛盾判定门槛，减少虚假警报")

    # 按类型分析漏报原因
    numerical_fn = sum(1 for m in missed if any(g.get('type') == 'numerical' for g in gt_list if g.get('id') == m.ground_truth_id))
    time_fn = sum(1 for m in missed if any(g.get('type') == 'time' for g in gt_list if g.get('id') == m.ground_truth_id))
    status_fn = sum(1 for m in missed if any(g.get('type') == 'status' for g in gt_list if g.get('id') == m.ground_truth_id))

    if numerical_fn > 0:
        report_lines.append(f"- **数值矛盾漏报 {numerical_fn} 条**：建议检查数值提取和比对规则")
    if time_fn > 0:
        report_lines.append(f"- **时间矛盾漏报 {time_fn} 条**：建议检查时间表达式提取和逻辑校验规则")
    if status_fn > 0:
        report_lines.append(f"- **状态矛盾漏报 {status_fn} 条**：建议检查状态字段的跨文档比对逻辑")

    report_lines.append("")
    report_lines.append("---")
    report_lines.append("*本报告由 compute_metrics.py 自动生成*")

    return "\n".join(report_lines)


def main():
    """主函数"""
    # 获取脚本所在目录
    script_dir = Path(__file__).parent

    # 设置路径
    gt_path = script_dir / "ground_truth_contradictions.json"
    report_path = script_dir / "contradiction_report.json"
    output_dir = script_dir / "evaluation"
    output_dir.mkdir(exist_ok=True)

    print("=" * 60)
    print("矛盾检测评估脚本")
    print("=" * 60)
    print()

    # 加载数据
    print(f"加载真实标注: {gt_path}")
    gt_data = load_json(str(gt_path))

    print(f"加载检测报告: {report_path}")
    report_data = load_json(str(report_path))

    # 提取矛盾列表
    gt_list = extract_ground_truth(gt_data)
    detected_list = extract_detected_contradictions(report_data)

    print(f"真实矛盾数量: {len(gt_list)}")
    print(f"检测到矛盾数量: {len(detected_list)}")
    print()

    # 匹配与评估
    print("执行匹配与评估...")
    matches, type_metrics, severity_metrics = match_contradictions(gt_list, detected_list)

    # 计算指标
    metrics = calculate_metrics(matches)
    metrics.total_ground_truth = len(gt_list)
    metrics.total_detected = len(detected_list)

    # 输出结果
    print()
    print("=" * 60)
    print("评估结果")
    print("=" * 60)
    print(f"Precision: {metrics.precision:.4f}")
    print(f"Recall:    {metrics.recall:.4f}")
    print(f"F1 Score:  {metrics.f1:.4f}")
    print()

    # 生成报告
    report = generate_evaluation_report(
        metrics, gt_list, detected_list,
        type_metrics, severity_metrics
    )

    # 保存报告
    report_path_out = output_dir / "evaluation_report.md"
    with open(report_path_out, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"评估报告已保存: {report_path_out}")

    # 保存 JSON 格式的评估数据
    eval_data = {
        'summary': {
            'total_ground_truth': metrics.total_ground_truth,
            'total_detected': metrics.total_detected,
            'true_positives': metrics.true_positives,
            'false_positives': metrics.false_positives,
            'false_negatives': metrics.false_negatives,
            'precision': round(metrics.precision, 4),
            'recall': round(metrics.recall, 4),
            'f1': round(metrics.f1, 4)
        },
        'by_type': {
            ctype: {
                'precision': round(stats.get('tp', 0) / (stats.get('tp', 0) + stats.get('fp', 0)), 4) if (stats.get('tp', 0) + stats.get('fp', 0)) > 0 else 0,
                'recall': round(stats.get('tp', 0) / (stats.get('tp', 0) + stats.get('fn', 0)), 4) if (stats.get('tp', 0) + stats.get('fn', 0)) > 0 else 0,
            }
            for ctype, stats in type_metrics.items()
        },
        'matches': [
            {
                'ground_truth_id': m.ground_truth_id,
                'detected_id': m.detected_id,
                'match_type': m.match_type,
                'score': round(m.score, 4),
                'details': m.details
            }
            for m in metrics.matches
        ]
    }

    eval_json_path = output_dir / "evaluation_data.json"
    with open(eval_json_path, 'w', encoding='utf-8') as f:
        json.dump(eval_data, f, ensure_ascii=False, indent=2)
    print(f"评估数据已保存: {eval_json_path}")

    print()
    print("评估完成!")

    return metrics


if __name__ == "__main__":
    main()