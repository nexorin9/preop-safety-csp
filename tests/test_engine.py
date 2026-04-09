"""
术前安全分析引擎单元测试
测试 PreopSafetyEngine 类的功能
"""

import pytest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock

from src.engine import PreopSafetyEngine
from src.models import PatientData, LabResult, RiskLevel, AnalysisResult
from src.exceptions import PreopSafetyError, ValidationError


class TestPreopSafetyEngineInit:
    """测试引擎初始化"""

    def test_default_initialization(self):
        """测试默认初始化"""
        engine = PreopSafetyEngine()
        assert engine.solver_timeout == 30
        assert engine.use_color is True
        assert engine._knowledge_base is not None
        assert engine._knowledge_base.is_loaded

    def test_custom_timeout(self):
        """测试自定义超时时间"""
        engine = PreopSafetyEngine(solver_timeout=60)
        assert engine.solver_timeout == 60

    def test_custom_rules_file(self, tmp_path):
        """测试自定义规则文件"""
        # 创建一个最小化的规则文件
        rules_file = tmp_path / "test_rules.yaml"
        rules_file.write_text("""
version: "1.0"
contraindications: []
""", encoding="utf-8")
        engine = PreopSafetyEngine(rules_file=str(rules_file))
        assert engine._knowledge_base is not None


class TestFieldMapping:
    """测试字段映射"""

    def test_get_field_mapper(self):
        """测试获取字段映射器"""
        engine = PreopSafetyEngine()
        mapper = engine.get_field_mapper()
        assert mapper is not None
        # 再次获取应该是同一个实例
        mapper2 = engine.get_field_mapper()
        assert mapper is mapper2

    def test_set_custom_field_mapping(self):
        """测试设置自定义字段映射"""
        engine = PreopSafetyEngine()
        custom = {"肌红蛋白": "Mb", "myoglobin": "Mb"}
        engine.set_field_mapping(custom)
        mapper = engine.get_field_mapper()
        assert "肌红蛋白" in mapper._lab_mapping


class TestLoadPatientData:
    """测试患者数据加载"""

    def test_load_patient_data_from_dict(self):
        """测试从字典加载患者数据"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "P001",
            "name": "张三",
            "gender": "男",
            "age": 65,
            "surgery_type": "心脏手术",
            "Hb": 10.5,
            "WBC": 8.0,
            "PLT": 200,
        }
        patient = engine.load_patient_data(data)
        assert patient.patient_id == "P001"
        assert patient.name == "张三"
        assert patient.gender == "男"
        assert patient.age == 65
        assert patient.surgery_type == "心脏手术"
        assert patient.has_lab("Hb")
        assert patient.get_lab_value("Hb") == 10.5

    def test_load_patient_data_with_patient_data_object(self):
        """测试从 PatientData 对象加载"""
        engine = PreopSafetyEngine()
        patient = PatientData(
            patient_id="P002",
            name="李四",
            gender="女",
            age=45,
            surgery_type="骨科手术",
        )
        patient.add_lab_result(LabResult(name="Hb", value=13.0))

        result = engine.load_patient_data(patient)
        assert result.patient_id == "P002"
        assert result.has_lab("Hb")

    def test_load_patient_data_missing_id_raises_error(self):
        """测试缺少患者ID时抛出错误"""
        engine = PreopSafetyEngine()
        data = {
            "name": "王五",
            "age": 50,
        }
        with pytest.raises(PreopSafetyError):
            engine.load_patient_data(data)

    def test_load_patient_data_with_aliases(self):
        """测试字段别名映射"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "P003",
            "姓名": "赵六",  # 别名
            "性别": "女",     # 别名
            "血红蛋白": 14.0,  # Hb 的别名
            " WBC": 6.5,      # WBC 的别名
        }
        patient = engine.load_patient_data(data)
        assert patient.name == "赵六"
        assert patient.gender == "女"
        assert patient.has_lab("Hb")
        assert patient.get_lab_value("Hb") == 14.0


class TestAnalyze:
    """测试分析功能"""

    def test_analyze_safe_patient(self):
        """测试分析安全患者"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "SAFE001",
            "name": "正常患者",
            "gender": "男",
            "age": 30,
            "surgery_type": "阑尾切除术",
            "Hb": 14.0,
            "WBC": 7.0,
            "PLT": 200,
            "PT": 13.0,
            "APTT": 35.0,
            "Cr": 80.0,
            "BUN": 5.5,
            "GLU": 5.0,
            "K": 4.2,
            "Na": 142.0,
        }
        result = engine.analyze(data)
        assert result is not None
        assert result.patient_id == "SAFE001"
        assert isinstance(result.risk_level, RiskLevel)
        assert isinstance(result.violations, list)

    def test_analyze_with_low_hemoglobin(self):
        """测试分析血红蛋白偏低的患者"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "ANEMIA001",
            "name": "贫血患者",
            "gender": "女",
            "age": 55,
            "surgery_type": "心脏手术",
            "Hb": 6.5,  # 严重偏低
            "WBC": 8.0,
            "PLT": 180,
        }
        result = engine.analyze(data)
        assert result.patient_id == "ANEMIA001"
        # 血红蛋白严重偏低应该产生警告或危险

    def test_analyze_updates_current_result(self):
        """测试分析后更新当前结果"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "CURRENT001",
            "name": "测试",
            "surgery_type": "胆囊切除术",
            "Hb": 13.0,
            "WBC": 6.5,
            "PLT": 220,
        }
        engine.analyze(data)
        assert engine._current_result is not None
        assert engine._current_result.patient_id == "CURRENT001"

    def test_analyze_with_surgery_type_override(self):
        """测试手术类型覆盖"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "OVERRIDE001",
            "name": "测试",
            "surgery_type": "非心脏手术",
            "Hb": 10.0,
        }
        result = engine.analyze(data, surgery_type="心脏手术")
        assert engine._current_surgery_case.surgery_name == "心脏手术"


class TestGenerateReport:
    """测试报告生成"""

    def test_generate_text_report(self):
        """测试生成文本报告"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "REPORT001",
            "name": "报告测试",
            "surgery_type": "疝气修补术",
            "Hb": 13.5,
            "WBC": 7.0,
            "PLT": 210,
        }
        engine.analyze(data)
        report = engine.generate_report(output_format="text")
        assert isinstance(report, str)
        assert "REPORT001" in report
        assert "风险" in report

    def test_generate_csv_report(self):
        """测试生成 CSV 报告"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "CSV001",
            "name": "CSV测试",
            "surgery_type": "痔切除术",
            "Hb": 12.0,
        }
        engine.analyze(data)
        report = engine.generate_report(output_format="csv")
        assert isinstance(report, str)
        assert "CSV001" in report

    def test_generate_json_report(self):
        """测试生成 JSON 报告"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "JSON001",
            "name": "JSON测试",
            "surgery_type": "囊肿切除术",
            "Hb": 14.0,
        }
        engine.analyze(data)
        report = engine.generate_report(output_format="json")
        assert isinstance(report, str)
        assert "JSON001" in report
        assert "risk_level" in report

    def test_generate_report_without_result_raises_error(self):
        """测试没有结果时报告生成失败"""
        engine = PreopSafetyEngine()
        with pytest.raises(PreopSafetyError):
            engine.generate_report()

    def test_generate_report_to_file(self, tmp_path):
        """测试报告输出到文件"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "FILE001",
            "name": "文件测试",
            "surgery_type": "阑尾切除术",
            "Hb": 13.0,
        }
        engine.analyze(data)
        output_file = tmp_path / "report.txt"
        report = engine.generate_report(output_format="text", output_file=output_file)
        assert output_file.exists()
        assert output_file.read_text(encoding="utf-8") == report


class TestKnowledgeBaseAccess:
    """测试知识库访问"""

    def test_get_knowledge_base(self):
        """测试获取知识库"""
        engine = PreopSafetyEngine()
        kb = engine.get_knowledge_base()
        assert kb is not None
        assert kb.is_loaded

    def test_reload_knowledge_base(self):
        """测试热重载知识库"""
        engine = PreopSafetyEngine()
        initial_count = engine._knowledge_base.rule_count
        engine.reload_knowledge_base()
        assert engine._knowledge_base.rule_count == initial_count


class TestLastResult:
    """测试最近结果获取"""

    def test_get_last_result_after_analyze(self):
        """测试分析后获取最近结果"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "LAST001",
            "name": "最后测试",
            "surgery_type": "小手术",
            "Hb": 14.0,
        }
        engine.analyze(data)
        last = engine.get_last_result()
        assert last is not None
        assert last.patient_id == "LAST001"

    def test_get_last_result_before_analyze(self):
        """测试分析前获取最近结果返回 None"""
        engine = PreopSafetyEngine()
        last = engine.get_last_result()
        assert last is None


class TestEngineRepr:
    """测试引擎字符串表示"""

    def test_repr(self):
        """测试 __repr__ 方法"""
        engine = PreopSafetyEngine()
        repr_str = repr(engine)
        assert "PreopSafetyEngine" in repr_str
        assert "timeout" in repr_str


class TestIntegration:
    """集成测试"""

    def test_full_analysis_cycle(self):
        """测试完整分析流程"""
        engine = PreopSafetyEngine()

        # 准备患者数据
        patient_data = {
            "patient_id": "INT001",
            "name": "集成测试患者",
            "gender": "男",
            "age": 50,
            "surgery_type": "腹腔镜胆囊切除术",
            "Hb": 13.5,
            "WBC": 6.8,
            "PLT": 220,
            "PT": 12.5,
            "APTT": 32.0,
            "Cr": 75.0,
            "BUN": 5.0,
            "GLU": 4.8,
            "K": 4.0,
            "Na": 141.0,
        }

        # 加载数据
        patient = engine.load_patient_data(patient_data)
        assert patient.patient_id == "INT001"

        # 执行分析
        result = engine.analyze()
        assert result.patient_id == "INT001"
        assert isinstance(result.risk_level, RiskLevel)

        # 生成报告
        text_report = engine.generate_report(output_format="text")
        assert "INT001" in text_report

        json_report = engine.generate_report(output_format="json")
        assert "INT001" in json_report

        # 获取最近结果
        last_result = engine.get_last_result()
        assert last_result.patient_id == "INT001"

    def test_analyze_with_missing_lab_values(self):
        """测试有缺失检验值的分析"""
        engine = PreopSafetyEngine()
        data = {
            "patient_id": "MISSING001",
            "name": "缺失数据患者",
            "surgery_type": "小手术",
            "Hb": 12.0,
            # 故意缺少其他检验值
        }
        result = engine.analyze(data)
        assert result.patient_id == "MISSING001"
        # 应该能正常处理，不会因为缺失数据而崩溃
