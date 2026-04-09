"""
CP-SAT 求解器单元测试
"""

import pytest
from ortools.sat.python import cp_model

from src.cpsat_solver import (
    PreopSolver,
    SolverResult,
    SolverStats,
    create_solver,
)
from src.cpsat_variables import (
    LabVariable,
    VariableSet,
    SurgeryContext,
    ValueRange,
)
from src.knowledge_base import KnowledgeBase, ContraindicationRule, Condition
from src.models import RiskLevel
from src.exceptions import SolverError


class TestSolverStats:
    """SolverStats 数据类测试"""

    def test_default_constructor(self):
        """测试默认构造"""
        stats = SolverStats()
        assert stats.solve_time_ms == 0
        assert stats.solve_time_seconds == 0.0
        assert stats.status == ""
        assert stats.num_bol_vars == 0
        assert stats.num_int_vars == 0
        assert stats.num_constraints == 0
        assert stats.objective_value == 0
        assert stats.solutions_count == 0

    def test_constructor_with_values(self):
        """测试带值构造"""
        stats = SolverStats(
            solve_time_ms=1500,
            solve_time_seconds=1.5,
            status="OPTIMAL",
            num_bol_vars=100,
            num_int_vars=50,
            num_constraints=200,
            objective_value=3,
            solutions_count=1,
        )
        assert stats.solve_time_ms == 1500
        assert stats.solve_time_seconds == 1.5
        assert stats.status == "OPTIMAL"
        assert stats.num_bol_vars == 100
        assert stats.num_int_vars == 50
        assert stats.num_constraints == 200
        assert stats.objective_value == 3
        assert stats.solutions_count == 1


class TestPreopSolver:
    """PreopSolver 类测试"""

    def test_constructor(self):
        """测试构造函数"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(
            surgery_type="腹腔镜胆囊切除术",
            anesthesia_type="全身麻醉",
        )
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(
            variable_set=variable_set,
            surgery_context=surgery_context,
            knowledge_base=knowledge_base,
            solver_timeout=60,
        )

        assert solver.variable_set is variable_set
        assert solver.surgery_context is surgery_context
        assert solver.knowledge_base is knowledge_base
        assert solver.solver_timeout == 60

    def test_create_solver_factory(self):
        """测试工厂函数"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="阑尾切除术")
        knowledge_base = KnowledgeBase()

        solver = create_solver(
            variable_set=variable_set,
            surgery_context=surgery_context,
            knowledge_base=knowledge_base,
        )

        assert isinstance(solver, PreopSolver)
        assert solver.solver_timeout == 30  # 默认超时

    def test_build_model_empty_knowledge_base(self):
        """测试构建空知识库模型"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="阑尾切除术")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        model = solver.build_model()

        assert isinstance(model, cp_model.CpModel)

    def test_build_model_with_rules(self):
        """测试构建有规则的知识库模型"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="腹腔镜胆囊切除术")

        # 添加测试变量
        hb_var = LabVariable(
            name="Hb",
            current_value=11.0,
            ref_low=120.0,
            ref_high=160.0,
            unit="g/L",
        )
        variable_set.add_variable(hb_var)

        # 创建知识库
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        model = solver.build_model()

        assert isinstance(model, cp_model.CpModel)


class TestSolveAndAnalyze:
    """solve_and_analyze 集成测试"""

    def test_solve_and_analyze_no_violations(self):
        """测试无冲突的分析"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(
            surgery_type="腹腔镜胆囊切除术",
            anesthesia_type="全身麻醉",
        )

        # 添加正常检验值
        hb_var = LabVariable(
            name="Hb",
            current_value=140.0,  # 正常范围
            ref_low=120.0,
            ref_high=160.0,
            unit="g/L",
        )
        variable_set.add_variable(hb_var)

        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        result = solver.solve_and_analyze()

        assert isinstance(result, SolverResult)
        assert result.risk_level == RiskLevel.GREEN
        assert len(result.violations) == 0

    def test_solve_and_analyze_with_empty_kb(self):
        """测试空知识库的分析"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="腹腔镜胆囊切除术")

        # 添加一些检验值
        variable_set.add_variable(LabVariable(
            name="Hb",
            current_value=100.0,
            ref_low=120.0,
            ref_high=160.0,
        ))

        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        result = solver.solve_and_analyze()

        assert result.risk_level == RiskLevel.GREEN


class TestComputeRiskLevel:
    """compute_risk_level 测试"""

    def test_compute_risk_level_empty_violations(self):
        """测试无冲突时返回 GREEN"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        risk_level = solver.compute_risk_level([])

        assert risk_level == RiskLevel.GREEN

    def test_compute_risk_level_critical_violations(self):
        """测试有 critical 冲突时返回 RED"""
        from src.models import ViolationDetail

        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)

        violations = [
            ViolationDetail(
                rule_id="TEST-001",
                rule_name="Test Rule",
                indicator="Hb",
                current_value=60.0,
                threshold="70 g/L",
                severity="critical",
            )
        ]

        risk_level = solver.compute_risk_level(violations)
        assert risk_level == RiskLevel.RED

    def test_compute_risk_level_warning_violations(self):
        """测试只有 warning 冲突时返回 YELLOW"""
        from src.models import ViolationDetail

        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)

        violations = [
            ViolationDetail(
                rule_id="TEST-001",
                rule_name="Test Rule",
                indicator="Hb",
                current_value=115.0,
                threshold="120 g/L",
                severity="warning",
            )
        ]

        risk_level = solver.compute_risk_level(violations)
        assert risk_level == RiskLevel.YELLOW

    def test_compute_risk_level_multiple_warnings(self):
        """测试多个 warning 冲突时返回 RED"""
        from src.models import ViolationDetail

        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)

        violations = [
            ViolationDetail(
                rule_id="TEST-001",
                rule_name="Test Rule 1",
                indicator="Hb",
                current_value=115.0,
                threshold="120 g/L",
                severity="warning",
            ),
            ViolationDetail(
                rule_id="TEST-002",
                rule_name="Test Rule 2",
                indicator="PLT",
                current_value=90.0,
                threshold="100 x10^9/L",
                severity="warning",
            ),
            ViolationDetail(
                rule_id="TEST-003",
                rule_name="Test Rule 3",
                indicator="K",
                current_value=3.2,
                threshold="3.5 mmol/L",
                severity="warning",
            ),
        ]

        risk_level = solver.compute_risk_level(violations)
        assert risk_level == RiskLevel.RED


class TestGetSolutionStats:
    """get_solution_stats 测试"""

    def test_get_solution_stats_no_result(self):
        """测试未执行求解时返回空"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        stats = solver.get_solution_stats()

        assert stats == {}

    def test_get_solution_stats_after_build(self):
        """测试构建模型后获取统计"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        solver.build_model()

        stats = solver.get_solution_stats()
        assert isinstance(stats, dict)


class TestStatusMapping:
    """状态码映射测试"""

    def test_status_mapping_feasible(self):
        """测试 FEASIBLE 状态映射"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        status_str = solver._map_status(cp_model.FEASIBLE)

        assert status_str == "FEASIBLE"

    def test_status_mapping_optimal(self):
        """测试 OPTIMAL 状态映射"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        status_str = solver._map_status(cp_model.OPTIMAL)

        assert status_str == "OPTIMAL"

    def test_status_mapping_infeasible(self):
        """测试 INFEASIBLE 状态映射"""
        variable_set = VariableSet()
        surgery_context = SurgeryContext(surgery_type="test")
        knowledge_base = KnowledgeBase()

        solver = PreopSolver(variable_set, surgery_context, knowledge_base)
        status_str = solver._map_status(cp_model.INFEASIBLE)

        assert status_str == "INFEASIBLE"


class TestSurgeryContextDetection:
    """手术上下文自动检测测试"""

    def test_cardiac_surgery_detection(self):
        """测试心脏手术自动检测"""
        context = SurgeryContext(
            surgery_type="心脏瓣膜置换术",
            anesthesia_type="全身麻醉",
        )
        assert context.is_cardiac_surgery is True
        assert context.is_neuraxial_anesthesia is False

    def test_neuraxial_anesthesia_detection(self):
        """测试椎管内麻醉自动检测"""
        context = SurgeryContext(
            surgery_type="腹腔镜胆囊切除术",
            anesthesia_type="椎管内麻醉",
        )
        assert context.is_cardiac_surgery is False
        assert context.is_neuraxial_anesthesia is True

    def test_combined_detection(self):
        """测试联合检测"""
        context = SurgeryContext(
            surgery_type="心脏外科手术",
            anesthesia_type="硬膜外麻醉",
        )
        assert context.is_cardiac_surgery is True
        assert context.is_neuraxial_anesthesia is True
