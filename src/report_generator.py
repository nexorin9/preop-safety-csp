"""
术前安全约束求解预警系统 - 分析报告生成器
生成结构化分析报告（CLI 友好格式）
"""

import csv
import json
import sys
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import Optional, List, Dict, Any, TextIO

from src.models import AnalysisResult, ViolationDetail, RiskLevel, PatientData


# ANSI 颜色码
class Colors:
    """终端颜色码"""
    RESET = "\033[0m"
    RED = "\033[91m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    BOLD = "\033[1m"
    CYAN = "\033[96m"
    MAGENTA = "\033[95m"


class ReportGenerator:
    """
    术前安全分析报告生成器

    支持生成多种格式的报告：纯文本（CLI 友好）、CSV、JSON
    支持彩色输出，用于终端显示

    Attributes:
        use_color: 是否使用彩色输出（默认 True）
        output_dir: 报告输出目录
    """

    def __init__(self, use_color: bool = True, output_dir: Optional[Path] = None):
        """
        初始化报告生成器

        Args:
            use_color: 是否使用彩色输出（CLI 场景默认 True，文件输出默认 False）
            output_dir: 报告输出目录（默认使用 config 中的 OUTPUT_DIR）
        """
        self.use_color = use_color and sys.stdout.isatty()
        self.output_dir = output_dir

    def _color_text(self, text: str, color: str) -> str:
        """
        为文本添加颜色

        Args:
            text: 原始文本
            color: 颜色码

        Returns:
            带颜色的文本（如果 use_color 为 True）
        """
        if self.use_color:
            return f"{color}{text}{Colors.RESET}"
        return text

    def _get_risk_color(self, risk_level: RiskLevel) -> str:
        """
        根据风险等级获取对应颜色

        Args:
            risk_level: 风险等级

        Returns:
            颜色码
        """
        color_map = {
            RiskLevel.GREEN: Colors.GREEN,
            RiskLevel.YELLOW: Colors.YELLOW,
            RiskLevel.RED: Colors.RED,
        }
        return color_map.get(risk_level, Colors.RESET)

    def _get_risk_text(self, risk_level: RiskLevel) -> str:
        """
        获取风险等级的中文描述

        Args:
            risk_level: 风险等级

        Returns:
            风险等级描述
        """
        text_map = {
            RiskLevel.GREEN: "安全",
            RiskLevel.YELLOW: "存在禁忌风险",
            RiskLevel.RED: "存在严重禁忌",
        }
        return text_map.get(risk_level, "未知")

    def _get_risk_indicator(self, risk_level: RiskLevel) -> str:
        """
        获取风险等级的图标指示

        Args:
            risk_level: 风险等级

        Returns:
            风险等级图标
        """
        indicator_map = {
            RiskLevel.GREEN: "[✓]",
            RiskLevel.YELLOW: "[!]",
            RiskLevel.RED: "[✗]",
        }
        return indicator_map.get(risk_level, "[?]")

    def format_violation(self, violation: ViolationDetail, index: int = 1) -> str:
        """
        格式化单条冲突为可读字符串

        Args:
            violation: 冲突详情
            index: 冲突编号

        Returns:
            格式化的冲突描述字符串
        """
        # 严重程度颜色
        sev_color = Colors.RED if violation.severity == "critical" else Colors.YELLOW
        sev_text = "严重" if violation.severity == "critical" else "警告"

        # 格式化阈值
        threshold = violation.threshold or "N/A"

        # 当前值
        current_val = f"{violation.current_value:.2f}" if isinstance(violation.current_value, (int, float)) else str(violation.current_value)

        lines = [
            f"  {index}. {violation.rule_name} ({violation.rule_id})",
            f"     指标: {violation.indicator}",
            f"     当前值: {current_val} | 阈值: {threshold}",
            f"     严重程度: {self._color_text(sev_text, sev_color)}",
        ]

        if violation.description:
            lines.append(f"     描述: {violation.description}")

        if violation.suggested_action:
            lines.append(f"     建议: {violation.suggested_action}")

        return "\n".join(lines)

    def generate_text_report(
        self,
        result: AnalysisResult,
        patient: Optional[PatientData] = None,
        file_path: Optional[Path] = None,
    ) -> str:
        """
        生成纯文本格式的人类可读报告

        Args:
            result: 分析结果
            patient: 患者数据（可选，用于显示患者信息）
            file_path: 输出文件路径（可选）

        Returns:
            格式化的文本报告
        """
        lines = []
        divider = "=" * 60

        # 标题
        lines.append(divider)
        lines.append("术前安全约束求解预警报告")
        lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(divider)

        # 患者信息
        if patient:
            lines.append("")
            lines.append("【患者信息】")
            lines.append(f"  患者ID: {patient.patient_id}")
            if patient.name:
                lines.append(f"  姓名: {patient.name}")
            if patient.gender:
                lines.append(f"  性别: {patient.gender}")
            if patient.age:
                lines.append(f"  年龄: {patient.age}")
            if patient.surgery_type:
                lines.append(f"  拟施手术: {patient.surgery_type}")

        # 风险等级
        lines.append("")
        lines.append("【风险评估】")
        risk_color = self._get_risk_color(result.risk_level)
        risk_text = self._get_risk_text(result.risk_level)
        risk_indicator = self._get_risk_indicator(result.risk_level)

        risk_display = f"{risk_indicator} {risk_text}"
        lines.append(f"  风险等级: {self._color_text(risk_display, risk_color)}")

        # 冲突统计
        if result.has_violations():
            critical_count = result.get_critical_count()
            warning_count = result.get_warning_count()

            lines.append("")
            lines.append("【冲突统计】")
            if critical_count > 0:
                lines.append(f"  严重冲突 (critical): {self._color_text(str(critical_count), Colors.RED)}")
            if warning_count > 0:
                lines.append(f"  警告冲突 (warning): {self._color_text(str(warning_count), Colors.YELLOW)}")
            lines.append(f"  冲突总数: {len(result.violations)}")
        else:
            lines.append("")
            lines.append("【冲突统计】")
            lines.append(f"  {self._color_text('未发现禁忌冲突', Colors.GREEN)}")

        # 冲突详情
        if result.has_violations():
            lines.append("")
            lines.append("【冲突详情】")
            for i, violation in enumerate(result.violations, 1):
                lines.append(self.format_violation(violation, i))
                lines.append("")  # 空行分隔

        # 求解器统计
        if result.solver_stats:
            lines.append("")
            lines.append("【求解器统计】")
            if isinstance(result.solver_stats, dict):
                stats = result.solver_stats
                if "solve_time_seconds" in stats:
                    lines.append(f"  求解耗时: {stats['solve_time_seconds']:.3f} 秒")
                if "status" in stats:
                    lines.append(f"  求解状态: {stats['status']}")
                if "num_rules" in stats:
                    lines.append(f"  规则数量: {stats['num_rules']}")
                if "num_violations" in stats:
                    lines.append(f"  违反规则: {stats['num_violations']}")
                if "total_weight" in stats:
                    lines.append(f"  总惩罚权重: {stats['total_weight']}")
            else:
                # SolverStats object
                stats = result.solver_stats
                if hasattr(stats, 'solve_time_seconds'):
                    lines.append(f"  求解耗时: {stats.solve_time_seconds:.3f} 秒")
                if hasattr(stats, 'status'):
                    lines.append(f"  求解状态: {stats.status}")

        # 底部
        lines.append("")
        lines.append(divider)
        lines.append("报告生成完毕")

        report_text = "\n".join(lines)

        # 如果指定了文件路径，写入文件
        if file_path:
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(report_text)

        return report_text

    def generate_csv_report(
        self,
        result: AnalysisResult,
        patient: Optional[PatientData] = None,
        file_path: Optional[Path] = None,
    ) -> str:
        """
        生成 CSV 格式的冲突明细表

        Args:
            result: 分析结果
            patient: 患者数据（可选）
            file_path: 输出文件路径（可选）

        Returns:
            CSV 格式字符串
        """
        output = StringIO()
        writer = csv.writer(output)

        # 写入表头
        header = [
            "患者ID",
            "规则ID",
            "规则名称",
            "指标",
            "当前值",
            "阈值",
            "严重程度",
            "冲突描述",
            "建议措施",
            "风险等级",
        ]
        writer.writerow(header)

        # 获取患者ID
        patient_id = patient.patient_id if patient else result.patient_id

        # 写入数据行
        for violation in result.violations:
            row = [
                patient_id,
                violation.rule_id,
                violation.rule_name,
                violation.indicator,
                violation.current_value,
                violation.threshold,
                violation.severity,
                violation.description,
                violation.suggested_action,
                result.risk_level.value,
            ]
            writer.writerow(row)

        # 如果没有冲突，写入一行空数据
        if not result.violations:
            writer.writerow([
                patient_id,
                "", "", "", "", "", "", "", "",
                result.risk_level.value,
            ])

        csv_content = output.getvalue()

        # 如果指定了文件路径，写入文件
        if file_path:
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8", newline="") as f:
                f.write(csv_content)

        return csv_content

    def generate_json_report(
        self,
        result: AnalysisResult,
        patient: Optional[PatientData] = None,
        file_path: Optional[Path] = None,
    ) -> str:
        """
        生成 JSON 格式的完整报告

        Args:
            result: 分析结果
            patient: 患者数据（可选）
            file_path: 输出文件路径（可选）

        Returns:
            JSON 格式字符串
        """
        # 构建报告数据结构
        report_data = {
            "report_type": "preop_safety_analysis",
            "generated_at": datetime.now().isoformat(),
            "patient": patient.to_dict() if patient else {"patient_id": result.patient_id},
            "risk_level": result.risk_level.value,
            "risk_text": self._get_risk_text(result.risk_level),
            "summary": {
                "total_violations": len(result.violations),
                "critical_count": result.get_critical_count(),
                "warning_count": result.get_warning_count(),
                "has_violations": result.has_violations(),
            },
            "violations": [v.to_dict() for v in result.violations],
            "solver_stats": result.solver_stats if isinstance(result.solver_stats, dict) else {},
        }

        json_content = json.dumps(report_data, ensure_ascii=False, indent=2)

        # 如果指定了文件路径，写入文件
        if file_path:
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(json_content)

        return json_content

    def generate_summary(
        self,
        results: List[AnalysisResult],
        file_path: Optional[Path] = None,
    ) -> str:
        """
        生成批量分析的汇总报告

        Args:
            results: 分析结果列表
            file_path: 输出文件路径（可选）

        Returns:
            汇总报告文本
        """
        lines = []
        divider = "=" * 60

        lines.append(divider)
        lines.append("术前安全约束批量分析汇总报告")
        lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"分析总数: {len(results)}")
        lines.append(divider)

        # 风险等级统计
        green_count = sum(1 for r in results if r.risk_level == RiskLevel.GREEN)
        yellow_count = sum(1 for r in results if r.risk_level == RiskLevel.YELLOW)
        red_count = sum(1 for r in results if r.risk_level == RiskLevel.RED)

        lines.append("")
        lines.append("【风险等级分布】")
        lines.append(f"  {self._color_text(f'安全 (GREEN): {green_count}', Colors.GREEN)}")
        lines.append(f"  {self._color_text(f'警告 (YELLOW): {yellow_count}', Colors.YELLOW)}")
        lines.append(f"  {self._color_text(f'危险 (RED): {red_count}', Colors.RED)}")

        # 计算百分比
        if results:
            green_pct = green_count / len(results) * 100
            yellow_pct = yellow_count / len(results) * 100
            red_pct = red_count / len(results) * 100

            lines.append("")
            lines.append("【风险比例】")
            lines.append(f"  安全: {green_pct:.1f}%")
            lines.append(f"  警告: {yellow_pct:.1f}%")
            lines.append(f"  危险: {red_pct:.1f}%")

        # 高频禁忌项
        if results:
            rule_counter: Dict[str, int] = {}
            for result in results:
                for violation in result.violations:
                    rule_id = violation.rule_id
                    rule_counter[rule_id] = rule_counter.get(rule_id, 0) + 1

            if rule_counter:
                lines.append("")
                lines.append("【高频禁忌项 (TOP 10)】")
                sorted_rules = sorted(rule_counter.items(), key=lambda x: x[1], reverse=True)[:10]
                for i, (rule_id, count) in enumerate(sorted_rules, 1):
                    lines.append(f"  {i}. {rule_id}: {count} 次")

        # 汇总文本
        summary_text = "\n".join(lines)

        # 如果指定了文件路径，写入文件
        if file_path:
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(summary_text)

        return summary_text

    def generate_batch_json_lines(
        self,
        results: List[AnalysisResult],
        patients: List[PatientData],
        file_path: Optional[Path] = None,
    ) -> str:
        """
        生成 JSON Lines 格式的批量结果

        Args:
            results: 分析结果列表
            patients: 患者数据列表
            file_path: 输出文件路径（可选）

        Returns:
            JSON Lines 格式字符串
        """
        lines = []

        for result, patient in zip(results, patients):
            record = {
                "patient_id": patient.patient_id,
                "patient_name": patient.name,
                "gender": patient.gender,
                "age": patient.age,
                "surgery_type": patient.surgery_type,
                "risk_level": result.risk_level.value,
                "risk_text": self._get_risk_text(result.risk_level),
                "total_violations": len(result.violations),
                "critical_count": result.get_critical_count(),
                "warning_count": result.get_warning_count(),
                "violations": [v.to_dict() for v in result.violations],
                "solver_stats": result.solver_stats if isinstance(result.solver_stats, dict) else {},
            }
            lines.append(json.dumps(record, ensure_ascii=False))

        jsonl_content = "\n".join(lines)

        # 如果指定了文件路径，写入文件
        if file_path:
            file_path = Path(file_path)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(jsonl_content)

        return jsonl_content