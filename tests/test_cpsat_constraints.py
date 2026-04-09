"""
术前安全约束求解预警系统 - CP-SAT 约束构建单元测试
"""

import pytest
from pathlib import Path
import sys

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from ortools.sat.python import cp_model

from src.cpsat_constraints import (
    ConstraintBuilder,
    EncodedConstraint,
    ConstraintResult,
    SEVERITY_WEIGHTS,
)
from src.cpsat_variables import (
    LabVariable,
    VariableSet,
    SurgeryContext,
    ValueRange,
    DOMAIN_VALUES,
    create_variable_from_lab_result,
)
from src.knowledge_base import ContraindicationRule, Condition


class TestSeverityWeights:
    """测试严重程度权重映射"""

    def test_critical_weight(self):
        assert SEVERITY_WEIGHTS["critical"] == 3

    def test_warning_weight(self):
        assert SEVERITY_WEIGHTS["warning"] == 1

    def test_unknown_severity_default(self):
        assert SEVERITY_WEIGHTS.get("unknown", 1) == 1


class TestConstraintBuilder:
    """测试 ConstraintBuilder 类"""

    def _make_variable_set(self) -> VariableSet:
        """创建测试用变量集合"""
        vs = VariableSet()

        # 血红蛋白 Hb: 参考范围 120-160 g/L (12-16 g/dL)
        vs.add_variable(create_variable_from_lab_result(
            "Hb", 95.0, "g/L", ref_low=120.0, ref_high=160.0
        ))

        # 血小板 PLT: 参考范围 100-300 ×10^9/L
        vs.add_variable(create_variable_from_lab_result(
            "PLT", 45.0, "×10^9/L", ref_low=100.0, ref_high=300.0
        ))

        # PT: 参考范围 11-14 s
        vs.add_variable(create_variable_from_lab_result(
            "PT", 28.0, "s", ref_low=11.0, ref_high=14.0
        ))

        # 血糖 GLU: 参考范围 3.9-6.1 mmol/L
        vs.add_variable(create_variable_from_lab_result(
            "GLU", 15.0, "mmol/L", ref_low=3.9, ref_high=6.1
        ))

        # 肌酐 Cr: 参考范围 44-133 μmol/L
        vs.add_variable(create_variable_from_lab_result(
            "Cr", 500.0, "μmol/L", ref_low=44.0, ref_high=133.0
        ))

        # 钾 K: 参考范围 3.5-5.3 mmol/L
        vs.add_variable(create_variable_from_lab_result(
            "K", 6.5, "mmol/L", ref_low=3.5, ref_high=5.3
        ))

        # 心电图结论（文本字段）
        vs.add_variable(LabVariable(
            name="ECG_conclusion",
            current_value="急性心肌梗死",
            unit="",
        ))

        # 胸片结论（文本字段）
        vs.add_variable(LabVariable(
            name="Chest_Xray_conclusion",
            current_value="肺部感染",
            unit="",
        ))

        return vs

    def _make_surgery_context(self) -> SurgeryContext:
        """创建测试用手术上下文"""
        return SurgeryContext(
            surgery_type="腹腔镜胆囊切除术",
            surgery_grade="II",
            anesthesia_type="全身麻醉",
            department="普外科",
            urgency="择期",
        )

    def test_severity_to_weight_critical(self):
        """测试 critical 权重"""
        vs = VariableSet()
        ctx = SurgeryContext()
        builder = ConstraintBuilder(vs, ctx)
        assert builder.severity_to_weight("critical") == 3

    def test_severity_to_weight_warning(self):
        """测试 warning 权重"""
        vs = VariableSet()
        ctx = SurgeryContext()
        builder = ConstraintBuilder(vs, ctx)
        assert builder.severity_to_weight("warning") == 1

    def test_severity_to_weight_unknown(self):
        """测试未知严重程度默认值"""
        vs = VariableSet()
        ctx = SurgeryContext()
        builder = ConstraintBuilder(vs, ctx)
        assert builder.severity_to_weight("unknown") == 1

    def test_encode_lab_condition_lt_satisfied(self):
        """测试 lab 条件 lt（小于）- 当前值满足条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # Hb < 100 (当前值 95)，应该满足
        cond = Condition(
            type="lab",
            field_name="Hb",
            operator="lt",
            value=100.0,
            severity="critical",
        )

        expr, satisfied = builder.encode_lab_condition(cond, model)
        assert satisfied is True

    def test_encode_lab_condition_lt_not_satisfied(self):
        """测试 lab 条件 lt（小于）- 当前值不满足条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # Hb < 90 (当前值 95)，不满足
        cond = Condition(
            type="lab",
            field_name="Hb",
            operator="lt",
            value=90.0,
            severity="critical",
        )

        expr, satisfied = builder.encode_lab_condition(cond, model)
        assert satisfied is False

    def test_encode_lab_condition_gt_satisfied(self):
        """测试 lab 条件 gt（大于）- 当前值满足条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # Cr > 450 (当前值 500)，满足
        cond = Condition(
            type="lab",
            field_name="Cr",
            operator="gt",
            value=450.0,
            severity="critical",
        )

        expr, satisfied = builder.encode_lab_condition(cond, model)
        assert satisfied is True

    def test_encode_lab_condition_missing_variable(self):
        """测试 lab 条件 - 变量缺失"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # 不存在的字段
        cond = Condition(
            type="lab",
            field_name="NONEXISTENT",
            operator="lt",
            value=100.0,
            severity="critical",
        )

        expr, satisfied = builder.encode_lab_condition(cond, model)
        assert expr is None
        assert satisfied is False

    def test_encode_text_condition_contains_satisfied(self):
        """测试文本条件 contains - 满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # ECG_conclusion contains "急性心肌梗死"
        cond = Condition(
            type="text",
            field_name="ECG_conclusion",
            operator="contains",
            value="急性心肌梗死",
            severity="critical",
        )

        expr, satisfied = builder.encode_text_condition(cond, model)
        assert satisfied is True

    def test_encode_text_condition_contains_not_satisfied(self):
        """测试文本条件 contains - 不满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # ECG_conclusion contains "陈旧性" (不含)
        cond = Condition(
            type="text",
            field_name="ECG_conclusion",
            operator="contains",
            value="陈旧性",
            severity="critical",
        )

        expr, satisfied = builder.encode_text_condition(cond, model)
        assert satisfied is False

    def test_encode_text_condition_not_contains(self):
        """测试文本条件 not_contains"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # ECG_conclusion not_contains "陈旧性" (确实不包含)
        cond = Condition(
            type="text",
            field_name="ECG_conclusion",
            operator="not_contains",
            value="陈旧性",
            severity="critical",
        )

        expr, satisfied = builder.encode_text_condition(cond, model)
        assert satisfied is True

    def test_encode_composite_and_all_satisfied(self):
        """测试复合条件 AND - 全部满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # (Hb < 100) AND (Cr > 400) - 两个都满足
        cond = Condition(
            type="composite",
            logic="AND",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=100.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="gt", value=400.0, severity="critical"),
            ],
        )

        expr, satisfied = builder.encode_composite(cond, model)
        assert satisfied is True

    def test_encode_composite_and_not_satisfied(self):
        """测试复合条件 AND - 部分不满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # (Hb < 90) AND (Cr > 400) - Hb 不满足
        cond = Condition(
            type="composite",
            logic="AND",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=90.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="gt", value=400.0, severity="critical"),
            ],
        )

        expr, satisfied = builder.encode_composite(cond, model)
        assert satisfied is False

    def test_encode_composite_or_any_satisfied(self):
        """测试复合条件 OR - 任一满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # (Hb < 90) OR (Cr > 400) - Cr 满足
        cond = Condition(
            type="composite",
            logic="OR",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=90.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="gt", value=400.0, severity="critical"),
            ],
        )

        expr, satisfied = builder.encode_composite(cond, model)
        assert satisfied is True

    def test_encode_composite_or_none_satisfied(self):
        """测试复合条件 OR - 全部不满足"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # (Hb < 90) OR (Cr < 400) - 都不满足
        cond = Condition(
            type="composite",
            logic="OR",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=90.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="lt", value=400.0, severity="critical"),
            ],
        )

        expr, satisfied = builder.encode_composite(cond, model)
        assert satisfied is False

    def test_build_constraints_single_rule(self):
        """测试构建单个规则约束"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        # 创建 PT > 25s 规则（违反）
        rule = ContraindicationRule(
            id="COAG-001",
            name="PT显著延长椎管内麻醉禁忌",
            description="PT>25秒",
            category="coagulation",
            severity="critical",
            conditions=[
                Condition(
                    type="lab",
                    field_name="PT",
                    operator="gt",
                    value=25.0,
                    unit="s",
                    severity="critical",
                ),
            ],
        )

        result = builder.build_constraints([rule], model)
        assert len(result.constraints) == 1
        assert result.constraints[0].rule_id == "COAG-001"
        assert result.constraints[0].severity == "critical"
        assert result.constraints[0].weight == 3

    def test_build_constraints_multiple_rules(self):
        """测试构建多个规则约束"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        model = cp_model.CpModel()

        rules = [
            ContraindicationRule(
                id="COAG-001",
                name="PT延长",
                description="PT>25",
                category="coagulation",
                severity="critical",
                conditions=[
                    Condition(type="lab", field_name="PT", operator="gt", value=25.0, severity="critical"),
                ],
            ),
            ContraindicationRule(
                id="COAG-003",
                name="血小板减少",
                description="PLT<50",
                category="coagulation",
                severity="critical",
                conditions=[
                    Condition(type="lab", field_name="PLT", operator="lt", value=50.0, severity="critical"),
                ],
            ),
        ]

        result = builder.build_constraints(rules, model)
        assert len(result.constraints) == 2
        rule_ids = [c.rule_id for c in result.constraints]
        assert "COAG-001" in rule_ids
        assert "COAG-003" in rule_ids

    def test_evaluate_lab_condition(self):
        """测试评估 lab 条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        # Hb < 100 (当前 95)
        cond = Condition(type="lab", field_name="Hb", operator="lt", value=100.0, severity="critical")
        assert builder._evaluate_lab_condition(cond) is True

        # Hb < 90 (当前 95)
        cond2 = Condition(type="lab", field_name="Hb", operator="lt", value=90.0, severity="critical")
        assert builder._evaluate_lab_condition(cond2) is False

    def test_evaluate_text_condition(self):
        """测试评估文本条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        # ECG contains "急性"
        cond = Condition(type="text", field_name="ECG_conclusion", operator="contains", value="急性", severity="critical")
        assert builder._evaluate_text_condition(cond) is True

        # ECG contains "陈旧性"
        cond2 = Condition(type="text", field_name="ECG_conclusion", operator="contains", value="陈旧性", severity="critical")
        assert builder._evaluate_text_condition(cond2) is False

    def test_evaluate_composite(self):
        """测试评估复合条件"""
        vs = self._make_variable_set()
        ctx = self._make_surgery_context()
        builder = ConstraintBuilder(vs, ctx)

        # AND: Hb < 100 AND Cr > 400
        cond = Condition(
            type="composite",
            logic="AND",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=100.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="gt", value=400.0, severity="critical"),
            ],
        )
        assert builder._evaluate_composite(cond) is True

        # OR: Hb < 90 OR Cr > 400
        cond2 = Condition(
            type="composite",
            logic="OR",
            conditions=[
                Condition(type="lab", field_name="Hb", operator="lt", value=90.0, severity="critical"),
                Condition(type="lab", field_name="Cr", operator="gt", value=400.0, severity="critical"),
            ],
        )
        assert builder._evaluate_composite(cond2) is True


class TestLabVariableDomainValues:
    """测试 LabVariable 离散域值"""

    def test_hb_very_low(self):
        """测试严重偏低的血红蛋白"""
        var = create_variable_from_lab_result(
            "Hb", 50.0, "g/L", ref_low=120.0, ref_high=160.0
        )
        assert var.get_value_range() == ValueRange.VERY_LOW
        assert var.get_discrete_value() == -2

    def test_hb_low(self):
        """测试偏低但不是严重的血红蛋白"""
        var = create_variable_from_lab_result(
            "Hb", 100.0, "g/L", ref_low=120.0, ref_high=160.0
        )
        assert var.get_value_range() == ValueRange.LOW
        assert var.get_discrete_value() == -1

    def test_hb_normal(self):
        """测试正常的血红蛋白"""
        var = create_variable_from_lab_result(
            "Hb", 140.0, "g/L", ref_low=120.0, ref_high=160.0
        )
        assert var.get_value_range() == ValueRange.NORMAL
        assert var.get_discrete_value() == 0

    def test_hb_high(self):
        """测试偏高的血红蛋白"""
        var = create_variable_from_lab_result(
            "Hb", 180.0, "g/L", ref_low=120.0, ref_high=160.0
        )
        assert var.get_value_range() == ValueRange.HIGH
        assert var.get_discrete_value() == 1

    def test_hb_very_high(self):
        """测试严重偏高的血红蛋白（very_high_factor=1.5，阈值=160*1.5=240）"""
        var = create_variable_from_lab_result(
            "Hb", 250.0, "g/L", ref_low=120.0, ref_high=160.0
        )
        assert var.get_value_range() == ValueRange.VERY_HIGH
        assert var.get_discrete_value() == 2

    def test_unknown_variable(self):
        """测试缺失值"""
        var = LabVariable(name="Hb", current_value=None)
        assert var.is_unknown is True
        assert var.get_discrete_value() == 0


class TestConstraintResult:
    """测试 ConstraintResult 数据类"""

    def test_constraint_result_defaults(self):
        """测试默认值"""
        result = ConstraintResult()
        assert result.constraints == []
        assert result.violations == []
        assert result.total_weight == 0

    def test_constraint_result_with_data(self):
        """测试带数据的 ConstraintResult"""
        model = cp_model.CpModel()
        true_var = model.new_bool_var("test")
        model.add(true_var == True)

        enc = EncodedConstraint(
            constraint=true_var,
            rule_id="TEST-001",
            severity="critical",
            weight=3,
            description="测试规则",
        )
        result = ConstraintResult(
            constraints=[enc],
            violations=["TEST-001"],
            total_weight=3,
        )
        assert len(result.constraints) == 1
        assert result.violations == ["TEST-001"]
        assert result.total_weight == 3
