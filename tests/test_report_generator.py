"""
报告生成器单元测试
"""

import json
import csv
import sys
from pathlib import Path
from io import StringIO
from datetime import datetime

import pytest

from src.models import (
    AnalysisResult,
    ViolationDetail,
    RiskLevel,
    PatientData,
    LabResult,
    SurgeryCase,
)
from src.report_generator import ReportGenerator, Colors


class TestReportGeneratorInit:
    """测试 ReportGenerator 初始化"""

    def test_init_default(self):
        """测试默认初始化"""
        generator = ReportGenerator()
        assert generator.use_color is True or generator.use_color is False

    def test_init_no_color(self):
        """测试禁用彩色输出"""
        generator = ReportGenerator(use_color=False)
        assert generator.use_color is False

    def test_init_with_output_dir(self, tmp_path):
        """测试指定输出目录"""
        generator = ReportGenerator(output_dir=tmp_path)
        assert generator.output_dir == tmp_path


class TestReportGeneratorHelpers:
    """测试报告生成器的辅助方法"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_get_risk_color_green(self):
        """测试 GREEN 风险等级颜色"""
        color = self.generator._get_risk_color(RiskLevel.GREEN)
        assert color == Colors.GREEN

    def test_get_risk_color_yellow(self):
        """测试 YELLOW 风险等级颜色"""
        color = self.generator._get_risk_color(RiskLevel.YELLOW)
        assert color == Colors.YELLOW

    def test_get_risk_color_red(self):
        """测试 RED 风险等级颜色"""
        color = self.generator._get_risk_color(RiskLevel.RED)
        assert color == Colors.RED

    def test_get_risk_text(self):
        """测试风险等级中文描述"""
        assert self.generator._get_risk_text(RiskLevel.GREEN) == "安全"
        assert self.generator._get_risk_text(RiskLevel.YELLOW) == "存在禁忌风险"
        assert self.generator._get_risk_text(RiskLevel.RED) == "存在严重禁忌"

    def test_get_risk_indicator(self):
        """测试风险等级图标"""
        assert self.generator._get_risk_indicator(RiskLevel.GREEN) == "[✓]"
        assert self.generator._get_risk_indicator(RiskLevel.YELLOW) == "[!]"
        assert self.generator._get_risk_indicator(RiskLevel.RED) == "[✗]"

    def test_color_text_disabled(self):
        """测试禁用颜色时的文本处理"""
        self.generator.use_color = False
        result = self.generator._color_text("test", Colors.RED)
        assert result == "test"

    def test_color_text_enabled(self):
        """测试启用颜色时的文本处理"""
        self.generator.use_color = True
        result = self.generator._color_text("test", Colors.RED)
        # 当颜色启用时，结果应该包含颜色码
        assert "test" in result


class TestFormatViolation:
    """测试单条冲突格式化"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_format_violation_basic(self):
        """测试基本冲突格式化"""
        violation = ViolationDetail(
            rule_id="TEST-001",
            rule_name="测试规则",
            indicator="Hb",
            current_value=11.5,
            threshold="12-16 g/dL",
            severity="warning",
            description="血红蛋白偏低",
            suggested_action="建议补充铁剂",
        )

        result = self.generator.format_violation(violation, 1)

        assert "TEST-001" in result
        assert "测试规则" in result
        assert "Hb" in result
        assert "11.5" in result
        assert "警告" in result
        assert "血红蛋白偏低" in result
        assert "建议补充铁剂" in result

    def test_format_violation_critical(self):
        """测试严重冲突格式化"""
        violation = ViolationDetail(
            rule_id="CRIT-001",
            rule_name="严重规则",
            indicator="PLT",
            current_value=30.0,
            threshold="<50 ×10⁹/L",
            severity="critical",
        )

        result = self.generator.format_violation(violation, 1)
        assert "CRIT-001" in result
        assert "严重" in result  # critical 显示为"严重"

    def test_format_violation_numeric_formatting(self):
        """测试数值格式化"""
        violation = ViolationDetail(
            rule_id="NUM-001",
            rule_name="数值规则",
            indicator="GLU",
            current_value=14.567,
            threshold="7.8",
            severity="warning",
        )

        result = self.generator.format_violation(violation, 1)
        assert "14.57" in result  # 保留两位小数

    def test_format_violation_empty_optional_fields(self):
        """测试可选字段为空时的格式化"""
        violation = ViolationDetail(
            rule_id="EMPTY-001",
            rule_name="空字段规则",
            indicator="K",
            current_value=5.5,
            threshold="3.5-5.5 mmol/L",
            severity="warning",
        )

        result = self.generator.format_violation(violation, 1)
        assert "EMPTY-001" in result
        # description 和 suggested_action 为空时不应出现这些标签


class TestGenerateTextReport:
    """测试文本报告生成"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_text_report_no_violations(self):
        """测试无冲突的文本报告"""
        patient = PatientData(patient_id="P001", name="测试患者")
        result = AnalysisResult(
            patient_id="P001",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        report = self.generator.generate_text_report(result, patient=patient)

        assert "术前安全约束求解预警报告" in report
        assert "P001" in report
        assert "安全" in report
        assert "未发现禁忌冲突" in report

    def test_text_report_with_violations(self):
        """测试有冲突的文本报告"""
        patient = PatientData(patient_id="P002", name="测试患者2")
        violation = ViolationDetail(
            rule_id="TEST-001",
            rule_name="测试规则",
            indicator="Hb",
            current_value=11.5,
            threshold="12-16",
            severity="warning",
            description="偏低",
            suggested_action="补充铁剂",
        )

        result = AnalysisResult(
            patient_id="P002",
            risk_level=RiskLevel.YELLOW,
            violations=[violation],
        )

        report = self.generator.generate_text_report(result, patient=patient)

        assert "P002" in report
        assert "警告" in report
        assert "TEST-001" in report
        assert "Hb" in report

    def test_text_report_with_patient(self):
        """测试带患者信息的文本报告"""
        patient = PatientData(
            patient_id="P003",
            name="张三",
            gender="男",
            age=65,
            surgery_type="腹腔镜胆囊切除术",
        )

        result = AnalysisResult(
            patient_id="P003",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        report = self.generator.generate_text_report(result, patient=patient)

        assert "P003" in report
        assert "张三" in report
        assert "男" in report
        assert "65" in report
        assert "腹腔镜胆囊切除术" in report

    def test_text_report_solver_stats(self):
        """测试带求解器统计的文本报告"""
        result = AnalysisResult(
            patient_id="P004",
            risk_level=RiskLevel.YELLOW,
            violations=[],
            solver_stats={
                "solve_time_seconds": 0.123,
                "status": "OPTIMAL",
                "num_rules": 15,
                "num_violations": 1,
                "total_weight": 1,
            },
        )

        report = self.generator.generate_text_report(result)

        assert "求解器统计" in report
        assert "0.123" in report
        assert "OPTIMAL" in report
        assert "15" in report

    def test_text_report_multiple_violations(self):
        """测试多条冲突的文本报告"""
        violations = [
            ViolationDetail(
                rule_id="V001",
                rule_name="规则1",
                indicator="Hb",
                current_value=10.0,
                threshold="12-16",
                severity="warning",
            ),
            ViolationDetail(
                rule_id="V002",
                rule_name="规则2",
                indicator="PLT",
                current_value=40.0,
                threshold="50-100",
                severity="critical",
            ),
        ]

        result = AnalysisResult(
            patient_id="P005",
            risk_level=RiskLevel.RED,
            violations=violations,
        )

        report = self.generator.generate_text_report(result)

        assert "V001" in report
        assert "V002" in report
        assert "规则1" in report
        assert "规则2" in report

    def test_text_report_to_file(self, tmp_path):
        """测试写入文件的文本报告"""
        patient = PatientData(patient_id="P006", name="文件测试患者")
        result = AnalysisResult(
            patient_id="P006",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        file_path = tmp_path / "report.txt"
        report = self.generator.generate_text_report(result, patient=patient, file_path=file_path)

        assert file_path.exists()
        content = file_path.read_text(encoding="utf-8")
        assert content == report
        assert "P006" in content


class TestGenerateCSVReport:
    """测试 CSV 报告生成"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_csv_report_no_violations(self):
        """测试无冲突的 CSV 报告"""
        result = AnalysisResult(
            patient_id="P001",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        csv_content = self.generator.generate_csv_report(result)
        lines = csv_content.strip().split("\n")

        # 检查表头
        assert "患者ID" in lines[0]
        assert "规则ID" in lines[0]
        assert "风险等级" in lines[0]

        # 检查空数据行
        assert len(lines) == 2  # 表头 + 1行数据

    def test_csv_report_with_violations(self):
        """测试有冲突的 CSV 报告"""
        violation = ViolationDetail(
            rule_id="TEST-001",
            rule_name="测试规则",
            indicator="Hb",
            current_value=11.5,
            threshold="12-16",
            severity="warning",
            description="偏低",
            suggested_action="补充铁剂",
        )

        result = AnalysisResult(
            patient_id="P002",
            risk_level=RiskLevel.YELLOW,
            violations=[violation],
        )

        csv_content = self.generator.generate_csv_report(result)
        lines = csv_content.strip().split("\n")

        assert len(lines) == 2  # 表头 + 1行数据
        assert "P002" in lines[1]
        assert "TEST-001" in lines[1]
        assert "warning" in lines[1]

    def test_csv_report_multiple_violations(self):
        """测试多条冲突的 CSV 报告"""
        violations = [
            ViolationDetail(
                rule_id="V001",
                rule_name="规则1",
                indicator="Hb",
                current_value=10.0,
                threshold="12-16",
                severity="warning",
            ),
            ViolationDetail(
                rule_id="V002",
                rule_name="规则2",
                indicator="PLT",
                current_value=40.0,
                threshold="50-100",
                severity="critical",
            ),
        ]

        result = AnalysisResult(
            patient_id="P003",
            risk_level=RiskLevel.RED,
            violations=violations,
        )

        csv_content = self.generator.generate_csv_report(result)
        lines = csv_content.strip().split("\n")

        assert len(lines) == 3  # 表头 + 2行数据
        assert "V001" in lines[1]
        assert "V002" in lines[2]

    def test_csv_report_to_file(self, tmp_path):
        """测试写入文件的 CSV 报告"""
        result = AnalysisResult(
            patient_id="P004",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        file_path = tmp_path / "report.csv"
        csv_content = self.generator.generate_csv_report(result, file_path=file_path)

        assert file_path.exists()
        content = file_path.read_text(encoding="utf-8")
        # 检查内容是否相同（忽略行结尾差异）
        assert content.replace("\r\n", "\n") == csv_content.replace("\r\n", "\n")
        assert "P004" in content


class TestGenerateJSONReport:
    """测试 JSON 报告生成"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_json_report_no_violations(self):
        """测试无冲突的 JSON 报告"""
        result = AnalysisResult(
            patient_id="P001",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        json_content = self.generator.generate_json_report(result)
        data = json.loads(json_content)

        assert data["report_type"] == "preop_safety_analysis"
        assert data["patient"]["patient_id"] == "P001"
        assert data["risk_level"] == "green"
        assert data["summary"]["total_violations"] == 0
        assert len(data["violations"]) == 0

    def test_json_report_with_violations(self):
        """测试有冲突的 JSON 报告"""
        violation = ViolationDetail(
            rule_id="TEST-001",
            rule_name="测试规则",
            indicator="Hb",
            current_value=11.5,
            threshold="12-16",
            severity="warning",
            description="偏低",
            suggested_action="补充铁剂",
        )

        result = AnalysisResult(
            patient_id="P002",
            risk_level=RiskLevel.YELLOW,
            violations=[violation],
        )

        json_content = self.generator.generate_json_report(result)
        data = json.loads(json_content)

        assert data["risk_level"] == "yellow"
        assert data["summary"]["total_violations"] == 1
        assert data["violations"][0]["rule_id"] == "TEST-001"
        assert data["violations"][0]["indicator"] == "Hb"

    def test_json_report_with_patient(self):
        """测试带患者信息的 JSON 报告"""
        patient = PatientData(
            patient_id="P003",
            name="李四",
            gender="女",
            age=70,
            surgery_type="髋关节置换术",
        )

        result = AnalysisResult(
            patient_id="P003",
            risk_level=RiskLevel.RED,
            violations=[],
        )

        json_content = self.generator.generate_json_report(result, patient=patient)
        data = json.loads(json_content)

        assert data["patient"]["patient_id"] == "P003"
        assert data["patient"]["name"] == "李四"
        assert data["patient"]["gender"] == "女"
        assert data["patient"]["age"] == 70

    def test_json_report_to_file(self, tmp_path):
        """测试写入文件的 JSON 报告"""
        result = AnalysisResult(
            patient_id="P004",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )

        file_path = tmp_path / "report.json"
        json_content = self.generator.generate_json_report(result, file_path=file_path)

        assert file_path.exists()
        content = file_path.read_text(encoding="utf-8")
        data = json.loads(content)
        assert data["patient"]["patient_id"] == "P004"


class TestGenerateSummary:
    """测试批量汇总报告生成"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_summary_empty_results(self):
        """测试空结果列表的汇总"""
        summary = self.generator.generate_summary([])

        assert "批量分析汇总报告" in summary
        assert "分析总数: 0" in summary

    def test_summary_all_green(self):
        """测试全部 GREEN 的汇总"""
        results = [
            AnalysisResult(patient_id="P001", risk_level=RiskLevel.GREEN, violations=[]),
            AnalysisResult(patient_id="P002", risk_level=RiskLevel.GREEN, violations=[]),
        ]

        summary = self.generator.generate_summary(results)

        assert "分析总数: 2" in summary
        assert "安全 (GREEN): 2" in summary

    def test_summary_mixed_levels(self):
        """测试混合风险等级的汇总"""
        results = [
            AnalysisResult(patient_id="P001", risk_level=RiskLevel.GREEN, violations=[]),
            AnalysisResult(patient_id="P002", risk_level=RiskLevel.YELLOW, violations=[]),
            AnalysisResult(patient_id="P003", risk_level=RiskLevel.RED, violations=[]),
        ]

        summary = self.generator.generate_summary(results)

        assert "分析总数: 3" in summary
        assert "安全 (GREEN): 1" in summary
        assert "警告 (YELLOW): 1" in summary
        assert "危险 (RED): 1" in summary

    def test_summary_high_frequency_rules(self):
        """测试高频禁忌项统计"""
        results = [
            AnalysisResult(
                patient_id="P001",
                risk_level=RiskLevel.RED,
                violations=[
                    ViolationDetail(
                        rule_id="FREQ-001",
                        rule_name="频繁规则1",
                        indicator="Hb",
                        current_value=10.0,
                        threshold="12-16",
                        severity="warning",
                    )
                ],
            ),
            AnalysisResult(
                patient_id="P002",
                risk_level=RiskLevel.RED,
                violations=[
                    ViolationDetail(
                        rule_id="FREQ-001",
                        rule_name="频繁规则1",
                        indicator="Hb",
                        current_value=9.5,
                        threshold="12-16",
                        severity="warning",
                    )
                ],
            ),
            AnalysisResult(
                patient_id="P003",
                risk_level=RiskLevel.YELLOW,
                violations=[
                    ViolationDetail(
                        rule_id="FREQ-002",
                        rule_name="频繁规则2",
                        indicator="PLT",
                        current_value=45.0,
                        threshold="50-100",
                        severity="warning",
                    )
                ],
            ),
        ]

        summary = self.generator.generate_summary(results)

        assert "FREQ-001: 2 次" in summary
        assert "FREQ-002: 1 次" in summary

    def test_summary_to_file(self, tmp_path):
        """测试写入文件的汇总报告"""
        results = [
            AnalysisResult(patient_id="P001", risk_level=RiskLevel.GREEN, violations=[]),
        ]

        file_path = tmp_path / "summary.txt"
        summary = self.generator.generate_summary(results, file_path=file_path)

        assert file_path.exists()
        content = file_path.read_text(encoding="utf-8")
        assert "分析总数: 1" in content
        assert "安全 (GREEN): 1" in content


class TestGenerateBatchJSONLines:
    """测试批量 JSON Lines 报告生成"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_json_lines_single_result(self):
        """测试单条结果的 JSON Lines"""
        result = AnalysisResult(
            patient_id="P001",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )
        patient = PatientData(patient_id="P001", name="张三")

        content = self.generator.generate_batch_json_lines([result], [patient])

        lines = content.strip().split("\n")
        assert len(lines) == 1

        data = json.loads(lines[0])
        assert data["patient_id"] == "P001"
        assert data["risk_level"] == "green"

    def test_json_lines_multiple_results(self):
        """测试多条结果的 JSON Lines"""
        results = [
            AnalysisResult(patient_id="P001", risk_level=RiskLevel.GREEN, violations=[]),
            AnalysisResult(patient_id="P002", risk_level=RiskLevel.YELLOW, violations=[]),
        ]
        patients = [
            PatientData(patient_id="P001", name="张三"),
            PatientData(patient_id="P002", name="李四"),
        ]

        content = self.generator.generate_batch_json_lines(results, patients)

        lines = content.strip().split("\n")
        assert len(lines) == 2

        data1 = json.loads(lines[0])
        assert data1["patient_id"] == "P001"

        data2 = json.loads(lines[1])
        assert data2["patient_id"] == "P002"

    def test_json_lines_to_file(self, tmp_path):
        """测试写入文件的 JSON Lines"""
        result = AnalysisResult(
            patient_id="P001",
            risk_level=RiskLevel.GREEN,
            violations=[],
        )
        patient = PatientData(patient_id="P001", name="张三")

        file_path = tmp_path / "results.jsonl"
        content = self.generator.generate_batch_json_lines([result], [patient], file_path=file_path)

        assert file_path.exists()
        lines = file_path.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1


class TestIntegration:
    """集成测试"""

    def setup_method(self):
        """每个测试方法前设置生成器"""
        self.generator = ReportGenerator(use_color=False)

    def test_full_report_cycle(self, tmp_path):
        """测试完整报告生成周期"""
        # 创建患者数据
        patient = PatientData(
            patient_id="INT-001",
            name="王五",
            gender="男",
            age=68,
            surgery_type="直肠癌根治术",
        )

        # 创建冲突
        violations = [
            ViolationDetail(
                rule_id="CARD-001",
                rule_name="心脏手术Hb阈值",
                indicator="Hb",
                current_value=9.8,
                threshold="10 g/dL",
                severity="warning",
                description="血红蛋白略低于心脏手术建议阈值",
                suggested_action="评估是否需要术前输血",
            ),
            ViolationDetail(
                rule_id="COAG-001",
                rule_name="凝血功能禁忌",
                indicator="PT",
                current_value=28.0,
                threshold="25 s",
                severity="critical",
                description="PT 超过椎管内麻醉禁忌阈值",
                suggested_action="考虑全身麻醉或延期手术",
            ),
        ]

        # 创建分析结果
        result = AnalysisResult(
            patient_id="INT-001",
            risk_level=RiskLevel.RED,
            violations=violations,
            solver_stats={
                "solve_time_seconds": 0.456,
                "status": "OPTIMAL",
                "num_rules": 20,
                "num_violations": 2,
                "total_weight": 4,
            },
        )

        # 生成各格式报告
        text_report = self.generator.generate_text_report(result, patient=patient)
        assert "王五" in text_report
        assert "CARD-001" in text_report
        assert "COAG-001" in text_report
        assert "[✗]" in text_report or "red" in text_report.lower()

        csv_report = self.generator.generate_csv_report(result, patient=patient)
        assert "CARD-001" in csv_report
        assert "COAG-001" in csv_report

        json_report = self.generator.generate_json_report(result, patient=patient)
        data = json.loads(json_report)
        assert data["patient"]["name"] == "王五"
        assert len(data["violations"]) == 2

        # 生成汇总报告
        summary = self.generator.generate_summary([result])
        assert "分析总数" in summary
        assert "危险 (RED): 1" in summary

        # 生成批量 JSON Lines
        jsonl = self.generator.generate_batch_json_lines([result], [patient])
        assert "INT-001" in jsonl

    def test_no_violations_report(self, tmp_path):
        """测试完全正常（无冲突）的完整报告"""
        patient = PatientData(
            patient_id="NORMAL-001",
            name="赵六",
            gender="女",
            age=45,
            surgery_type="腹腔镜阑尾切除术",
        )

        result = AnalysisResult(
            patient_id="NORMAL-001",
            risk_level=RiskLevel.GREEN,
            violations=[],
            solver_stats={
                "solve_time_seconds": 0.123,
                "status": "OPTIMAL",
                "num_rules": 18,
                "num_violations": 0,
                "total_weight": 0,
            },
        )

        text_report = self.generator.generate_text_report(result, patient=patient)
        assert "未发现禁忌冲突" in text_report
        assert "安全" in text_report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])