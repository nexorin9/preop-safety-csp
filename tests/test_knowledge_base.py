"""
术前安全约束求解预警系统 - 知识库单元测试
"""

import pytest
from pathlib import Path
import sys

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.knowledge_base import KnowledgeBase, ContraindicationRule, Condition
from src.exceptions import DataLoadError, ConstraintParseError


class TestCondition:
    """测试 Condition 数据类"""

    def test_from_dict_lab_condition(self):
        """测试从字典创建 lab 类型条件"""
        data = {
            "type": "lab",
            "field": "Hb",
            "operator": "lt",
            "value": 7,
            "unit": "g/dL",
            "severity": "critical",
        }
        cond = Condition.from_dict(data)
        assert cond.type == "lab"
        assert cond.field_name == "Hb"
        assert cond.operator == "lt"
        assert cond.value == 7
        assert cond.unit == "g/dL"
        assert cond.severity == "critical"

    def test_from_dict_text_condition(self):
        """测试从字典创建 text 类型条件"""
        data = {
            "type": "text",
            "field": "ECG_conclusion",
            "operator": "contains",
            "value": "急性心肌梗死",
            "severity": "critical",
        }
        cond = Condition.from_dict(data)
        assert cond.type == "text"
        assert cond.field_name == "ECG_conclusion"
        assert cond.operator == "contains"
        assert cond.value == "急性心肌梗死"

    def test_from_dict_composite_condition(self):
        """测试从字典创建 composite 类型条件"""
        data = {
            "type": "composite",
            "logic": "AND",
            "conditions": [
                {"type": "lab", "field": "Hb", "operator": "lt", "value": 7, "severity": "critical"},
                {"type": "lab", "field": "surgery_urgency", "operator": "eq", "value": "限期", "severity": "warning"},
            ],
            "severity": "critical",
        }
        cond = Condition.from_dict(data)
        assert cond.type == "composite"
        assert cond.logic == "AND"
        assert len(cond.conditions) == 2
        assert cond.conditions[0].field_name == "Hb"
        assert cond.conditions[1].field_name == "surgery_urgency"

    def test_to_dict(self):
        """测试转为字典"""
        cond = Condition(
            type="lab",
            field_name="PLT",
            operator="lt",
            value=50,
            unit="×10⁹/L",
            severity="critical",
        )
        d = cond.to_dict()
        assert d["type"] == "lab"
        assert d["field"] == "PLT"
        assert d["operator"] == "lt"
        assert d["value"] == 50


class TestContraindicationRule:
    """测试 ContraindicationRule 数据类"""

    def test_from_dict_complete(self):
        """测试从完整字典创建规则"""
        data = {
            "id": "COAG-001",
            "name": "PT显著延长椎管内麻醉禁忌",
            "description": "PT>25秒时严禁椎管内麻醉",
            "category": "coagulation",
            "applicable_surgery_types": [],
            "severity": "critical",
            "urgency": ["all"],
            "conditions": [
                {"type": "lab", "field": "PT", "operator": "gt", "value": 25, "unit": "s", "severity": "critical"}
            ],
            "suggested_action": "禁止椎管内麻醉",
            "references": "《麻醉质量控制标准》",
            "tags": ["凝血", "PT", "椎管内麻醉"],
        }
        rule = ContraindicationRule.from_dict(data)
        assert rule.id == "COAG-001"
        assert rule.name == "PT显著延长椎管内麻醉禁忌"
        assert rule.category == "coagulation"
        assert rule.severity == "critical"
        assert len(rule.conditions) == 1
        assert rule.conditions[0].field_name == "PT"

    def test_is_applicable_to_surgery_all(self):
        """测试空手术类型列表表示适用于所有"""
        rule = ContraindicationRule(
            id="TEST-001",
            name="测试规则",
            description="",
            category="test",
            applicable_surgery_types=[],
            severity="warning",
            urgency=["all"],
            conditions=[],
        )
        assert rule.is_applicable_to_surgery("心脏手术", "急诊") is True
        assert rule.is_applicable_to_surgery("神经外科", "择期") is True

    def test_is_applicable_to_surgery_specific(self):
        """测试特定手术类型过滤"""
        rule = ContraindicationRule(
            id="TEST-002",
            name="测试规则",
            description="",
            category="test",
            applicable_surgery_types=["心脏手术", "神经外科手术"],
            severity="warning",
            urgency=["all"],
            conditions=[],
        )
        assert rule.is_applicable_to_surgery("心脏手术", "择期") is True
        assert rule.is_applicable_to_surgery("骨科手术", "择期") is False

    def test_is_applicable_to_surgery_urgency(self):
        """测试紧迫性过滤"""
        rule = ContraindicationRule(
            id="TEST-003",
            name="测试规则",
            description="",
            category="test",
            applicable_surgery_types=[],
            severity="critical",
            urgency=["择期"],
            conditions=[],
        )
        assert rule.is_applicable_to_surgery("心脏手术", "择期") is True
        assert rule.is_applicable_to_surgery("心脏手术", "急诊") is False


class TestKnowledgeBase:
    """测试 KnowledgeBase 类"""

    @pytest.fixture
    def yaml_path(self):
        """获取 YAML 文件路径"""
        return str(Path(__file__).parent.parent / "data" / "contraindication_rules.yaml")

    @pytest.fixture
    def kb(self, yaml_path):
        """创建知识库实例"""
        return KnowledgeBase(yaml_path)

    def test_load_success(self, kb):
        """测试加载成功"""
        assert kb.is_loaded is True
        assert kb.rule_count > 0
        assert kb.version == "1.0"

    def test_load_file_not_exists(self):
        """测试加载不存在的文件"""
        kb = KnowledgeBase()
        with pytest.raises(DataLoadError):
            kb.load("/nonexistent/path/rules.yaml")

    def test_get_rule_by_id_exists(self, kb):
        """测试获取存在的规则"""
        rule = kb.get_rule_by_id("COAG-001")
        assert rule is not None
        assert rule.id == "COAG-001"
        assert rule.name == "PT显著延长（>25s）椎管内麻醉禁忌"

    def test_get_rule_by_id_not_exists(self, kb):
        """测试获取不存在的规则"""
        rule = kb.get_rule_by_id("NONEXIST-001")
        assert rule is None

    def test_get_applicable_rules_basic(self, kb):
        """测试获取适用规则"""
        rules = kb.get_applicable_rules("心脏手术", "择期")
        assert len(rules) > 0
        # 验证返回的都是适用于该手术的规则
        for rule in rules:
            assert rule.is_applicable_to_surgery("心脏手术", "择期") is True

    def test_get_applicable_rules_by_category(self, kb):
        """测试按类别获取规则"""
        coagulation_rules = kb.get_rules_by_category("coagulation")
        assert len(coagulation_rules) > 0
        for rule in coagulation_rules:
            assert rule.category == "coagulation"

    def test_get_all_rules(self, kb):
        """测试获取所有规则"""
        all_rules = kb.get_all_rules()
        assert len(all_rules) == kb.rule_count
        assert len(all_rules) > 20  # 确认规则数量

    def test_get_categories(self, kb):
        """测试获取所有类别"""
        categories = kb.get_categories()
        assert "coagulation" in categories
        assert "cardiac" in categories
        assert "metabolic" in categories
        assert "renal" in categories
        assert "respiratory" in categories

    def test_search_by_tag(self, kb):
        """测试按标签搜索"""
        rules = kb.search_by_tag("椎管内麻醉")
        assert len(rules) > 0
        for rule in rules:
            assert "椎管内麻醉" in rule.tags

    def test_search_by_keyword(self, kb):
        """测试按关键词搜索"""
        rules = kb.search_by_keyword("血小板")
        assert len(rules) > 0
        for rule in rules:
            assert "血小板" in rule.name or "血小板" in rule.description

    def test_reload(self, kb):
        """测试热重载"""
        original_count = kb.rule_count
        kb.reload()
        assert kb.rule_count == original_count
        assert kb.is_loaded is True

    def test_len_and_contains(self, kb):
        """测试 len 和 contains"""
        assert len(kb) == kb.rule_count
        assert "COAG-001" in kb
        assert "NONEXIST" not in kb

    def test_repr(self, kb):
        """测试 __repr__"""
        repr_str = repr(kb)
        assert "KnowledgeBase" in repr_str
        assert "rules=" in repr_str


class TestKnowledgeBaseEdgeCases:
    """测试知识库边界情况"""

    def test_empty_yaml(self, tmp_path):
        """测试加载空 YAML 文件"""
        empty_file = tmp_path / "empty.yaml"
        empty_file.write_text("", encoding="utf-8")
        kb = KnowledgeBase()
        with pytest.raises(ConstraintParseError):
            kb.load(str(empty_file))

    def test_invalid_yaml_syntax(self, tmp_path):
        """测试无效 YAML 语法"""
        invalid_file = tmp_path / "invalid.yaml"
        invalid_file.write_text("invalid: [unclosed", encoding="utf-8")
        kb = KnowledgeBase()
        with pytest.raises(ConstraintParseError):
            kb.load(str(invalid_file))

    def test_rule_without_id(self, tmp_path):
        """测试缺少 id 的规则"""
        invalid_file = tmp_path / "no_id.yaml"
        invalid_file.write_text(
            """
version: "1.0"
contraindications:
  - name: "测试规则"
    category: "test"
""",
            encoding="utf-8",
        )
        kb = KnowledgeBase()
        with pytest.raises(ConstraintParseError):
            kb.load(str(invalid_file))

    def test_no_yaml_path_for_reload(self):
        """测试未设置路径时重载"""
        kb = KnowledgeBase()
        with pytest.raises(DataLoadError):
            kb.reload()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])