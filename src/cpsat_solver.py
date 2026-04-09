"""
术前安全约束求解预警系统 - CP-SAT 求解器引擎
使用 OR-Tools CP-SAT 约束求解器检测术前禁忌冲突
"""

import time
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Tuple
from ortools.sat.python import cp_model

from src.knowledge_base import ContraindicationRule, KnowledgeBase
from src.cpsat_variables import LabVariable, VariableSet, SurgeryContext
from src.cpsat_constraints import ConstraintBuilder, ConstraintResult, SEVERITY_WEIGHTS
from src.models import ViolationDetail, RiskLevel
from src.config import DEFAULT_SOLVER_TIMEOUT_SECONDS
from src.exceptions import SolverError


@dataclass
class SolverStats:
    """
    求解器统计信息

    Attributes:
        solve_time_ms: 求解耗时（毫秒）
        solve_time_seconds: 求解耗时（秒）
        status: 求解器状态
        num_bol_vars: 布尔变量数量
        num_int_vars: 整数变量数量
        num_constraints: 约束数量
        objective_value: 目标函数值（总惩罚权重）
        solutions_count: 解的数量
        internal_solver_stats: 求解器内部统计
    """
    solve_time_ms: int = 0
    solve_time_seconds: float = 0.0
    status: str = ""
    num_bol_vars: int = 0
    num_int_vars: int = 0
    num_constraints: int = 0
    objective_value: int = 0
    solutions_count: int = 0
    internal_solver_stats: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SolverResult:
    """
    求解结果

    Attributes:
        violations: 冲突列表
        risk_level: 风险等级
        stats: 求解器统计信息
        model: CP-SAT 模型（用于调试）
        constraint_result: 约束构建结果
    """
    violations: List[ViolationDetail] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.GREEN
    stats: SolverStats = field(default_factory=SolverStats)
    model: Optional[cp_model.CpModel] = None
    constraint_result: Optional[ConstraintResult] = None


class PreopSolver:
    """
    术前安全 CP-SAT 求解器

    使用 OR-Tools CP-SAT 约束求解器，基于禁忌规则和患者检验数据，
    检测潜在的术前禁忌冲突并评估风险等级。

    Attributes:
        variable_set: CP-SAT 变量集合
        surgery_context: 手术上下文
        knowledge_base: 禁忌知识库
        solver_timeout: 求解超时时间（秒）
    """

    def __init__(
        self,
        variable_set: VariableSet,
        surgery_context: SurgeryContext,
        knowledge_base: KnowledgeBase,
        solver_timeout: int = DEFAULT_SOLVER_TIMEOUT_SECONDS,
    ):
        """
        初始化求解器

        Args:
            variable_set: CP-SAT 变量集合
            surgery_context: 手术上下文
            knowledge_base: 禁忌知识库
            solver_timeout: 求解超时时间（秒），默认 30 秒
        """
        self.variable_set = variable_set
        self.surgery_context = surgery_context
        self.knowledge_base = knowledge_base
        self.solver_timeout = solver_timeout
        self._model: Optional[cp_model.CpModel] = None
        self._constraint_builder: Optional[ConstraintBuilder] = None
        self._constraint_result: Optional[ConstraintResult] = None

    def build_model(self) -> cp_model.CpModel:
        """
        构建 CP-SAT 模型

        Returns:
            构建好的 CP-SAT 模型

        Raises:
            SolverError: 模型构建失败
        """
        try:
            # 创建 CP-SAT 模型
            model = cp_model.CpModel()

            # 获取适用的禁忌规则
            applicable_rules = self.knowledge_base.get_applicable_rules(
                surgery_type=self.surgery_context.surgery_type,
                urgency=self.surgery_context.urgency,
            )

            if not applicable_rules:
                # 没有适用规则，创建空模型
                self._model = model
                self._constraint_result = ConstraintResult()
                return model

            # 创建约束构建器
            self._constraint_builder = ConstraintBuilder(
                self.variable_set, self.surgery_context
            )

            # 构建约束
            self._constraint_result = self._constraint_builder.build_constraints(
                applicable_rules, model
            )

            # 设置目标函数（最小化总惩罚权重）
            self._setup_objective(model)

            self._model = model
            return model

        except Exception as e:
            raise SolverError(f"模型构建失败: {str(e)}")

    def _setup_objective(self, model: cp_model.CpModel) -> None:
        """
        设置目标函数

        目标是最小化总惩罚权重（即违反的规则越少越好）

        Args:
            model: CP-SAT 模型
        """
        if self._constraint_result is None or not self._constraint_result.constraints:
            return

        # 收集所有惩罚变量
        penalty_vars = []
        penalty_weights = []

        for encoded in self._constraint_result.constraints:
            # 每个规则对应一个惩罚变量
            rule_var = model.new_int_var(
                0, encoded.weight, f"rule_penalty_{encoded.rule_id}"
            )
            penalty_vars.append(rule_var)
            penalty_weights.append(encoded.weight)

            # 设置惩罚值
            if encoded.rule_id in self._constraint_result.violations:
                model.add(rule_var == encoded.weight)
            else:
                model.add(rule_var == 0)

        # 设置目标函数：最小化总惩罚
        if penalty_vars:
            model.minimize(sum(penalty_vars))

    def solve(self) -> Tuple[cp_model.CpModel, SolverStats]:
        """
        执行 CP-SAT 求解

        Returns:
            (求解后的模型, 求解统计信息)

        Raises:
            SolverError: 求解失败或超时
        """
        if self._model is None:
            self.build_model()

        stats = SolverStats()

        try:
            # 创建求解器
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = self.solver_timeout
            solver.parameters.log_search_progress = False

            # 记录开始时间
            start_time = time.time()

            # 执行求解
            status = solver.solve(self._model)

            # 记录结束时间
            end_time = time.time()
            stats.solve_time_ms = int((end_time - start_time) * 1000)
            stats.solve_time_seconds = end_time - start_time

            # 解析求解状态
            stats.status = self._map_status(status)

            # 获取统计信息
            if hasattr(solver, 'num_bol_vars'):
                stats.num_bol_vars = solver.num_bol_vars
            if hasattr(solver, 'num_int_vars'):
                stats.num_int_vars = solver.num_int_vars
            if hasattr(solver, 'num_constraints'):
                stats.num_constraints = solver.num_constraints

            # 获取目标函数值
            try:
                stats.objective_value = solver.objective_value
            except Exception:
                stats.objective_value = 0

            # 获取解的数量
            try:
                stats.solutions_count = solver.solutions_count
            except Exception:
                stats.solutions_count = 0

            # 检查求解状态
            if status == cp_model.UNKNOWN:
                raise SolverError(
                    "求解超时或未知错误",
                    solver_status="UNKNOWN",
                    solve_time_ms=stats.solve_time_ms,
                )
            elif status == cp_model.MODEL_INVALID:
                raise SolverError(
                    "模型无效",
                    solver_status="MODEL_INVALID",
                    solve_time_ms=stats.solve_time_ms,
                )

            return self._model, stats

        except SolverError:
            raise
        except Exception as e:
            raise SolverError(f"求解过程出错: {str(e)}")

    def _map_status(self, status: int) -> str:
        """
        将 CP-SAT 状态码映射为可读字符串

        Args:
            status: CP-SAT 状态码

        Returns:
            状态描述字符串
        """
        status_map = {
            cp_model.UNKNOWN: "UNKNOWN",
            cp_model.FEASIBLE: "FEASIBLE",
            cp_model.INFEASIBLE: "INFEASIBLE",
            cp_model.OPTIMAL: "OPTIMAL",
            cp_model.MODEL_INVALID: "MODEL_INVALID",
        }
        return status_map.get(status, f"UNKNOWN({status})")

    def extract_violations(self) -> List[ViolationDetail]:
        """
        从求解结果中提取冲突列表

        Returns:
            ViolationDetail 列表
        """
        violations = []

        if self._constraint_result is None:
            return violations

        # 获取适用的规则
        applicable_rules = self.knowledge_base.get_applicable_rules(
            surgery_type=self.surgery_context.surgery_type,
            urgency=self.surgery_context.urgency,
        )

        rule_map = {rule.id: rule for rule in applicable_rules}

        # 遍历违反的规则
        for violated_rule_id in self._constraint_result.violations:
            rule = rule_map.get(violated_rule_id)
            if rule is None:
                continue

            # 为每个条件生成 ViolationDetail
            for condition in rule.conditions:
                if self._is_condition_violated(condition):
                    violation = self._create_violation_detail(rule, condition)
                    violations.append(violation)

        return violations

    def _is_condition_violated(self, condition) -> bool:
        """
        检查条件是否被违反

        Args:
            condition: Condition 对象

        Returns:
            是否违反
        """
        if self._constraint_builder is None:
            return False

        return self._constraint_builder._evaluate_condition(condition)

    def _create_violation_detail(
        self, rule: ContraindicationRule, condition
    ) -> ViolationDetail:
        """
        创建 ViolationDetail 对象

        Args:
            rule: 禁忌规则
            condition: 触发的条件

        Returns:
            ViolationDetail 对象
        """
        # 获取当前值
        current_value = 0.0
        threshold_str = ""

        if hasattr(condition, 'field_name') and condition.field_name:
            variable = self.variable_set.get_variable(condition.field_name)
            if variable:
                current_value = variable.current_value if variable.current_value else 0.0

        # 格式化阈值
        if hasattr(condition, 'value') and condition.value is not None:
            threshold_str = str(condition.value)
            if hasattr(condition, 'unit') and condition.unit:
                threshold_str += f" {condition.unit}"

        return ViolationDetail(
            rule_id=rule.id,
            rule_name=rule.name,
            indicator=condition.field_name if hasattr(condition, 'field_name') else "",
            current_value=current_value,
            threshold=threshold_str,
            severity=rule.severity,
            description=rule.description,
            suggested_action=rule.suggested_action,
        )

    def compute_risk_level(
        self,
        violations: List[ViolationDetail],
        total_weight: int = 0,
    ) -> RiskLevel:
        """
        根据冲突列表和严重程度计算风险等级

        Args:
            violations: 冲突列表
            total_weight: 总惩罚权重

        Returns:
            RiskLevel 枚举值
        """
        if not violations:
            return RiskLevel.GREEN

        # 统计 critical 和 warning 数量
        critical_count = sum(1 for v in violations if v.severity == "critical")
        warning_count = sum(1 for v in violations if v.severity == "warning")

        # 严重冲突（critical）直接判定为 RED
        if critical_count > 0:
            return RiskLevel.RED

        # 多个警告冲突判定为 RED
        if warning_count >= 3:
            return RiskLevel.RED

        # 1-2 个警告冲突判定为 YELLOW
        if warning_count > 0:
            return RiskLevel.YELLOW

        # 使用总权重辅助判断
        if total_weight >= 3:
            return RiskLevel.RED
        if total_weight >= 1:
            return RiskLevel.YELLOW

        return RiskLevel.GREEN

    def get_solution_stats(self) -> Dict[str, Any]:
        """
        获取求解器统计信息

        Returns:
            统计信息字典
        """
        if self._constraint_result is None:
            return {}

        return {
            "num_rules": len(self._constraint_result.constraints),
            "num_violations": len(self._constraint_result.violations),
            "total_weight": self._constraint_result.total_weight,
        }

    def solve_and_analyze(self) -> SolverResult:
        """
        执行完整求解和分析流程

        Returns:
            SolverResult：包含冲突列表、风险等级和统计信息

        Raises:
            SolverError: 求解失败
        """
        # 构建模型
        self.build_model()

        # 执行求解
        model, stats = self.solve()

        # 提取冲突
        violations = self.extract_violations()

        # 计算风险等级
        risk_level = self.compute_risk_level(
            violations,
            self._constraint_result.total_weight if self._constraint_result else 0
        )

        # 获取统计信息
        solution_stats = self.get_solution_stats()
        stats.internal_solver_stats = solution_stats

        return SolverResult(
            violations=violations,
            risk_level=risk_level,
            stats=stats,
            model=model,
            constraint_result=self._constraint_result,
        )


def create_solver(
    variable_set: VariableSet,
    surgery_context: SurgeryContext,
    knowledge_base: KnowledgeBase,
    solver_timeout: int = DEFAULT_SOLVER_TIMEOUT_SECONDS,
) -> PreopSolver:
    """
    创建术前安全求解器的便捷工厂函数

    Args:
        variable_set: CP-SAT 变量集合
        surgery_context: 手术上下文
        knowledge_base: 禁忌知识库
        solver_timeout: 求解超时时间（秒）

    Returns:
        PreopSolver 实例
    """
    return PreopSolver(
        variable_set=variable_set,
        surgery_context=surgery_context,
        knowledge_base=knowledge_base,
        solver_timeout=solver_timeout,
    )